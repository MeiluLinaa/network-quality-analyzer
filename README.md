# Signal Watch v2

**Start here:** [Live API and model evaluation](live/README.md) · [Offline replay](live/index.html). The earlier rule-based replay below uses different, synthetic data.

# Signal Watch | Network quality analyzer

A Python and SQLite investigation into three different symptoms: slow responses, reported packet loss, and absent telemetry. Built with synthetic fixtures, no network access or installation required. Python 3.9+.

## Reproduce the incident review

    python3 telemetry.py
    python3 -m unittest discover -v
    open output/index.html

On Linux open the file in a browser. The demo overwrites output/synthetic.csv, output/incidents.json and output/index.html. To replay a different capture use python3 telemetry.py capture.csv. Only use the probe format below. The legacy sample.csv has a separate reader documented at the end.

| Synthetic site | Observation in the one-hour replay | Outcome |
|---|---|---|
| Kista | 09:12 UTC, sustained high RTT | Delay, 12 min |
| Solna | 09:20, explicit packet loss | Loss, 10 min |
| Kiruna | 09:28, missing probes | Gap, 6 min |
| Lund | 09:41, isolated spike | Visible, no sustained incident |

14,040 observed rows out of 14,400 expected at 1 Hz. These are injected cases, not a sensitivity estimate on real networks.

## Data contract and decisions

    utc,site,seq,rtt_ms,lost
    2026-12-01T09:00:00Z,Kista,0,34.2,0
    2026-12-01T09:00:01Z,Kista,1,,1

1. Require timezone-aware ISO timestamps and a unique nonnegative sequence per site. Lost probes require blank RTT. Reject malformed or negative readings. SQLite in memory deduplicates exact repeats at second resolution. Conflicting keys abort the transaction.
2. Sort by site, second and sequence, align sites across the observed range and fill missing minute buckets. Assumes fixed membership and 1 Hz collection. Completely absent sites and missing time outside this range are invisible. Limit: 1440 buckets. This offline implementation holds data in memory.
3. Below 30 observations mark Gap. Otherwise at least 5% explicit losses mark Loss. Otherwise nearest-rank p95 of successful RTT above 100 ms marks Delay. Jitter here means mean absolute difference of successive successful RTTs within each minute, not RTP jitter.
4. Two successive windows of the same abnormal type confirm an incident, backdated to the first minute. A state change ends the run. The delay filters spikes but can miss short outages. Tune these demonstration thresholds before any operational use.

## Triage

For Gap, check collector uptime and rejected rows first. For Loss, verify probe timeouts and compare adjacent sites. For Delay, compare tail latency with traffic load. These signals alone cannot establish cause.

## Earlier single-file exercise
Analyze recorded latency samples per device and generate a self-contained HTML report. This is an offline learning project. The city labels in demo.csv represent simulated devices, not measured network conditions.

## Run

From this directory with Python 3.9+ (standard library only):

    python3 analyzer.py
    python3 analyzer.py demo.csv
    python3 -m unittest -v test_analyzer

Open sample.report.html or demo.report.html in a browser. Each run replaces the corresponding generated report beside the input CSV.

## Input and interpretation

Use a UTF-8 CSV with a latency column in milliseconds. An optional device column groups samples. Missing device names share a single group. Samples remain in input order. Time is not used for sorting or weighting.

A reading above 100 ms counts as high. Exactly 100 ms is valid and does not count as high. Blank, non-numeric, negative and non-finite readings are excluded from both the mean and the denominator. The sample contains two high readings out of six valid readings (33.33%).

- No Data: no valid readings
- Normal: below 50% high
- Warning: at least 50% but below 80% high
- Critical: at least 80% high

These thresholds are exercise assumptions. A low rate does not guarantee service health when many readings are missing.

