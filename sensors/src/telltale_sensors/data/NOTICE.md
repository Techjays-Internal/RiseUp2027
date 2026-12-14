# Vendored data

## `claude_legacy_tokenizer.json.gz` — Anthropic legacy Claude tokenizer (D-18)

- What: the BPE tokenizer definition (65,000-token vocabulary, Hugging Face `tokenizers` JSON)
  that Anthropic published for its earlier Claude models, used by the token counter to count
  captured text that has no provider usage (`token_counter.estimator: tokenizer`).
- Origin: `tokenizer.json` from anthropic-sdk-python (https://github.com/anthropics/anthropic-sdk-python,
  MIT licence; shipped in the SDK up to its removal of the local tokenizer). Copied here from the
  identical file redistributed in LiteLLM 1.112.2
  (`litellm/litellm_core_utils/tokenizers/anthropic_tokenizer.json`, MIT licence).
- SHA-256 of the uncompressed JSON: `c241737df24b4e7f7c9af4fdcee29a0ca903dcb288a8b753bc346a3092911767`.
- Stored gzip-compressed (`mtime=0`, so the bytes are reproducible).
- Accuracy: it is **not** the tokenizer of current Claude models. On M14's calibration samples,
  real Claude counts are ≈ 1.46× this tokenizer's count (1.30–1.62 across text kinds), so the
  reading stays labelled `tokens.estimated` and is a lower bound.
