# Incident library

Built by `python incidents/build_library.py` (deterministic). The agent reads `alert.json`,
`logs/`, `metrics.json` and `deploys.json` through read-only tools; only the scorer reads `truth.json`.

| Incident | Alert | Difficulty | Where it comes from |
|---|---|---|---|
| INC-01 Mail not read | MailNotRead on salesops-reader (staging) | easy | BOS alert (mail not read) |
| INC-02 Brain events stuck | BrainEventsStuck on brain (staging) | medium | BOS alert (Brain events stuck) |
| INC-03 Disk filling | HostDiskFilling on host (staging) | medium | BOS alert (disk filling) |
| INC-04 Certificate about to expire | CertificateExpiringSoon on mission-control (staging) | medium | BOS alert (certificate expiry) |
| INC-05 SalesOps API errors after deploy | ApiErrorRateHigh on salesops-api (staging) | easy | added: bad deploy |
| INC-06 Model serving down: GPU out of memory | ModelBackendDown on vllm (staging) | easy | added: GPU out of memory |
| INC-07 Fine-tune job cannot load the model | TrainingJobFailed on train (staging) | medium | real: Week 2, 12 Dec (D58) |
| INC-08 Brain gets 429s from the gateway | GatewayErrors on litellm (staging) | hard | added: hard call (looks like a gateway fault) |
| INC-09 Hosted comparator returns errors | GatewayErrors on litellm (staging) | medium | real: Week 2, 12 Dec (Gemini 2.5 Flash retired) |
| INC-10 Fine-tuned model slow | ModelLatencyP95High on vllm (staging) | hard | added: hard call (deploy is a red herring) |
| INC-11 Brain restarting repeatedly | ContainerRestarting on brain (dev) | medium | added: host memory |
| INC-12 Mail not read, reader looks healthy | MailNotRead on salesops-reader (staging) | hard | added: hard call (cause outside BOS) |
| INC-13 Brain events stuck after two deploys | BrainEventsStuck on brain (staging) | hard | added: hard call (two recent deploys, the cause is the other service) |
| INC-14 Disk filling, two things growing | HostDiskFilling on host (staging) | hard | added: hard call (logs grow too, the database is the cause) |
| INC-15 Fine-tuned model slow, traffic normal | ModelLatencyP95High on vllm (staging) | hard | added: hard call (opposite of INC-10: here the new adapter is the cause) |
| INC-16 Mail not read, little evidence | MailNotRead on salesops-reader (dev) | hard | added: hard call (not enough evidence to name a cause) |
