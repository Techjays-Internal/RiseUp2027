"""Loads TimesFM once and serves forecasts.

Loading happens in a background thread at startup, so the HTTP server is up
immediately and /health reports `loading` until the weights are ready. The first
start downloads the checkpoint (~1 GB) into HF_HOME, which is a Docker volume.
"""

from __future__ import annotations

import logging
import threading

import numpy as np

from app.config import settings
from app.schemas import QUANTILE_KEYS, SeriesForecast

log = logging.getLogger(__name__)

# TimesFM 2.5 quantile output: index 0 = mean, 1..9 = 10th..90th percentile.
_MEAN_INDEX = 0


class ModelManager:
    def __init__(self) -> None:
        self.status = "loading"
        self.error: str | None = None
        self._model = None
        self._lock = threading.Lock()  # one forecast at a time; the model isn't thread-safe

    def load(self) -> None:
        try:
            import timesfm
            import torch

            if settings.torch_threads:
                torch.set_num_threads(settings.torch_threads)
            log.info("Loading %s", settings.checkpoint)
            model = timesfm.TimesFM_2p5_200M_torch.from_pretrained(settings.checkpoint, torch_compile=False)
            model.compile(
                timesfm.ForecastConfig(
                    max_context=settings.max_context,
                    max_horizon=settings.max_horizon,
                    normalize_inputs=True,
                    use_continuous_quantile_head=True,
                    force_flip_invariance=True,
                    infer_is_positive=True,
                    fix_quantile_crossing=True,
                )
            )
            self._model = model
            self.status = "ready"
            log.info("TimesFM ready")
        except Exception as exc:
            log.exception("Failed to load TimesFM")
            self.status, self.error = "error", f"{type(exc).__name__}: {exc}"

    def forecast(self, series: dict[str, list[float]], horizon: int) -> dict[str, SeriesForecast]:
        if self._model is None:
            raise RuntimeError(f"Model not ready (status: {self.status})")
        names = list(series)
        inputs = [np.asarray(series[n][-settings.max_context :], dtype=np.float32) for n in names]
        with self._lock:
            _, quantiles = self._model.forecast(horizon=horizon, inputs=inputs)
        out = {}
        for i, name in enumerate(names):
            q = np.asarray(quantiles[i][:horizon])  # (horizon, 10)
            out[name] = SeriesForecast(
                mean=_round(q[:, _MEAN_INDEX]),
                quantiles={key: _round(q[:, j + 1]) for j, key in enumerate(QUANTILE_KEYS)},
            )
        return out


def _round(values: np.ndarray) -> list[float]:
    return [round(float(v), 4) for v in values]


manager = ModelManager()
