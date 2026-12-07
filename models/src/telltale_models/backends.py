"""ONNX Runtime classifiers (CPU by default).

A *model directory* holds ``meta.json``, ``tokenizer.json`` and an ONNX file. ``meta.json``::

    {
      "name": "modernbert-base",          # base model name (health "model")
      "version": "tt-mbert-0.1",          # model_version on every reading
      "adapter": "tt-mbert-0.1-lora",     # null for third-party models
      "onnx": "model.onnx",
      "tokenizer": "tokenizer.json",
      "max_length": 2048,                 # tokens per chunk
      "use_prefix": true,                 # question prefix (Telltale models) or raw text
      "heads": {"injection": {"output": "injection", "labels": ["injection", "clean"]}, ...},
      "serve": ["test_tamper", "admission"]  # heads promoted for serving (release gate)
    }

Telltale's exported model has one output per head; the interim injection classifier has one
``logits`` output whose labels are mapped onto ``injection``/``clean``.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from telltale_models.encoding import Encoder
from telltale_models.questions import QUESTIONS


class ModelLoadError(RuntimeError):
    """Model files missing or unusable."""


@dataclass
class Head:
    output: str
    labels: list[str]


@dataclass
class OnnxClassifier:
    path: Path
    meta: dict[str, Any]
    encoder: Encoder
    session: Any
    heads: dict[str, Head]
    serve: list[str] = field(default_factory=list)
    batch_size: int = 32
    temperature: dict[str, float] = field(default_factory=dict)  # per question (H01-T03)

    @property
    def version(self) -> str:
        return str(self.meta["version"])

    @property
    def name(self) -> str:
        return str(self.meta.get("name") or self.path.name)

    @classmethod
    def load(
        cls, path: str | Path, device: str = "cpu", threads: int = 0, calibrated: bool = True
    ) -> OnnxClassifier:
        """Load a model directory. ``calibrated`` applies ``meta.temperature`` (H01-T03)."""
        import onnxruntime as ort

        path = Path(path)
        meta_file = path / "meta.json"
        if not meta_file.is_file():
            raise ModelLoadError(f"no meta.json in {path}")
        try:
            meta = json.loads(meta_file.read_text())
            onnx_file = path / meta.get("onnx", "model.onnx")
            tok_file = path / meta.get("tokenizer", "tokenizer.json")
            if not onnx_file.is_file() or not tok_file.is_file():
                raise ModelLoadError(f"missing {onnx_file.name} or {tok_file.name} in {path}")
            opts = ort.SessionOptions()
            if threads:
                opts.intra_op_num_threads = threads
            opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
            providers = ["CPUExecutionProvider"]
            if device == "cuda" and "CUDAExecutionProvider" in ort.get_available_providers():
                providers.insert(0, "CUDAExecutionProvider")
            session = ort.InferenceSession(str(onnx_file), opts, providers=providers)
            encoder = Encoder.from_file(
                tok_file,
                int(meta.get("max_length", 512)),
                bool(meta.get("use_prefix", True)),
                bool((meta.get("inputs") or {}).get("rule_hits", False)),
            )
            heads = {
                q: Head(h["output"], list(h["labels"]))
                for q, h in meta["heads"].items()
                if q in QUESTIONS
            }
        except ModelLoadError:
            raise
        except Exception as exc:  # corrupt files, bad JSON, incompatible ONNX
            raise ModelLoadError(f"cannot load model from {path}: {exc}") from exc
        serve = [q for q in meta.get("serve", list(heads)) if q in heads]
        temps: dict[str, float] = {}
        if calibrated:
            for q, t in (meta.get("temperature") or {}).items():
                try:
                    if q in heads and float(t) > 0:
                        temps[q] = float(t)
                except (TypeError, ValueError):
                    continue
        return cls(path, meta, encoder, session, heads, serve, temperature=temps)

    def _run(self, ids: list[list[int]], output: str) -> np.ndarray:
        """Logits for a list of chunks, run in length-sorted, dynamically padded batches."""
        input_names = {i.name for i in self.session.get_inputs()}
        order = sorted(range(len(ids)), key=lambda i: len(ids[i]))
        out: list[np.ndarray | None] = [None] * len(ids)
        for start in range(0, len(order), self.batch_size):
            idx = order[start : start + self.batch_size]
            width = max(len(ids[i]) for i in idx)
            arr = np.full((len(idx), width), self.encoder.pad_id, dtype=np.int64)
            mask = np.zeros((len(idx), width), dtype=np.int64)
            for row, i in enumerate(idx):
                arr[row, : len(ids[i])] = ids[i]
                mask[row, : len(ids[i])] = 1
            feed = {"input_ids": arr, "attention_mask": mask}
            if "token_type_ids" in input_names:
                feed["token_type_ids"] = np.zeros_like(arr)
            feed = {k: v for k, v in feed.items() if k in input_names}
            (logits,) = self.session.run([output], feed)
            for row, i in enumerate(idx):
                out[i] = logits[row]
        return np.stack(out)  # type: ignore[arg-type]

    def predict(
        self, question: str, items: list[tuple[str, dict[str, Any] | None]]
    ) -> list[tuple[dict[str, float], int]]:
        """Return (label probabilities, chunk count) per (context, extra) item.

        Long inputs are chunked; the chunk with the highest positive-label probability wins.
        """
        head = self.heads[question]
        positive = QUESTIONS[question].positive
        chunk_lists = [self.encoder.encode(question, ctx, extra) for ctx, extra in items]
        flat = [c for chunks in chunk_lists for c in chunks]
        logits = self._run(flat, head.output)
        t = self.temperature.get(question, 1.0)
        if t != 1.0:
            logits = logits / t  # temperature scaling (H01-T03)
        z = logits - logits.max(axis=1, keepdims=True)
        probs = np.exp(z) / np.exp(z).sum(axis=1, keepdims=True)
        results: list[tuple[dict[str, float], int]] = []
        pos = 0
        for chunks in chunk_lists:
            block = probs[pos : pos + len(chunks)]
            pos += len(chunks)
            pi = head.labels.index(positive)
            best = block[int(block[:, pi].argmax())]
            results.append(
                ({lab: float(best[j]) for j, lab in enumerate(head.labels)}, len(chunks))
            )
        return results
