# openai-quickstart

The openai-python README "Usage" quickstart, wrapped in two small functions: one call on
the Responses API and one on the Chat Completions API (both "talk like a pirate" prompts),
plus a tiny CLI.

## Provenance / license

- Source: openai-python README, "Usage" section — https://github.com/openai/openai-python
- Upstream license: Apache License 2.0 (https://github.com/openai/openai-python/blob/main/LICENSE).
- What was adapted (not a verbatim copy): the module-level `OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))`
  client, the `client.responses.create(model=..., instructions=..., input=...)` call and the
  `client.chat.completions.create(model=..., messages=[developer, user])` call follow the
  README's examples. They were moved into functions (`pirate_respond`, `pirate_chat`) that take
  the question as an argument and return the text, the model name was made overridable with
  `QUICKSTART_MODEL`, and `quickstart/cli.py` and the offline test were added for this eval.
- The rest of this repo was written for Telltale's eval (M14); license: same as Telltale.
