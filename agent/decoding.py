"""Payload decoding: peel URL, double-URL, unicode, hex, HTML-entity and base64 layers."""
from __future__ import annotations

import base64
import binascii
import html
import re
import urllib.parse as up

MAX_LAYERS = 6
_B64 = re.compile(r"^[A-Za-z0-9+/_-]{16,}={0,2}$")


def _printable(b: bytes) -> str | None:
    try:
        s = b.decode("utf-8")
    except UnicodeDecodeError:
        return None
    return s if s and all(c.isprintable() or c in "\r\n\t" for c in s) else None


def _step(s: str) -> tuple[str, str] | None:
    """One decoding step, or None if nothing changes. Returns (method, output)."""
    if re.search(r"%u[0-9a-fA-F]{4}", s):
        out = re.sub(r"%u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
        return "unicode %uXXXX", out
    if re.search(r"\\u[0-9a-fA-F]{4}", s):
        out = re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m.group(1), 16)), s)
        return "unicode \\uXXXX", out
    if re.search(r"\\x[0-9a-fA-F]{2}", s):
        out = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), s)
        return "hex \\xXX", out
    if re.search(r"%[0-9a-fA-F]{2}", s):
        out = up.unquote(s)
        if out != s:
            return "url-decode", out
    if "+" in s and " " not in s and re.search(r"[A-Za-z]\+[A-Za-z]", s):
        return "plus-to-space", s.replace("+", " ")
    if re.search(r"&(#\d+|#x[0-9a-fA-F]+|[a-zA-Z]+);", s):
        out = html.unescape(s)
        if out != s:
            return "html-entity", out
    if re.fullmatch(r"(0x)?([0-9a-fA-F]{2}){6,}", s):
        try:
            txt = _printable(binascii.unhexlify(s[2:] if s.startswith("0x") else s))
        except binascii.Error:
            txt = None
        if txt:
            return "hex string", txt
    if _B64.match(s):
        try:
            pad = s + "=" * (-len(s) % 4)
            txt = _printable(base64.b64decode(pad, altchars=b"-_" if ("-" in s or "_" in s) else None))
        except (binascii.Error, ValueError):
            txt = None
        if txt:
            return "base64", txt
    return None


def decode_payload(payload: str) -> dict:
    steps: list[dict] = []
    cur = payload
    for _ in range(MAX_LAYERS):
        nxt = _step(cur)
        if nxt is None:
            break
        method, out = nxt
        if out == cur:
            break
        steps.append({"method": method, "output": out[:512]})
        cur = out
    return {
        "original": payload[:512],
        "layers": len(steps),
        "steps": steps,
        "final": cur[:512],
        "truncated": len(cur) > 512,
    }
