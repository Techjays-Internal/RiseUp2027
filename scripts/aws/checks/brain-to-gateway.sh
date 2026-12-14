#!/usr/bin/env bash
# Runs ON the BOS staging host (make bos-staging-model-brain-check). Proves BOS's Brain can use
# the self-hosted model by changing only its base URL: inside the running Brain container, the
# Brain's own Google GenAI SDK calls the gateway across the VPC with the Brain's gateway key.
#   brain-to-gateway.sh <gateway-url>
set -euo pipefail
GW="${1:?gateway url}"
export AWS_DEFAULT_REGION=us-east-1
KEY=$(aws ssm get-parameter --with-decryption --name /bos-staging-model/GATEWAY_KEY_BRAIN --query Parameter.Value --output text)
BRAIN=$(docker ps --format '{{.Names}}' | grep -E 'brain' | grep -v -E 'migrate|fake' | head -1)
echo "brain container: $BRAIN   gateway: $GW"
docker exec -i -e GW="$GW" -e KEY="$KEY" "$BRAIN" python - <<'PY'
import os, time
from google import genai
from google.genai import types
import importlib.metadata as md
print("google-genai", md.version("google-genai"))
client = genai.Client(api_key=os.environ["KEY"], http_options=types.HttpOptions(base_url=os.environ["GW"]))
sys_prompt = ("You label financial news headlines for a sales team. Reply with exactly one word: "
              "bearish (bad news for the company or market), bullish (good news) or neutral.")
for model in ("bos-finsent-ft", "bos-finsent-base"):
    for headline in ("Acme Corp beats estimates and raises full-year guidance",
                     "Globex shares slide after regulator opens probe into accounting"):
        t = time.time()
        r = client.models.generate_content(model=model, contents=headline,
            config=types.GenerateContentConfig(system_instruction=sys_prompt, temperature=0, max_output_tokens=8))
        print(f"  {model:17} {(time.time()-t)*1000:6.0f} ms  {r.text.strip()!r:12} <- {headline}")

# The Brain's engines call tools: the base model through the same SDK and gateway.
tool = types.Tool(function_declarations=[types.FunctionDeclaration(
    name="search_news", description="Search recent news about a company",
    parameters={"type": "OBJECT", "properties": {"company": {"type": "STRING"}}, "required": ["company"]})])
for model in ("bos-finsent-base", "bos-finsent-ft"):
    r = client.models.generate_content(model=model, contents="Look up the latest news on Acme Corp.",
        config=types.GenerateContentConfig(tools=[tool], temperature=0, max_output_tokens=64,
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True)))
    calls = r.function_calls or []
    print(f"  tools {model:17} -> " + (f"call {calls[0].name}({dict(calls[0].args)})" if calls else f"no call, text {r.text!r}"))

try:
    genai.Client(api_key="wrong-key", http_options=types.HttpOptions(base_url=os.environ["GW"])).models.generate_content(
        model="bos-finsent-ft", contents="x")
    print("  wrong key: ACCEPTED (bad)")
except Exception as e:
    print(f"  wrong key: refused ({getattr(e, 'code', type(e).__name__)})")
PY
