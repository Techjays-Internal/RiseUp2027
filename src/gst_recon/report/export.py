"""Write the report data to files: report.xlsx (Summary, Action items, Invoices), summary.md, report.json.

The workbook is written with the standard library (an .xlsx file is a zip of XML parts), so the report adds
no dependency. Amounts go in as numbers with two decimals so the CA can sort and total them in Excel.
"""

import zipfile
from decimal import Decimal
from pathlib import Path
from xml.sax.saxutils import escape

from gst_recon.report.build import PAISE, to_json

ACTION_COLS = ["priority", "invoice_no", "vendor_name", "gstin", "status", "tax_at_risk", "what_to_do", "detail"]
INVOICE_COLS = ["status", "invoice_no", "invoice_no_2b", "vendor_name", "gstin", "invoice_date", "books_rows",
                "books_taxable", "books_tax", "b2b_taxable", "b2b_tax", "tax", "reason"]  # fmt: skip
VENDOR_COLS = ["vendor_name", "gstin", "invoices", "issues", "itc_agreed", "itc_at_risk"]


def write_report(report: dict, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    files = {"xlsx": out_dir / "report.xlsx", "summary": out_dir / "summary.md", "json": out_dir / "report.json"}
    write_xlsx(_sheets(report), files["xlsx"])
    files["summary"].write_text(summary_markdown(report))
    files["json"].write_text(to_json(report))
    return files


def _sheets(report: dict) -> dict[str, list[list]]:
    itc = report["itc"]
    summary = [
        [f"GST reconciliation report, period {report['period']}"],
        [report["label"]],
        [],
        ["ITC where books and GSTR-2B agree", itc["agreed"]],
        ["ITC at risk (tax on invoices not MATCHED)", itc["at_risk"]],
        ["Invoices", itc["invoices_total"]],
        ["Invoices at risk", itc["invoices_at_risk"]],
        [],
        ["Status", "Invoices", "Tax"],
        *([s, t["count"], t["tax"]] for s, t in report["totals"].items()),
        [],
        ["By vendor, largest ITC at risk first"],
        VENDOR_COLS,
        *([v[c] for c in VENDOR_COLS] for v in report["vendors"]),
    ]
    return {
        "Summary": summary,
        "Action items": [ACTION_COLS, *([a[c] for c in ACTION_COLS] for a in report["actions"])],
        "Invoices": [INVOICE_COLS, *([i[c] for c in INVOICE_COLS] for i in report["invoices"])],
    }


def summary_markdown(report: dict, note: str | None = None) -> str:
    itc, money = report["itc"], _money
    lines = [f"# GST reconciliation report: {report['period']}", "", f"> {report['label']}", ""]
    if note:
        lines += ["## Cover note (drafted by the assistant, amounts checked against this report)", "", note, ""]
    lines += [
        "## ITC position",
        "",
        "| | Amount (INR) | Invoices |",
        "|---|---:|---:|",
        f"| ITC where books and GSTR-2B agree | {money(itc['agreed'])} | {report['totals'].get('MATCHED', {}).get('count', 0)} |",  # noqa: E501
        f"| ITC at risk | {money(itc['at_risk'])} | {itc['invoices_at_risk']} |",
        "",
        "## By status",
        "",
        "| Status | Invoices | Tax (INR) |",
        "|---|---:|---:|",
        *(f"| {s} | {t['count']} | {money(t['tax'])} |" for s, t in report["totals"].items()),
        "",
        "## By vendor (largest ITC at risk first)",
        "",
        "| Vendor | GSTIN | Invoices | Issues | ITC agreed | ITC at risk |",
        "|---|---|---:|---:|---:|---:|",
        *(f"| {_cell(v['vendor_name'])} | {v['gstin']} | {v['invoices']} | {v['issues']} | "
          f"{money(v['itc_agreed'])} | {money(v['itc_at_risk'])} |" for v in report["vendors"]),
        "",
        "## Action items (largest tax first)",
        "",
        "| # | Invoice | Vendor | Status | Tax at risk | What to do |",
        "|---:|---|---|---|---:|---|",
        *(f"| {a['priority']} | {a['invoice_no']} | {_cell(a['vendor_name'])} | {a['status']} | "
          f"{money(a['tax_at_risk'])} | {a['what_to_do']} |" for a in report["actions"]),
        "",
        "Full invoice-level table: `report.xlsx`, sheet Invoices.",
    ]  # fmt: skip
    return "\n".join(lines) + "\n"


def _money(d: Decimal) -> str:
    return str(d.quantize(PAISE))


def _cell(text: str) -> str:
    return str(text).replace("|", "/").replace("\n", " ")


# --- minimal .xlsx writer --------------------------------------------------------------------------------------


def write_xlsx(sheets: dict[str, list[list]], path: Path) -> None:
    names = list(sheets)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", _content_types(len(names)))
        z.writestr("_rels/.rels", _rels([("officeDocument", "xl/workbook.xml")]))
        z.writestr("xl/workbook.xml", _workbook(names))
        z.writestr("xl/_rels/workbook.xml.rels", _rels(
            [("worksheet", f"worksheets/sheet{n}.xml") for n in range(1, len(names) + 1)] + [("styles", "styles.xml")]
        ))  # fmt: skip
        z.writestr("xl/styles.xml", _STYLES)
        for n, rows in enumerate(sheets.values(), start=1):
            z.writestr(f"xl/worksheets/sheet{n}.xml", _sheet(rows))


_NS = "http://schemas.openxmlformats.org"
_STYLES = (
    f'<styleSheet xmlns="{_NS}/spreadsheetml/2006/main"><numFmts count="1"><numFmt numFmtId="164" '
    'formatCode="#,##0.00"/></numFmts><fonts count="1"><font><sz val="11"/><name val="Calibri"/></font></fonts>'
    '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/>'
    '</fill></fills><borders count="1"><border/></borders><cellStyleXfs count="1"><xf/></cellStyleXfs>'
    '<cellXfs count="2"><xf/><xf numFmtId="164" applyNumberFormat="1"/></cellXfs></styleSheet>'
)


def _content_types(n_sheets: int) -> str:
    sheets = "".join(
        f'<Override PartName="/xl/worksheets/sheet{n}.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
        for n in range(1, n_sheets + 1)
    )
    return (
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/xl/workbook.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
        '<Override PartName="/xl/styles.xml" '
        'ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
        f"{sheets}</Types>"
    )


def _rels(targets: list[tuple[str, str]]) -> str:
    items = "".join(
        f'<Relationship Id="rId{n}" Type="{_NS}/officeDocument/2006/relationships/{kind}" Target="{target}"/>'
        for n, (kind, target) in enumerate(targets, start=1)
    )
    return f'<Relationships xmlns="{_NS}/package/2006/relationships">{items}</Relationships>'


def _workbook(names: list[str]) -> str:
    sheets = "".join(
        f'<sheet name="{escape(name)}" sheetId="{n}" r:id="rId{n}"/>' for n, name in enumerate(names, start=1)
    )
    return (
        f'<workbook xmlns="{_NS}/spreadsheetml/2006/main" xmlns:r="{_NS}/officeDocument/2006/relationships">'
        f"<sheets>{sheets}</sheets></workbook>"
    )


def _sheet(rows: list[list]) -> str:
    body = "".join(
        f'<row r="{r}">{"".join(_cell_xml(f"{chr(65 + c)}{r}", v) for c, v in enumerate(row))}</row>'
        for r, row in enumerate(rows, start=1)
    )  # column letters A-Z are enough: the widest sheet has 13 columns
    return f'<worksheet xmlns="{_NS}/spreadsheetml/2006/main"><sheetData>{body}</sheetData></worksheet>'


def _cell_xml(ref: str, value) -> str:
    if value is None:
        return f'<c r="{ref}"/>'
    if isinstance(value, Decimal):
        return f'<c r="{ref}" s="1"><v>{value.quantize(PAISE)}</v></c>'
    if isinstance(value, int) and not isinstance(value, bool):
        return f'<c r="{ref}"><v>{value}</v></c>'
    return f'<c r="{ref}" t="inlineStr"><is><t xml:space="preserve">{escape(str(value))}</t></is></c>'
