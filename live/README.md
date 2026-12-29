# Signal Watch | Streaming RTT review

Open index.html for the offline replay. Review the orange candidates and switch between probe IDs. The snapshot contains archived observations only. The optional server streams newly submitted measurements via Server-Sent Events. It does not poll external hosts.

## Run locally from live/

    python3 -m venv ../.venv
    source ../.venv/bin/activate
    python -m pip install -r requirements.txt
    python -m unittest -v test_api
    python engine.py
    python -m uvicorn app:app --host 127.0.0.1 --port 8000

Use Python 3.14. Open http://127.0.0.1:8000 and press Load archive. API docs at /docs. Try the following from a separate terminal:

    curl -X POST http://127.0.0.1:8000/readings -H 'Content-Type: application/json' -d '{"probe":1,"ts":1735776100,"rtt":170.5,"loss":0}'
    curl 'http://127.0.0.1:8000/events?after=720'
    curl -N 'http://127.0.0.1:8000/stream?after=720'

This is a local, single-worker demonstration. No authentication or retention management. Bind to loopback. SQLite is the default. The optional Docker Compose profile uses PostgreSQL 16. Export DB_PASSWORD to a local test value and run docker compose up --build in this directory. Tests require a fresh disposable database when DATABASE_URL is set. Do not point at a shared database. The PostgreSQL CI job runs separately from SQLite.

## Evidence and reproducibility

[RIPE Atlas measurement 1001](https://atlas.ripe.net/measurements/1001/), RIPE NCC and probe hosts, 1 Jan 2025 UTC. [Public results](https://atlas.ripe.net/api/v2/measurements/1001/results/?probe_ids=1,14&start=1735689600&stop=1735776000). Run python prepare.py to refresh atlas.json. The supplied extract keeps time, probe ID, mean successful RTT and loss fraction. It omits network addresses. Each probe reports about every four minutes. These ICMP measurements are unrelated to the Stockholm simulation and do not measure a specific mobile carrier.

Fit a separate 120-tree Isolation Forest per probe on the first 180 samples using RTT and loss. A complete loss is represented by −1 ms and loss 1. Contamination 0.03 sets a decision threshold on the fit portion. A positive displayed score is the negative of the decision function. The model stays frozen. Events at or before the training cutoff are hidden on the review dashboard. Duplicate probe/time keys are idempotent. Conflicting readings return HTTP 409. Invalid observations return 422. The stream orders by database insertion ID. Client-side deduplication handles reconnects.

In 360 later observations, 11 were flagged. No ground truth is available. The stress check takes every tenth unflagged valid observation and adds 100 ms. All 35 were flagged after injection. This deliberately easy check is conditional on model selection and cannot estimate real-world accuracy, false positives or generalization. A longer labeled evaluation with temporal drift and packet loss is needed. The earlier threshold monitor is a different 1 Hz fixture. Do not compare alert rates directly.

## Container integration check

Run `bash smoke.sh` here with Docker Compose v2 and port 8000 free. It creates a disposable volume, verifies SQL row counts, SSE and persistence across API replacement, and removes only its own test project.
