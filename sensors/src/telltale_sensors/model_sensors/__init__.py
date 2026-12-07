"""Decision-model sensors (M06): prompt injection, test tampering, self-admitted error.

Each sensor picks candidates with a cheap rule step, asks the decision model (M05,
``telltale_models.client.DecideClient``) only about those candidates, and falls back to M05's
rules when the service is down (readings marked ``fallback`` with lower confidence). They are
registered through the ``telltale.sensors`` entry points; no engine change is needed.
"""

from __future__ import annotations
