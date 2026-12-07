"""The static pages: each route serves its HTML with its marker element, and the scripts are served."""

import pytest

from tests.test_web_api import env  # noqa: F401  (the app fixture)

PAGES = [
    ("/", 'id="customer-list"'),
    ("/chat/abc", 'id="chat-log"'),
    ("/chat/abc", 'id="trace-panel"'),
    ("/admin/sessions/abc", 'id="chat-log"'),
    ("/admin/approvals", 'id="approval-queue"'),
]


@pytest.mark.parametrize(("path", "marker"), PAGES)
def test_page_served_with_marker(env, path, marker):
    r = env.client().get(path)
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert marker in r.text


@pytest.mark.parametrize("path", ["/static/chat.js", "/static/admin.js", "/static/style.css"])
def test_assets_served(env, path):
    assert env.client().get(path).status_code == 200


def test_pages_have_no_external_assets_or_em_dashes():
    from support_resolver.web.app import STATIC
    for f in STATIC.iterdir():
        text = f.read_text()
        assert chr(0x2014) not in text, f.name
        assert "http://" not in text and "https://" not in text, f.name
