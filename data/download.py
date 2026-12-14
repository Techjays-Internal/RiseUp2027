"""Download SR-BH 2020 (CC0, Harvard Dataverse doi:10.7910/DVN/OGOIXX) into data/raw/srbh/."""
import pathlib
import urllib.request

FILE_ID = 6319496
URL = f"https://dataverse.harvard.edu/api/access/datafile/{FILE_ID}?format=original"
DEST = pathlib.Path(__file__).parent / "raw" / "srbh" / "data_capec_multilabel.csv"


def main() -> None:
    DEST.parent.mkdir(parents=True, exist_ok=True)
    if DEST.exists():
        print(f"already present: {DEST}")
        return
    tmp = DEST.with_suffix(".part")
    req = urllib.request.Request(URL, headers={"User-Agent": "Mozilla/5.0 (sherlog-data-download)"})
    with urllib.request.urlopen(req) as resp, open(tmp, "wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
    tmp.rename(DEST)
    print(f"saved {DEST} ({DEST.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
