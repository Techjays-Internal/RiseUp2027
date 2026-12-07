# Expected, not measured

**Nothing on this page is a measurement.** On 11 Dec the sandbox account's GPU quota was 0 and the
increase was in AWS's manual review (EXCEPTIONS.md E4), so the self-hosted runs could not happen
before the Week 2 deadline. This page gives the arithmetic that frames the decision, from list prices
and the capacity plan, so the measured numbers have something to be checked against. Every figure
here is replaced by `results/TABLES.md` once `make eval-all` and `make load` have run.

Measured numbers that do exist are in `results/TABLES.md` (the hosted model, run through the gateway).

## Cost per request: the arithmetic

Inputs: g5.xlarge $1.006/hour (results/pricing.json); gemini-2.5-flash $0.30 / $2.50 per million input /
output tokens; the classification prompt is about 450 input tokens (the 77-label list dominates) and
the answer about 5 output tokens.

| | Cost per 1,000 requests | How |
|---|---|---|
| Hosted (gemini-2.5-flash), **measured** 11 Dec | $0.188 | 582 input + 5.5 output tokens per request, measured on 3,080 requests; matches the gateway's own cost header |
| Self-hosted at 1 request/s sustained | ~$0.28 | $1.006 / 3,600 requests |
| Self-hosted at 2 requests/s sustained | ~$0.14 | $1.006 / 7,200 requests |
| Self-hosted at 10 requests/s sustained | ~$0.03 | $1.006 / 36,000 requests |

**Break-even, if the GPU is on all day: about 1.5 requests per second sustained, about 128,000
requests per day** (from the measured Gemini cost; the earlier 450-token estimate gave 164,000). Below that, the hosted model is cheaper per request; above it, self-hosting is.
A GPU that is stopped outside working hours moves the break-even down in proportion to the hours it
is off, but only if the traffic also stops.

The single A10G should sustain well above 2 requests/s for 450-token prompts with 5-token answers
(prefill-bound; see the capacity table in README.md), so the question for BOS is volume, not
capacity: how many messages a day the Brain would classify.

## Quality: what to expect and why it matters

- The base model sees 77 intents it has never been taught, from the label names alone. Some intents
  differ only in detail (`card_payment_wrong_exchange_rate` vs `wrong_exchange_rate_for_cash_withdrawal`),
  so the base model is expected to confuse neighbours and sometimes answer outside the label set.
- The fine-tuned adapter learns the label boundaries from 8,992 examples. For reference, the dataset
  paper (Casanueva et al., 2020) reports about 93% accuracy for its best classifier trained on the
  full data; a fine-tuned 7B model should land near that.
- The hosted model is measured, not expected: see `results/TABLES.md`.

The recommendation therefore turns on two measured numbers that do not exist yet: the fine-tuned
model's accuracy against Gemini's, and the requests per second one GPU sustains at an acceptable p95.

## What produces the real numbers

```
make apply STACK=gpu PLAN=<id> APPROVED_BY=<name>   # once the quota is approved
make serve && make keys && make brain-check
make train
make eval-all
make load MODEL=ft C=16 N=800 ; make load MODEL=base C=16 N=800
make report
```
