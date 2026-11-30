"""Render the offers booklet: Jinja2 HTML template -> PDF via headless Chromium (Playwright)."""

from collections import defaultdict
from datetime import datetime
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import sync_playwright

from .config import OUTPUT_DIR, TEMPLATES_DIR

_env = Environment(loader=FileSystemLoader(TEMPLATES_DIR), autoescape=select_autoescape(["html", "j2"]))


def render_booklet(title: str, offers: list[dict], out_dir: Path | None = None) -> dict:
    out_dir = out_dir or OUTPUT_DIR / datetime.now().strftime("%Y%m%d-%H%M%S")
    out_dir.mkdir(parents=True, exist_ok=True)
    stores: dict[str, list[dict]] = defaultdict(list)
    # Biggest discounts first inside each store; non-price deals (BOGO, combos) after them.
    for o in sorted(offers, key=lambda o: -(o["discount_pct"] or 0)):
        stores[o["store_name"]].append(o)
    html = _env.get_template("booklet.html.j2").render(
        title=title, offers=offers, stores=dict(stores), generated=datetime.now().strftime("%d %b %Y, %H:%M"))
    html_path, pdf_path = out_dir / "booklet.html", out_dir / "booklet.pdf"
    html_path.write_text(html)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html)
        page.pdf(path=str(pdf_path), format="A4", print_background=True)
        browser.close()
    return {"html_path": str(html_path), "pdf_path": str(pdf_path)}
