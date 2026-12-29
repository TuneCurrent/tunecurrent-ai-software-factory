# Local capacity

On this 48 GiB, 14-core Mac keep one active generation, one workflow
consumer and one maintenance consumer. Start with one active workflow
plus paused human gates. Maximum safe parallel workload is unknown.
The measured synthetic context was 2048. Keep a 90-second evaluation
keep-alive. Treat pressure above level one, free percentage below 20,
storage below 20 GiB, swap reaching 12 GiB or growth of 3 GiB in a batch
as stops. These are conservative operating choices. Sample weekly and
after configuration changes. Preserve existing 256–512 MiB application
limits, six-hour metric retention and 1500 trace bound until measured
saturation warrants change. Prometheus history and the performance page
answer different questions. Redis ping does not measure worker delivery.
