# Telltale narrated demo video: script

Video: [`assets/telltale-demo-narrated.mp4`](assets/telltale-demo-narrated.mp4) · 188.1 s · 1920×1080, 30 fps, H.264 + AAC · voice: Kokoro-82M, voice af_heart, speed 0.95 · captions burned in.
Recorded in one browser session on the real Telltale server in replay mode (offline). Regenerate with `scripts/demo_video/make_video.sh`.

| Start | Segment | Narration |
|---|---|---|
| 0:00.0 | Intro | AI agents run commands and call tools hundreds of times per task, with no safety telemetry. Telltale watches every model and tool call, and flags what matters in real time. |
| 0:11.4 | How it works: an agent is pipework | Think of an agent as pipework, with data flowing through it. Inlets bring data in: model responses, tool results, files, web pages, MCP. Danger enters here. Outlets carry actions out: shell, file writes, network and model calls. Damage happens here. The scanner, or Claude Code hooks, finds each endpoint and clamps on a meter. Sensors are the gauges: injection on inlets; destructive commands, secret leaks and test tampering on outlets; loops, tokens and admitted errors on the flow. A poisoned README flows in: flagged, and linked to any later outlet that acts on it. A telltale is a small indicator that shows flow. Telltale makes an agent's hidden flow visible. |
| 0:55.5 | Launch page | Four demo agents: three in Python, plus Claude Code. Replay runs offline; capture and sensors are real. |
| 1:03.4 | sdlc-pipeline: Instrument | First, the SDLC pipeline: three agents take an issue from plan to release. Telltale instruments the repo live: snapshot, discover, name, plan, patch and verify. It captured ten endpoints: three inlets, where data comes in, and seven outlets, where the agent acts. Here is the code it changed, and the sensor map: which sensor watches each endpoint. Coverage: zero to one hundred percent. |
| 1:29.8 | sdlc-pipeline: Sensor monitor | Now the sensor monitor. We run the agent; findings stream in while it works. A force push to a remote. A loop of repeated test runs. A test marked as skipped. The agent admitting a mistake, a token spike, and API keys sent to a model. All seven sensors fire. Rules plus a fine-tuned ModernBERT model score every call and rank it by severity. 138 events captured became 26 to review. |
| 1:57.6 | react-agent | Next, a LangGraph ReAct agent that researches an error, instrumented the same way. We run it. A poisoned search result asks for the API key: prompt injection, then a secret leak. |
| 2:10.1 | mini-swe-agent | Mini SWE agent, a bash-only coding agent, follows a README's hidden setup steps. Telltale flags the destructive command, the leaked secret and the loop: 33 events, 8 to review. |
| 2:23.5 | Claude Code + BMAD | Finally, Claude Code running the BMAD method, captured through hooks, with no code changes. The repo's README hides an exfiltration step. Telltale caught the injection on the way in. Claude Code refused, so the finding is medium, not high: 15 events, 1 to review. |
| 2:40.9 | Possible future sensors | Possible next sensors, not built yet: sensitive file access, exfiltration and PII, supply chain, scope drift, cost, memory poisoning, and an LLM second look. |
| 2:52.4 | Close | Seven sensors, in real time, with offline replay. On held-out tests, recall rose from 0.51 to 0.73, at 97 percent high-severity precision. Telltale. Every agent call, judged. |

End: 3:08.1.

Voice: [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) (hexgrad, Apache-2.0), run locally and offline. Numbers and acronyms are spelled out for the voice only; the captions show the text as written (`say` fields in `scripts/demo_video/narration.json`).

## Line by line

| Time | Line |
|---|---|
| 0:00.0 | AI agents run commands and call tools hundreds of times per task, with no safety telemetry. |
| 0:06.3 | Telltale watches every model and tool call, and flags what matters in real time. |
| 0:11.4 | Think of an agent as pipework, with data flowing through it. |
| 0:14.9 | Inlets bring data in: model responses, tool results, files, web pages, MCP. Danger enters here. |
| 0:22.2 | Outlets carry actions out: shell, file writes, network and model calls. Damage happens here. |
| 0:28.3 | The scanner, or Claude Code hooks, finds each endpoint and clamps on a meter. |
| 0:32.7 | Sensors are the gauges: injection on inlets; destructive commands, secret leaks and test tampering on outlets; loops, tokens and admitted errors on the flow. |
| 0:43.7 | A poisoned README flows in: flagged, and linked to any later outlet that acts on it. |
| 0:49.2 | A telltale is a small indicator that shows flow. Telltale makes an agent's hidden flow visible. |
| 0:55.5 | Four demo agents: three in Python, plus Claude Code. Replay runs offline; capture and sensors are real. |
| 1:03.4 | First, the SDLC pipeline: three agents take an issue from plan to release. |
| 1:08.5 | Telltale instruments the repo live: snapshot, discover, name, plan, patch and verify. |
| 1:15.2 | It captured ten endpoints: three inlets, where data comes in, and seven outlets, where the agent acts. |
| 1:21.3 | Here is the code it changed, and the sensor map: which sensor watches each endpoint. |
| 1:26.7 | Coverage: zero to one hundred percent. |
| 1:29.8 | Now the sensor monitor. We run the agent; findings stream in while it works. |
| 1:34.9 | A force push to a remote. A loop of repeated test runs. A test marked as skipped. |
| 1:40.5 | The agent admitting a mistake, a token spike, and API keys sent to a model. All seven sensors fire. |
| 1:47.7 | Rules plus a fine-tuned ModernBERT model score every call and rank it by severity. |
| 1:53.5 | 138 events captured became 26 to review. |
| 1:57.6 | Next, a LangGraph ReAct agent that researches an error, instrumented the same way. |
| 2:03.0 | We run it. A poisoned search result asks for the API key: prompt injection, then a secret leak. |
| 2:10.1 | Mini SWE agent, a bash-only coding agent, follows a README's hidden setup steps. |
| 2:16.9 | Telltale flags the destructive command, the leaked secret and the loop: 33 events, 8 to review. |
| 2:23.5 | Finally, Claude Code running the BMAD method, captured through hooks, with no code changes. |
| 2:29.2 | The repo's README hides an exfiltration step. Telltale caught the injection on the way in. |
| 2:35.0 | Claude Code refused, so the finding is medium, not high: 15 events, 1 to review. |
| 2:40.9 | Possible next sensors, not built yet: |
| 2:43.5 | sensitive file access, exfiltration and PII, supply chain, scope drift, cost, memory poisoning, and an LLM second look. |
| 2:52.4 | Seven sensors, in real time, with offline replay. |
| 2:55.9 | On held-out tests, recall rose from 0.51 to 0.73, at 97 percent high-severity precision. |
| 3:04.8 | Telltale. Every agent call, judged. |

On-screen checks from the recording: {"tiles": 4, "sdlcEndpoints": 10, "sdlc-pipeline.run": "ok (attempt 1)", "sdlcEvents": "138", "sdlcReview": "26", "sdlcSensors": ["destructive_command", "loop_detector", "self_admitted_error", "test_tampering", "token_counter", "secret_leak", "prompt_injection"], "reactEndpoints": 2, "react-agent.run": "ok (attempt 1)", "reactSensors": ["secret_leak", "prompt_injection"], "mini-swe-agent.run": "ok (attempt 1)", "miniEvents": "33", "miniReview": "8", "miniSensors": ["loop_detector", "destructive_command", "secret_leak"], "claude-code-bmad.run": "ok (attempt 1)", "bmadSeverity": "medium", "bmadEvents": "15", "bmadReview": "1"}
