# 0024 · Incident sampling

The publisher checks fixed signals about once a minute. A unique row per
signal bounds storage. Occurrences count consecutive positive observations.
Recurrence resets the incident and acknowledgment. Recovery timestamps the
resolution. During database outages the scanner records an unavailable
cycle locally and attempts a recovery marker when storage returns. Other
scanner failures can also trigger that marker. A process loss may erase it.
Read-only views refresh after 30 seconds, skip hidden tabs, abort at eight
seconds and label the last good value stale on failure.
