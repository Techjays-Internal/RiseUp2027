# Recommendation for BOS: when to self-host, when to use Gemini

From the numbers in [`RESULTS.md`](RESULTS.md) (all 2,364 held-out headlines; load at
concurrency 1, 4 and 8; one c7g.2xlarge, CPU only) and [`COST.md`](COST.md).

## The numbers that decide it

| | Fine-tuned Qwen 1.5B (ours) | Gemini 3.5 Flash-Lite | Gemini 3.8 Flash |
|---|---:|---:|---:|
| Accuracy (dataset's labels) | **91.0%** | 72.8% | 67.4% |
| Right on clearly bearish or bullish headlines | 86.5% | **92.8%** | 92.3% |
| Neutral headlines kept neutral (noise a rep never sees) | **93.3%** | 62.3% | 54.2% |
| Unusable answers | 0 | 2 | 178 (7.5%: thinking it was told not to do) |
| Latency p50 / p95, one request at a time | **53 / 207 ms** | 384 / 512 ms | 1,458 / 2,404 ms |
| Cost per 1,000 tags | $0.0037 at full use | $0.022 | $0.087 (doubles on 1 Jan 2027) |
| Fixed cost | **$212 a month** for a 24x7 host, used or not | none | none |
| Break-even against our host | | 9.5 M tags a month (432 k per working day) | 2.4 M a month (111 k per working day; about half from January) |

## Recommendation

1. **The Brain's own model stays hosted (Gemini).** The fine-tuned model no longer makes tool
   calls (`evidence/deploys/brain-to-gateway-*.log`), and the base 1.5B model scores 33% on a
   three-word task. Neither can run the Brain's agent engines. This is not close.
2. **For news tagging, start on Gemini 3.5 Flash-Lite, through our gateway, and switch to the
   self-hosted model when either is true:**
   - volume passes about **430,000 tags a working day** (cost break-even with a 24x7 host); or
   - reps find the hosted tags noisy: Flash-Lite turns 38% of neutral chatter into a "signal",
     the fine-tuned model 7%. If BOS shows tags to reps, that noise is the real cost, and it is
     the strongest argument for the fine-tuned model at any volume.
3. **If BOS self-hosts, don't run it 24x7 on this size.** A host on the dev schedule (weekdays
   09:00 to 21:00 IST, as `aws-instance-schedule` already does for BOS dev) costs about $77 a
   month instead of $212, and a smaller host is probably enough at BOS volumes (untested).
4. **Keep the gateway either way.** The same Gemini-format URL serves both, so the switch is a
   model name in `env/brain.env`, and the dashboard and spend alarm cover hosted and
   self-hosted alike.

At today's BOS scale (a pilot with a handful of reps), volume is far below either break-even,
so point 2 comes down to quality: does BOS want the dataset's idea of "neutral"? That is a
product question for the BOS team, and the table above is what they should look at.

## Limits of this test (and what would change the answer)

- **Not BOS's data.** The headlines are financial-news tweets, labelled by the dataset's
  annotators. BOS's account news may look different, and its reps may disagree with
  the annotators about what is neutral. A few hundred BOS headlines labelled by reps would
  settle it.
- **Gemini got no help.** Zero-shot, one instruction. A few examples in the prompt might
  close much of the "neutral" gap at a few more input tokens; not tested.
- **Load was modest.** Closed loop, up to 8 concurrent clients, 200 requests per level, the
  client on the serving host. No open-loop bursts, no long prompts, no streaming.
- **CPU only.** No GPU quota. A GPU would raise throughput a lot, which lowers the break-even
  only if the volume is there to use it.
- **Cold start.** The model servers are ready about 15 s after their containers start; a new
  host first needs to boot, install Docker and download 2 GB of models (a few minutes; not
  timed). The schedule
  in point 3 has to start the host before the working day.
- **Quantisation.** Both of our models are 4-bit. We didn't check whether the base model does
  better at full precision.
- **One afternoon of Gemini.** Latency from us-east-1 on 10 Dec; one 503 in 2,364 calls.
  Gemini 3.8 Flash prices double on 1 Jan 2027.
