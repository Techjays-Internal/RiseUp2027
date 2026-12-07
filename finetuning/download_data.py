"""Week 2 Monday/Wednesday: pick + record the dataset.

Downloads the Financial PhraseBank (financial sentence -> sentiment label)
directly from its source zip on Hugging Face, and parses the "AllAgree"
subset: only sentences where 100% of the human annotators agreed on the
label (2,264 of the 4,840 total), which keeps a small, clean set we can
realistically fine-tune and evaluate on CPU today.

We fetch the raw zip instead of `datasets.load_dataset(...)` because the
Hub listing for this dataset ships a loader *script* that `datasets` will
only run with `trust_remote_code=True` — i.e. it wants to execute someone
else's code on this machine. Downloading the static zip and parsing the
plain-text files ourselves gets the same data without that.

Licence (verified by reading FinancialPhraseBank-v1.0/License.txt inside the
zip, and the dataset's Hugging Face card, on 2026-12-11):
  "This work is licensed under the Creative Commons Attribution-NonCommercial-
   ShareAlike 3.0 Unported License ... If you are interested in commercial use
   of the data, please contact the authors for an appropriate license."
  i.e. CC BY-NC-SA 3.0 — fine for this bootcamp exercise, but BOS could NOT
  ship a model trained on this data into a commercial product without
  contacting Pekka Malo / Ankur Sinha first. See DECISIONS.md.

Source paper: Malo et al. 2014, "Good debt or bad debt: Detecting semantic
orientations in economic texts" (arXiv:1307.5336).
"""

import io
import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

OUT_DIR = Path(__file__).parent / "data" / "raw"
DATA_CARD_PATH = Path(__file__).parent / "data" / "DATA_CARD.json"

ZIP_URL = (
    "https://huggingface.co/datasets/takala/financial_phrasebank/"
    "resolve/main/data/FinancialPhraseBank-v1.0.zip"
)
ZIP_MEMBER = "FinancialPhraseBank-v1.0/Sentences_AllAgree.txt"
LICENCE_MEMBER = "FinancialPhraseBank-v1.0/License.txt"

LICENCE_NAME = "CC BY-NC-SA 3.0 Unported (non-commercial)"
LICENCE_SOURCE_URL = "https://huggingface.co/datasets/takala/financial_phrasebank"
CITATION = (
    "Malo, P., Sinha, A., Korhonen, P., Wallenius, J., Takala, P. (2014). "
    "Good debt or bad debt: Detecting semantic orientations in economic texts. "
    "Journal of the Association for Information Science and Technology, 65. "
    "arXiv:1307.5336"
)


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Downloading {ZIP_URL}")
    with urlopen(ZIP_URL) as resp:
        zip_bytes = resp.read()

    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        raw_text = zf.read(ZIP_MEMBER).decode("latin-1")
        licence_text = zf.read(LICENCE_MEMBER).decode("latin-1").strip()

    rows = []
    for line in raw_text.splitlines():
        line = line.strip()
        if not line or "@" not in line:
            continue
        sentence, label = line.rsplit("@", 1)
        rows.append({"sentence": sentence.strip(), "label": label.strip()})

    out_path = OUT_DIR / "financial_phrasebank_allagree.jsonl"
    with out_path.open("w") as f:
        for row in rows:
            f.write(json.dumps(row) + "\n")

    data_card = {
        "dataset": "Financial PhraseBank (AllAgree subset)",
        "source_zip": ZIP_URL,
        "n_examples": len(rows),
        "label_set": sorted({r["label"] for r in rows}),
        "licence": LICENCE_NAME,
        "licence_full_text": licence_text,
        "licence_verified_url": LICENCE_SOURCE_URL,
        "licence_verified_on": "2026-12-11",
        "citation": CITATION,
        "downloaded_at_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Non-commercial licence: fine for this bootcamp exercise; "
        "would need author permission before any commercial BOS use.",
    }
    DATA_CARD_PATH.write_text(json.dumps(data_card, indent=2))

    print(f"Wrote {len(rows)} rows to {out_path}")
    print(f"Wrote data card (incl. full licence text) to {DATA_CARD_PATH}")


if __name__ == "__main__":
    main()
