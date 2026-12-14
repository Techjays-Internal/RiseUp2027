# Live check: a capped session's goodbye, and what a camera minute costs (14 Dec 2026)

Week 2 open items "budget goodbye not heard live" and "camera price needs a re-check". One live
session in real Chrome (Playwright, fake microphone and camera, a synthetic plate image), the server
capped at 30 s (`FORKCAST_MAX_SESSION_MINUTES=0.5`), `gemini-4-live`. Command:

```bash
E2E_FLOWS=budget FORKCAST_MAX_SESSION_MINUTES=0.5 E2E_PLATE=plate.jpg make e2e
```

Output:

```text
ok   the server runs with a short time cap (FORKCAST_MAX_SESSION_MINUTES=0.5)
     cap at 31.6 s; limit shown at 36.6 s; idle at 36.6 s
     after the cap Forkcast said: "It was great chatting with you, just tap Start talking to begin a new session!"
     goodbye audio after the cap: 4.2 s in 24 chunks
ok   Forkcast spoke after the session reached its cap (the goodbye)
ok   the goodbye's audio reached the browser
ok   the page went idle only after the goodbye's audio had arrived and played
ok   the browser did not reconnect after the limit
     live trace: 3 turns with tokens per modality; video tokens 798; camera on 32 s; cost from tokens $0.0175
     camera: 1495 video tokens a minute = $0.0015 a minute at $1.00 per 1M (Google's page: $0.002 a minute)

all checks passed
```

- The goodbye: Forkcast spoke after the cap, 4.2 s of its audio reached the browser, the page went
  idle only after the audio had played, and the browser did not reconnect (close code 4001).
- The camera: the live API's usage reports gave 798 video tokens over 32 s of camera, about 1,500
  a minute, or $0.0015 a minute at $1.00 per 1M (Google's page, checked 14 Dec: $1.00 per 1M or
  $0.002 a minute, unchanged). The run budget's per-minute figure is slightly above the measured cost,
  so it errs on the safe side. One short session is a small sample; the trace of every live session
  now carries its tokens per modality and `cost_usd_from_tokens`.
- Cost of this check: $0.0175 (from the session's tokens).
