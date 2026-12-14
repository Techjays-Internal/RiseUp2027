import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sklearn.metrics import f1_score  # noqa: E402

from common import mcnemar, metrics, normalize, parse_label, percentile, sha256, wilson  # noqa: E402


def test_normalize_removes_urls_case_and_punctuation():
    assert normalize("$AAPL UP 5%!! https://t.co/x  ") == normalize("$aapl up 5 https://t.co/other")


def test_parse_label_first_label_wins_and_thinking_ignored():
    assert parse_label("Bullish.") == "bullish"
    assert parse_label("<think>maybe bearish</think>\n\nneutral") == "neutral"
    assert parse_label("bearish, not bullish") == "bearish"
    assert parse_label("I cannot tell") is None


def test_macro_f1_matches_sklearn():
    gold = ["neutral", "bullish", "bearish", "neutral", "bullish", "neutral"]
    pred = ["neutral", "bearish", "bearish", "bullish", "bullish", None]
    m = metrics(gold, pred)
    ref = f1_score(gold, [p or "invalid" for p in pred], labels=["bearish", "bullish", "neutral"], average="macro")
    assert abs(m["macro_f1"] - ref) < 1e-4
    assert m["invalid_answers"] == 1
    assert m["accuracy"] == round(3 / 6, 4)


def test_mcnemar_exact():
    a = [True] * 10 + [False] * 0
    b = [False] * 10
    assert mcnemar(a, b)["p_value"] == round(2 / 2 ** 10, 6)
    assert mcnemar(a, a)["p_value"] == 1.0


def test_wilson_and_percentile():
    lo, hi = wilson(0.84, 500)
    assert 0.80 < lo < 0.84 < hi < 0.88
    assert percentile([1, 2, 3, 4], 50) == 2.5


def test_sha256_is_chunked_and_matches_hashlib(tmp_path):
    import hashlib

    f = tmp_path / "big.bin"
    data = b"x" * (8 * 1024 * 1024 + 17)   # more than one 8 MiB chunk
    f.write_bytes(data)
    assert sha256(f) == hashlib.sha256(data).hexdigest()
