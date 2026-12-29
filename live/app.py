"""Local streaming demo, single worker. Run from live/."""
import asyncio
import json
import os
import sqlite3
import threading
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse
from pydantic import BaseModel, Field, model_validator
from typing import Literal
from engine import DATA, ROOT, score

app = FastAPI(title="Signal Watch", version="2.0")
DSN = os.getenv("DATABASE_URL")
lock = threading.Lock()


@contextmanager
def connection():
    if DSN:
        import psycopg
        db = psycopg.connect(DSN)
    else:
        db = sqlite3.connect(os.getenv("SQLITE_PATH", str(ROOT / "events.db")))
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS events (
                id BIGINT PRIMARY KEY, probe INTEGER NOT NULL, ts BIGINT NOT NULL,
                body TEXT NOT NULL, UNIQUE(probe, ts))""")
            yield db
    finally:
        db.close()


class Reading(BaseModel):
    probe: Literal[1, 14]
    ts: int = Field(ge=1, le=4102444800)
    rtt: float | None = Field(ge=0, le=60000, allow_inf_nan=False)
    loss: float = Field(ge=0, le=1, allow_inf_nan=False)

    @model_validator(mode="after")
    def consistent(self):
        if (self.rtt is None) != (self.loss == 1):
            raise ValueError("Null RTT requires complete loss and vice versa")
        return self


def insert(rows):
    scored = score(rows)
    with lock, connection() as db:
        cursor = db.execute("SELECT COALESCE(MAX(id),0) FROM events").fetchone()[0]
        count = 0
        marker = "%s" if DSN else "?"
        for p in scored:
            old = db.execute(f"SELECT body FROM events WHERE probe={marker} AND ts={marker}",
                             (p["probe"],p["ts"])).fetchone()
            if old:
                saved = json.loads(old[0])
                if any(saved[k] != p[k] for k in ("loss","rtt")):
                    raise HTTPException(409, "Conflicting reading at existing timestamp")
                continue
            cursor += 1
            db.execute("INSERT INTO events VALUES ("+",".join([marker]*4)+")",
                       (cursor,p["probe"],p["ts"],json.dumps(p)))
            count += 1
    return {"inserted":count, "duplicates":len(rows)-count}


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return (ROOT / "panel.template").read_text()


@app.post("/readings")
def submit(row: Reading):
    return insert([row.model_dump()])


@app.post("/seed")
def replay():
    return insert(DATA)


@app.get("/events")
def events(after: int = Query(0, ge=0), limit: int = Query(800, ge=1, le=1000)):
    with connection() as db:
        m = "%s" if DSN else "?"
        return [dict(id=i, **json.loads(body)) for i,body in db.execute(
            f"SELECT id,body FROM events WHERE id>{m} ORDER BY id LIMIT {m}", (after,limit))]


@app.get("/stream")
async def stream(after: int = Query(0, ge=0)):
    async def send():
        cursor = after
        while True:
            batch = await asyncio.to_thread(events, cursor, 200)
            for event in batch:
                cursor = event["id"]
                yield f"id: {cursor}\ndata: {json.dumps(event)}\n\n"
            if not batch:
                yield ": heartbeat\n\n"
                await asyncio.sleep(1)
    return StreamingResponse(send(), media_type="text/event-stream")
