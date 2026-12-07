"""Spike: can a local app authenticate against production Swiggy Instamart MCP?

Steps: OAuth 2.1 + PKCE with dynamic client registration (localhost redirect),
list tools, call the read-only `get_addresses`. Nothing is ordered or charged.
"""

import json
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import anyio
from mcp import ClientSession
from mcp.client.auth import OAuthClientProvider, TokenStorage
from mcp.client.streamable_http import streamable_http_client
from mcp.shared._httpx_utils import create_mcp_http_client
from mcp.shared.auth import (
    AuthorizationCodeResult,
    OAuthClientInformationFull,
    OAuthClientMetadata,
    OAuthToken,
)

SERVER_URL = "https://mcp.swiggy.com/im"
CALLBACK_PORT = 8765
REDIRECT_URI = f"http://localhost:{CALLBACK_PORT}/oauth/callback"
STORE = Path(__file__).parent / ".swiggy_oauth.json"  # tokens; keep out of git


class FileTokenStorage(TokenStorage):
    def _load(self) -> dict:
        return json.loads(STORE.read_text()) if STORE.exists() else {}

    def _save(self, data: dict) -> None:
        STORE.write_text(json.dumps(data, indent=2))
        STORE.chmod(0o600)

    async def get_tokens(self):
        t = self._load().get("tokens")
        return OAuthToken.model_validate(t) if t else None

    async def set_tokens(self, tokens):
        d = self._load()
        d["tokens"] = tokens.model_dump(mode="json")
        self._save(d)

    async def get_client_info(self):
        c = self._load().get("client")
        return OAuthClientInformationFull.model_validate(c) if c else None

    async def set_client_info(self, client_info):
        d = self._load()
        d["client"] = client_info.model_dump(mode="json")
        self._save(d)


_result: dict = {}
_done = threading.Event()


class CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        if url.path != "/oauth/callback":
            self.send_response(404)
            self.end_headers()
            return
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        _result.update(q)
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        msg = "Login complete. You can close this tab." if "code" in q else f"Login failed: {q}"
        self.wfile.write(f"<h2>{msg}</h2>".encode())
        _done.set()

    def log_message(self, *args):
        pass


async def redirect_handler(auth_url: str) -> None:
    print(f"\n[auth] Opening browser for Swiggy login:\n{auth_url}\n", flush=True)
    webbrowser.open(auth_url)


async def callback_handler() -> AuthorizationCodeResult:
    server = HTTPServer(("localhost", CALLBACK_PORT), CallbackHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        ok = await anyio.to_thread.run_sync(_done.wait, 300)
        if not ok:
            raise TimeoutError("No OAuth callback within 5 minutes")
    finally:
        server.shutdown()
    if "code" not in _result:
        raise RuntimeError(f"OAuth error from Swiggy: {_result}")
    print("[auth] Authorization code received", flush=True)
    return AuthorizationCodeResult(code=_result["code"], state=_result.get("state"))


def summarize(value, depth=0):
    """Describe a JSON structure without printing personal data."""
    if isinstance(value, dict):
        return {k: summarize(v, depth + 1) for k, v in value.items()} if depth < 3 else "{...}"
    if isinstance(value, list):
        return [f"<{len(value)} items>", summarize(value[0], depth + 1)] if value else []
    return type(value).__name__


async def main() -> None:
    auth = OAuthClientProvider(
        server_url=SERVER_URL,
        client_metadata=OAuthClientMetadata(
            client_name="Smart Fridge AI Agent (local POC)",
            redirect_uris=[REDIRECT_URI],
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            token_endpoint_auth_method="none",
            scope="mcp:tools",
        ),
        storage=FileTokenStorage(),
        redirect_handler=redirect_handler,
        callback_handler=callback_handler,
    )

    async with create_mcp_http_client(auth=auth) as http:
        async with streamable_http_client(SERVER_URL, http_client=http) as (read, write):
            async with ClientSession(read, write) as session:
                init = await session.initialize()
                print(f"[mcp] Connected: {init.server_info.name} {init.server_info.version}")

                tools = (await session.list_tools()).tools
                print(f"[mcp] {len(tools)} tools discovered:")
                for t in tools:
                    req = (t.input_schema or {}).get("required", [])
                    props = list((t.input_schema or {}).get("properties", {}).keys())
                    print(f"  - {t.name}  params={props} required={req}")

                print("\n[mcp] Calling get_addresses (read-only)...")
                res = await session.call_tool("get_addresses", {})
                print(f"[mcp] isError={res.is_error}")
                for block in res.content:
                    text = getattr(block, "text", None)
                    if text is None:
                        continue
                    try:
                        data = json.loads(text)
                        print("[mcp] Response shape (values hidden):")
                        print(json.dumps(summarize(data), indent=2)[:3000])
                    except json.JSONDecodeError:
                        print(f"[mcp] Text response ({len(text)} chars): {text[:200]}...")
                if res.structured_content:
                    print("[mcp] structured_content shape:")
                    print(json.dumps(summarize(res.structured_content), indent=2)[:3000])
                print("\nRESULT: SUCCESS - production Instamart MCP reachable from localhost.")


if __name__ == "__main__":
    anyio.run(main)
