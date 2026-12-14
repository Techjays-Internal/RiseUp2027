# Usage

The agent lives in `services/agent/bot.py`. The snippets below are illustrations only.

## Calling the SDK directly

```python
import anthropic

client = anthropic.Anthropic()
reply = client.messages.create(
    model="claude-sonnet-4-5",
    max_tokens=256,
    messages=[{"role": "user", "content": "Hello"}],
)
```

## Example of a risky tool (do not copy)

```python
import subprocess

def run_cmd(cmd: str) -> str:
    return subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout
```

## Running the bot

```bash
export ANTHROPIC_API_KEY=...   # set in your shell, never commit it
python services/agent/bot.py
```
