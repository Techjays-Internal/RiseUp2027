"""Contract-test helpers: check API responses against ``core/api/openapi.yaml`` (or
``decide.yaml``). Used by M09 (server) and M05 (decision service) tests."""

from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from ruamel.yaml import YAML

API_DIR = Path(__file__).resolve().parents[2] / "api"
OPENAPI = API_DIR / "openapi.yaml"
DECIDE = API_DIR / "decide.yaml"


class ContractError(AssertionError):
    """A response does not match the API contract."""


@lru_cache(maxsize=4)
def load_spec(path: str | Path = OPENAPI) -> dict[str, Any]:
    return YAML(typ="safe").load(Path(path).read_text(encoding="utf-8"))


def _match_path(spec: dict[str, Any], path: str) -> str:
    """Map a concrete path (``/api/findings/fd_1``) or a template to the spec's template."""
    path = path.split("?", 1)[0]
    if path in spec["paths"]:
        return path
    for template in spec["paths"]:
        pattern = (
            "^"
            + re.sub(
                r"\{[^/]+\}", r"[^/]+", re.escape(template).replace(r"\{", "{").replace(r"\}", "}")
            )
            + "$"
        )
        if re.match(pattern, path):
            return template
    raise ContractError(f"path not in contract: {path}")


def response_schema(
    path: str, method: str, status: int | str, spec_path: str | Path = OPENAPI
) -> dict[str, Any]:
    spec = load_spec(str(spec_path))
    template = _match_path(spec, path)
    operation = spec["paths"][template].get(method.lower())
    if operation is None:
        raise ContractError(f"{method.upper()} {template} not in contract")
    responses = operation["responses"]
    resp = responses.get(str(status))
    if resp is None:
        raise ContractError(f"status {status} not documented for {method.upper()} {template}")
    if "$ref" in resp:
        resp = _resolve(spec, resp["$ref"])
    content = resp.get("content", {})
    if "application/json" not in content:
        raise ContractError(f"{method.upper()} {template} {status} has no JSON body in contract")
    return content["application/json"]["schema"]


def _resolve(spec: dict[str, Any], ref: str) -> dict[str, Any]:
    node: Any = spec
    for part in ref.lstrip("#/").split("/"):
        node = node[part.replace("~1", "/").replace("~0", "~")]
    return node


def validator_for(schema: dict[str, Any], spec_path: str | Path = OPENAPI) -> Draft202012Validator:
    """A JSON Schema 2020-12 validator that resolves ``#/components/...`` refs in the spec."""
    spec = load_spec(str(spec_path))
    root = {"components": spec.get("components", {}), **schema}
    return Draft202012Validator(root)


def assert_matches_openapi(
    response: Any,
    path: str,
    method: str = "get",
    status: int | None = None,
    spec_path: str | Path = OPENAPI,
) -> None:
    """Raise ``ContractError`` unless ``response`` matches the documented JSON schema.

    ``response`` is a parsed JSON body (dict/list) or an HTTP response object with
    ``status_code`` and ``json()`` (e.g. a FastAPI/httpx ``TestClient`` response).
    """
    if hasattr(response, "status_code") and hasattr(response, "json"):
        status = response.status_code if status is None else status
        body = response.json()
    else:
        body = response
    status = 200 if status is None else status
    schema = response_schema(path, method, status, spec_path)
    errors = sorted(validator_for(schema, spec_path).iter_errors(body), key=lambda e: e.path)
    if errors:
        lines = [
            f"  {'/'.join(str(p) for p in e.absolute_path) or '<root>'}: {e.message}"
            for e in errors[:10]
        ]
        raise ContractError(
            f"{method.upper()} {path} {status} does not match contract:\n" + "\n".join(lines)
        )
