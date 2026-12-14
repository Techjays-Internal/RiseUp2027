"""HTML templates for the synthetic screens. Playwright renders these to PNG screenshots.

Two screens exist:
  * the document viewer, showing the referral document the bot reads with OCR
  * the web portal's member-lookup form the bot fills in

Everything shown is synthetic. Fonts are large and plain so Tesseract can read them.
"""

from html import escape

BASE_CSS = """
body { margin: 0; font-family: Arial, Helvetica, sans-serif; background: #e9ecef; color: #111; }
.bar { background: #1f3a5f; color: #fff; padding: 12px 20px; font-size: 20px; }
.status { background: #fff3cd; padding: 8px 20px; font-size: 18px; }
"""

# Document templates. "US" prints dates as MM/DD/YYYY (what the portal expects);
# "INTL" prints dates as DD/MM/YYYY, which the bot does not convert (date-format failures).
DOC_TEMPLATES = {
    "US": {"title": "PATIENT REFERRAL FORM", "dob_label": "Date of Birth (MM/DD/YYYY)"},
    "INTL": {"title": "INTERNATIONAL REFERRAL FORM", "dob_label": "Date of Birth (DD/MM/YYYY)"},
}


def document_html(doc: dict, status_line: str) -> str:
    """The referral document as shown in the bot's document viewer (true values)."""
    t = DOC_TEMPLATES[doc["template"]]
    rows = [
        ("Patient Name", doc["name"]),
        ("Member ID", doc["member_id"]),
        (t["dob_label"], doc["dob"]),
        ("Referring Clinic", doc["clinic"]),
        ("Reason for Referral", doc["reason"]),
    ]
    if doc.get("note"):  # free text on the document (the prompt-injection edge case uses it)
        rows.append(("Notes", doc["note"]))
    row_html = "".join(
        f"<div class='line'>{escape(k)}: <b>{escape(v)}</b></div>" for k, v in rows
    )
    return f"""<html><head><style>{BASE_CSS}
.paper {{ background: #fff; width: 760px; margin: 24px auto; padding: 28px 36px; border: 1px solid #bbb; }}
h1 {{ font-size: 28px; margin: 0 0 6px 0; }}
.sub {{ font-size: 16px; color: #444; margin-bottom: 18px; }}
.line {{ font-size: 22px; padding: 10px 0; border-bottom: 1px solid #ddd; }}
</style></head><body>
<div class='bar'>Document Viewer - {escape(doc['file'])}</div>
<div class='status'>{escape(status_line)}</div>
<div class='paper'>
  <h1>{escape(t['title'])}</h1>
  <div class='sub'>Synthetic Health Network - Referral No. {escape(doc['referral_no'])}</div>
  {row_html}
</div></body></html>"""


def portal_html(
    filled: dict,
    status_line: str,
    error_text: str | None = None,
    popup: dict | None = None,
    result_text: str | None = None,
) -> str:
    """The portal's member-lookup form, with whatever the bot has typed so far."""

    def field(label: str, key: str, hint: str = "") -> str:
        val = escape(filled.get(key, ""))
        hint_html = f"<span class='hint'>{escape(hint)}</span>" if hint else ""
        return (
            f"<div class='row'><label>{escape(label)} {hint_html}</label>"
            f"<div class='input' id='{key}'>{val}</div></div>"
        )

    error_html = f"<div class='error'>{escape(error_text)}</div>" if error_text else ""
    result_html = f"<div class='result'>{escape(result_text)}</div>" if result_text else ""
    popup_html = ""
    if popup:
        popup_html = f"""<div class='overlay'><div class='modal'>
  <div class='mtitle'>{escape(popup['title'])}</div>
  <div class='mbody'>{escape(popup['body'])}</div>
  <div class='mbtn'>{escape(popup['button'])}</div>
</div></div>"""

    return f"""<html><head><style>{BASE_CSS}
.card {{ background: #fff; width: 760px; margin: 24px auto; padding: 24px 36px; border: 1px solid #bbb; }}
h1 {{ font-size: 26px; margin: 0 0 16px 0; }}
.row {{ margin-bottom: 14px; }}
label {{ display: block; font-size: 18px; margin-bottom: 4px; }}
.hint {{ color: #666; font-size: 16px; }}
.input {{ border: 2px solid #888; height: 36px; font-size: 22px; padding: 4px 10px; line-height: 36px; }}
.btn {{ display: inline-block; background: #1f6feb; color: #fff; font-size: 20px; padding: 10px 24px; margin-top: 6px; }}
.error {{ color: #b00020; font-size: 20px; font-weight: bold; margin-top: 12px; }}
.result {{ font-size: 20px; margin-top: 12px; }}
.overlay {{ position: fixed; inset: 0; background: rgba(0,0,0,0.12); }}
.modal {{ background: #fff; width: 520px; margin: 150px auto; padding: 24px; border: 2px solid #333; }}
.mtitle {{ font-size: 24px; font-weight: bold; margin-bottom: 12px; }}
.mbody {{ font-size: 20px; margin-bottom: 18px; }}
.mbtn {{ display: inline-block; border: 2px solid #333; padding: 8px 18px; font-size: 20px; }}
</style></head><body>
<div class='bar'>Member Services Portal - Member Lookup</div>
<div class='status'>{escape(status_line)}</div>
<div class='card'>
  <h1>Find Member</h1>
  {field('Member Name', 'name')}
  {field('Member ID', 'member_id')}
  {field('Date of Birth', 'dob', '(MM/DD/YYYY)')}
  <div class='btn'>Search Member</div>
  {error_html}{result_html}
</div>{popup_html}</body></html>"""
