# Cost: our self-hosted model on GCP vs Gemini

The task is tagging a financial news headline bearish, bullish or neutral. Every number below
comes from the run in `raw/20261212T071158Z/` (all 2,364 held-out headlines, every model at the
same time; see [RESULTS.md](RESULTS.md)) and the prices listed at the end.

## Summary

| | Our model on a GPU (Cloud Run, 1 NVIDIA L4) | Gemini 3.5 Flash-Lite | Gemini 3.8 Flash |
|---|---:|---:|---:|
| How you pay | **per hour the server is up**, used or not | per token | per token |
| Price | **$1.421 an hour** (L4 + 8 vCPU + 32 GiB) | $0.30 / $2.50 per million tokens in / out | $0.75 / $3.75 per million tokens in / out (doubles on 1 Jan 2027) |
| Tokens per request (in / billed out) | 73 / 2.3 (doesn't change the price) | 61 / 1.6 | 61 / 10.3 (includes hidden thinking) |
| **Cost per 1,000 tags** | **$0.0170** at the measured rate (an upper bound, see below) | $0.0223 | $0.0846 ($0.169 from January) |
| Accuracy | **91.2%** | 72.7% | 67.3% |
| **Cost per 1,000 *correct* tags** | **$0.0187** | $0.0307 | $0.1257 |
| Cost when nobody uses it | **$1.421 an hour if kept warm**; $0 if scaled to zero (a cold start then takes minutes) | $0 | $0 |

**In one line:** per tag, our model is cheaper than both Gemini models *if the GPU stays busy*.
But it costs money every hour it's up, so at low volume Gemini is cheaper.

## How each cost was worked out

**Gemini** (charged per token):
- Flash-Lite: (61.2 tokens in x $0.30 + 1.57 out x $2.50) / 1,000,000 = **$0.0000223 per request**, so $0.0223 per 1,000.
- 3.8 Flash: (61.2 x $0.75 + 10.32 x $3.75) / 1,000,000 = **$0.0000846 per request**, so $0.0846 per 1,000.
  Its output includes about 9 hidden "thinking" tokens per request on average. They're billed,
  even with thinking set to `none`.

**Our GPU model** (charged per hour):
- One instance: L4 $0.0001867/s + 8 vCPU x $0.000018/s + 32 GiB x $0.000002/s = $0.0003947/s = **$1.421 an hour**.
- Measured: 2,364 requests in 102 seconds = **23.2 requests a second**, which is 83,500 an hour.
- $1.421 / 83,500 = **$0.0000170 per request**, so $0.0170 per 1,000.

**Why $0.0170 is an upper bound:** the requests came from a laptop in India, 8 at a time, about
0.33 s per round trip. That caps the rate near 8 / 0.33 = 24 a second, whatever the GPU can do.
The GPU was not the limit. The GPU's real capacity, and so a lower cost per tag, wasn't measured.

| If the one GPU served... (not measured beyond the first row) | Cost per 1,000 tags |
|---|---:|
| 23.2 requests a second (measured) | $0.0170 |
| 50 a second | $0.0079 |
| 100 a second | $0.0039 |

## The real question: monthly cost at a given volume

A GPU kept up costs the same whether it tags one headline or millions. Gemini's bill grows with volume.

| Way of running our model | Hours a month | Fixed cost a month |
|---|---:|---:|
| Always on (24 x 7) | 730 | **$1,037** |
| Office hours only (12 h x 22 working days) | 264 | **$375** |
| Scale to zero, on demand | only while serving | about $0 idle, but minutes of cold start (10 GB image, 3 GB model) |

**Break-even:** the volume at which Gemini's bill equals the fixed cost.

| Our model running... | vs Flash-Lite | vs 3.8 Flash (2026 price) | vs 3.8 Flash (from Jan 2027) |
|---|---:|---:|---:|
| Always on ($1,037/month) | 46.5 M tags a month (2.1 M a working day) | 12.3 M a month (557 k a day) | 6.1 M a month (279 k a day) |
| Office hours ($375/month) | 16.8 M a month (765 k a day) | 4.4 M a month (202 k a day) | 2.2 M a month (101 k a day) |

**Below break-even, Gemini is cheaper; above it, our model is.**

Check against capacity: at the measured 23.2 a second, office hours give 83,500 x 264 = **22 M tags a
month**. So one GPU covers the Flash-Lite break-even (16.8 M) even at the measured rate.

## What it means for BOS

- **At BOS's pilot volume** (a handful of reps, far fewer than 100,000 tags a day), Gemini Flash-Lite is
  cheaper. Paying $375 to $1,037 a month for a GPU only makes sense at millions of tags.
- **Our model wins on quality, not cost, at small volume.** It's 91% vs 73% accurate, and it keeps
  94% of noise quiet against 62%. That is the reason to self-host early, not price.
- **Against Gemini 3.8 Flash** (what BOS uses today) the picture changes sooner. It costs almost 4 times
  more per tag than Flash-Lite, and twice that from January. The break-even falls to 2 to 6 million
  tags a month, and its 169 unusable answers (7%) cost money too.
- **Cheaper ways to self-host, not tested:**
  - the CPU version (AWS c7g.2xlarge, $0.29 an hour, 21.7 a second, `llmops/results/RESULTS.md`)
    gives a fixed cost of **$212 a month** always on, or $77 in office hours, at 0.2 s latency;
  - scale-to-zero for occasional use;
  - a committed-use discount (28% for 1 year on Cloud Run).

## What today actually cost

| Item | Cost |
|---|---:|
| GPU fine-tune (Cloud Run job, 7.9 minutes on one L4 incl. download and save) | about $0.19 |
| GPU serving (`bos-model-gpu`, kept warm for the demo) | $1.42 an hour while up |
| Gemini, the full run (2,364 x 2 models) | about $0.25 |
| Live demos (9 headlines x 2 Gemini models each) | under $0.01 each |

## Limits

- **Our GPU throughput is a floor**, limited by the laptop (above).
- **The CPU deployment on GCP (`bos-model`) wasn't load-tested.** Its cost comparison uses the AWS run.
- **One afternoon of measurements**, from a laptop in India to us-central1, for every model.
- **List prices only**, no discounts. Read on 2026-12-12:
  [Cloud Run pricing](https://cloud.google.com/run/pricing) for the L4, vCPU and memory;
  [Gemini 3.8 Flash](https://ai.google.dev/gemini-api/docs/models/gemini-3.8-flash) and
  [Gemini 3.5 Flash-Lite](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite) for token prices.
- **Not BOS's data:** public financial-news tweets.
