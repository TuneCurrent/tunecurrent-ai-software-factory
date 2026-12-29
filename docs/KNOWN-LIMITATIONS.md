# Known limitations

- The v2 planning-only check passed once. The v1 case missed its exact acceptance criterion. Its original
  text was intentionally discarded. The narrow coding and review cases do
  not prove arbitrary repository competence.
- The acceptance workflow used simulated evidence, fixture decisions and
  mocked inference. Live evaluation, release tests and monitoring traces
  are independent. No authorized real application release occurred.
- Alert categories are aggregated. A publisher outage can prevent durable
  detection. Authentication status is inferred from connection state and
  freshness. Host pressure is sampled during benchmarks. No external paging.
- Maintenance traces have cross-service propagation. General workflow
  envelopes do not carry a full distributed parent chain. UI trace links
  depend on local retention. Samples under /samples and legacy job pages
  are explicitly simulated. Report views are bounded snapshots.
- A single local kind node, shared DB authority, ephemeral telemetry and
  operator-held keys are unsuitable for unattended production operation.
  This exercise did not test node loss, live credential rotation, a regional
  outage, production data recovery or a real generated-code deployment.
- Tests simulate monitoring outages. Queue saturation deliberately drops
  telemetry. A cold model can consume several GiB of swap.
