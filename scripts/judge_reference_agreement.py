"""Agreement between the naming judge and the reference labels (docs/agent/JUDGE_AGREEMENT.md)."""

import csv
from pathlib import Path

REF = Path(__file__).parents[1] / "evals" / "naming_review_reference.csv"
ROWS = list(csv.DictReader(REF.open()))


def _rank(v: list[int]) -> list[float]:
    order = sorted(range(len(v)), key=lambda k: v[k])
    ranks = [0.0] * len(v)
    i = 0
    while i < len(v):
        j = i
        while j + 1 < len(v) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    return ranks


def _spearman(a: list[int], b: list[int]) -> float:
    ra, rb = _rank(a), _rank(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb, strict=True))
    va = sum((x - ma) ** 2 for x in ra) ** 0.5
    vb = sum((y - mb) ** 2 for y in rb) ** 0.5
    return cov / (va * vb)


def main() -> None:
    print("| scale | within ±1 | exact | spearman |")
    for scale in ("accuracy", "specificity"):
        j = [int(r[f"judge_{scale}"]) for r in ROWS]
        ref = [int(r[f"ref_{scale}_1_5"]) for r in ROWS]
        within = sum(abs(x - y) <= 1 for x, y in zip(j, ref, strict=True)) / len(j)
        exact = sum(x == y for x, y in zip(j, ref, strict=True)) / len(j)
        print(f"| {scale} | {within:.0%} | {exact:.0%} | {_spearman(j, ref):.2f} |")


if __name__ == "__main__":
    main()
