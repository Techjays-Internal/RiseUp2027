"""OpenAI-compatible wrapper around our LoRA fine-tune, so LiteLLM can route to
it exactly like it routes to Ollama (see ../litellm_config.yaml).

Why this exists instead of converting to GGUF and using Ollama for both models:
see DECISIONS.md "Serving the fine-tuned model" entry.
"""

import hashlib
import json
import time
from contextlib import asynccontextmanager
from pathlib import Path

import torch
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from transformers import AutoModelForCausalLM, AutoTokenizer

MODEL_DIR = Path("/app/model/merged_model")
MANIFEST_PATH = Path("/app/model/manifest.json")

state = {}


def load_manifest() -> dict:
    if not MANIFEST_PATH.exists():
        raise RuntimeError(
            f"{MANIFEST_PATH} not found — run finetuning/train.py first "
            "(it writes finetuning/output/manifest.json, mounted here read-only)."
        )
    return json.loads(MANIFEST_PATH.read_text())


@asynccontextmanager
async def lifespan(app: FastAPI):
    manifest = load_manifest()
    tokenizer = AutoTokenizer.from_pretrained(str(MODEL_DIR))
    model = AutoModelForCausalLM.from_pretrained(str(MODEL_DIR), torch_dtype=torch.float32)
    model.eval()
    state["manifest"] = manifest
    state["tokenizer"] = tokenizer
    state["model"] = model
    yield
    state.clear()


app = FastAPI(title="bos-finetuned-finance-v1", lifespan=lifespan)


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str = "bos-finetuned-finance-v1"
    messages: list[ChatMessage]
    max_tokens: int = 64
    temperature: float = 0.0


@app.get("/health")
def health():
    m = state.get("manifest", {})
    return {
        "status": "ok" if "model" in state else "loading",
        "model_version": m.get("version"),
        "base_model": m.get("base_model"),
        "adapter_sha256": m.get("adapter_sha256"),
    }


@app.get("/v1/models")
def list_models():
    m = state.get("manifest", {})
    return {"data": [{"id": "bos-finetuned-finance-v1", "object": "model", "version": m.get("version")}]}


@app.post("/v1/chat/completions")
def chat_completions(req: ChatCompletionRequest):
    if "model" not in state:
        raise HTTPException(status_code=503, detail="model still loading")

    tokenizer = state["tokenizer"]
    model = state["model"]

    prompt = tokenizer.apply_chat_template(
        [m.model_dump() for m in req.messages],
        tokenize=False,
        add_generation_prompt=True,
    )
    inputs = tokenizer(prompt, return_tensors="pt")
    prompt_tokens = inputs["input_ids"].shape[1]

    with torch.no_grad():
        output_ids = model.generate(
            **inputs,
            max_new_tokens=req.max_tokens,
            do_sample=req.temperature > 0,
            temperature=max(req.temperature, 1e-5),
            pad_token_id=tokenizer.eos_token_id,
        )

    completion_ids = output_ids[0][prompt_tokens:]
    completion_text = tokenizer.decode(completion_ids, skip_special_tokens=True).strip()
    completion_tokens = completion_ids.shape[0]

    return {
        "id": f"chatcmpl-{hashlib.sha1(completion_text.encode()).hexdigest()[:12]}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": req.model,
        "choices": [
            {
                "index": 0,
                "message": {"role": "assistant", "content": completion_text},
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": prompt_tokens,
            "completion_tokens": completion_tokens,
            "total_tokens": prompt_tokens + completion_tokens,
        },
    }
