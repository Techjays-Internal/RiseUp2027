"""Generate the synthetic plate photos and their labels for the recognition suite.

    uv run python -m evals.make_plates                 # labels + any missing images
    uv run python -m evals.make_plates --labels-only   # rewrite plates.json, no image calls
    uv run python -m evals.make_plates --only dal-rice --force

The photos are SYNTHETIC: an image model draws each plate from a written spec with known
portions. Labels (foods, grams, expected kcal range) come from the spec and from FoodData
Central per-100 g values recorded in evals/data/fdc_fixtures.json; the expected range is the
plate's kcal +/-20%. Images are saved as 768-px JPEGs (quality ~80, under ~150 KB).

Image models: gemini-3.1-flash-image, falling back to gemini-3-pro-image. They need a key
with image-generation quota (the free tier has none).
"""

import argparse
import contextlib
import logging
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from evals.paths import FDC_FIXTURES, PLATES_DIR, read_json, write_json
from evals.paths import PLATES as PLATES_JSON

log = logging.getLogger("evals")

IMAGE_MODELS = ("gemini-3.1-flash-image", "gemini-3-pro-image")
MAX_SIDE = 768
MAX_BYTES = 150_000
SPREAD = 0.20

STYLE = (
    "A realistic smartphone photo taken from directly overhead (top-down), of {scene}, on {surface}. "
    "Natural window light with soft shadows. The whole plate is in frame and fills most of the picture. "
    "Home-style food, true-to-life portion sizes. No text, no labels, no watermark, no people, no hands, "
    "and no cutlery covering the food."
)

# Each food: (name as a person would say it, grams, (FDC search, fdcId) in fdc_fixtures.json,
# how it looks in the photo with its portion).
PLATE_SPECS = [
    {
        "id": "dal-rice",
        "cuisine": "South Asian",
        "surface": "a dark wooden table",
        "foods": [
            (
                "dal",
                200,
                ("dal", 2707427),
                "a small steel bowl of yellow lentil dal, about 200 g (one small bowl)",
            ),
            (
                "white rice",
                180,
                ("white rice", 2708408),
                "a mound of plain steamed white rice, about 180 g (one cup)",
            ),
        ],
    },
    {
        "id": "chicken-biryani",
        "cuisine": "South Asian",
        "surface": "a white marble counter",
        "foods": [
            (
                "chicken biryani",
                350,
                ("chicken biryani", 2706538),
                "a generous plate of chicken biryani: long-grain rice with two chicken pieces, about 350 g",
            ),
        ],
    },
    {
        "id": "chicken-curry-rice",
        "cuisine": "South Asian",
        "surface": "a light wooden table",
        "foods": [
            (
                "chicken curry",
                220,
                ("chicken biryani", 2706437),
                "a bowl of chicken curry in an orange-brown gravy, about 220 g (one bowl)",
            ),
            (
                "white rice",
                150,
                ("white rice", 2708408),
                "plain white rice beside it, about 150 g (three-quarters of a cup)",
            ),
        ],
    },
    {
        "id": "thali-eggplant-dal-rice",
        "cuisine": "South Asian",
        "surface": "a steel thali tray on a wooden table",
        "foods": [
            (
                "fried eggplant",
                100,
                ("stuffed eggplant", 2710048),
                "a few slices of pan-fried eggplant, about 100 g",
            ),
            ("dal", 150, ("dal", 2707427), "a small bowl of yellow dal, about 150 g"),
            ("white rice", 150, ("white rice", 2708408), "a portion of white rice, about 150 g"),
        ],
    },
    {
        "id": "eggs-toast",
        "cuisine": "Breakfast",
        "surface": "a pale blue tablecloth",
        "foods": [
            (
                "boiled eggs",
                100,
                ("boiled egg", 2707154),
                "two peeled hard-boiled eggs cut in half, about 100 g in total",
            ),
            ("toast", 50, ("toast", 2707599), "two slices of toasted white bread, about 50 g in total"),
        ],
    },
    {
        "id": "banana",
        "cuisine": "Fruit",
        "surface": "a white kitchen counter",
        "foods": [
            ("banana", 120, ("banana", 2709224), "one medium ripe yellow banana, peeled flesh about 120 g")
        ],
    },
    {
        "id": "fish-potatoes-broccoli",
        "cuisine": "Western",
        "surface": "a grey stone table",
        "foods": [
            ("fried fish", 150, ("fried fish", 2706227), "one breaded fried fish fillet, about 150 g"),
            ("boiled potatoes", 150, ("boiled egg", 2709385), "a few boiled potato halves, about 150 g"),
            ("broccoli", 80, ("boiled egg", 168510), "boiled broccoli florets, about 80 g"),
        ],
    },
    {
        "id": "orange-chicken-rice",
        "cuisine": "Chinese-American",
        "surface": "a black table",
        "foods": [
            (
                "orange chicken",
                200,
                ("chicken biryani", 2706443),
                "glossy orange chicken pieces in sauce, about 200 g",
            ),
            ("steamed rice", 150, ("white rice", 169712), "a scoop of steamed white rice, about 150 g"),
        ],
    },
    {
        "id": "eggplant-parmesan",
        "cuisine": "Italian-American",
        "surface": "a rustic wooden table",
        "foods": [
            (
                "eggplant parmesan",
                250,
                ("stuffed eggplant", 2710050),
                "a square of baked eggplant parmesan with tomato sauce and melted cheese, about 250 g",
            ),
        ],
    },
    {
        "id": "black-beans-rice",
        "cuisine": "Latin American",
        "surface": "a terracotta-coloured table",
        "foods": [
            (
                "black beans and rice",
                300,
                ("white rice", 2708994),
                "a plate of black beans mixed with white rice, about 300 g",
            ),
        ],
    },
    {
        "id": "shrimp-asparagus-rice",
        "cuisine": "Western",
        "surface": "a white tablecloth",
        "foods": [
            ("steamed shrimp", 120, ("boiled egg", 2706363), "about ten steamed pink shrimp, about 120 g"),
            ("asparagus", 90, ("boiled egg", 168390), "a few spears of boiled green asparagus, about 90 g"),
            ("white rice", 150, ("white rice", 2708408), "a portion of white rice, about 150 g"),
        ],
    },
    {
        "id": "chicken-enchiladas",
        "cuisine": "Mexican",
        "surface": "a colourful woven placemat",
        "foods": [
            (
                "chicken enchiladas",
                300,
                ("chicken biryani", 2708568),
                "two chicken enchiladas in red sauce with a little melted cheese, about 300 g in total",
            ),
        ],
    },
]


def _fdc_index() -> dict[tuple[str, int], dict]:
    index = {}
    for query, entry in read_json(FDC_FIXTURES)["searches"].items():
        for food in entry["foods"]:
            index[(query, food["fdcId"])] = food
    return index


def _kcal_per_100g(food: dict) -> float:
    for n in food["foodNutrients"]:
        if str(n["nutrientNumber"]) == "208" and str(n.get("unitName", "")).upper() == "KCAL":
            return float(n["value"])
    raise ValueError(f"no kcal value for {food['description']}")


def prompt_for(plate: dict) -> str:
    parts = [f[3] for f in plate["foods"]]
    scene = parts[0] if len(parts) == 1 else "one plate with " + "; ".join(parts)
    return STYLE.format(scene=scene, surface=plate["surface"])


def labels() -> list[dict]:
    """plates.json: what is on each plate and the calorie range a good estimate falls in."""
    index = _fdc_index()
    out = []
    for plate in PLATE_SPECS:
        foods = []
        for name, grams, key, _looks in plate["foods"]:
            fdc = index[key]
            per100 = _kcal_per_100g(fdc)
            foods.append(
                {
                    "name": name,
                    "grams": grams,
                    "fdc_id": fdc["fdcId"],
                    "fdc_description": fdc["description"],
                    "kcal_per_100g": per100,
                    "kcal": round(per100 * grams / 100),
                }
            )
        kcal = sum(f["kcal_per_100g"] * f["grams"] / 100 for f in foods)
        out.append(
            {
                "id": plate["id"],
                "image": f"plates/{plate['id']}.jpg",
                "cuisine": plate["cuisine"],
                "kind": "single" if len(foods) == 1 else "mixed",
                "foods": foods,
                "kcal": round(kcal),
                "expected_kcal_low": round(kcal * (1 - SPREAD)),
                "expected_kcal_high": round(kcal * (1 + SPREAD)),
                "prompt": prompt_for(plate),
            }
        )
    return out


def write_labels(image_models: dict[str, str] | None = None) -> list[dict]:
    old = {p["id"]: p for p in read_json(PLATES_JSON)["plates"]} if PLATES_JSON.exists() else {}
    plates = labels()
    for p in plates:
        model = (image_models or {}).get(p["id"]) or old.get(p["id"], {}).get("image_model")
        p["image_model"] = model if (PLATES_JSON.parent / p["image"]).exists() else None
    write_json(
        PLATES_JSON,
        {
            "about": "Synthetic plate photos for the recognition suite, drawn by an image model from the "
            "prompt below. Expected kcal range = sum of grams x FoodData Central kcal/100 g, +/-20%. "
            "image_model is null when the image has not been generated yet (run evals.make_plates).",
            "plates": plates,
        },
    )
    return plates


def generate_image(client, prompt: str) -> tuple[bytes, str]:
    from google.genai import types

    config = types.GenerateContentConfig(
        response_modalities=["IMAGE"], image_config=types.ImageConfig(aspect_ratio="4:3")
    )
    errors = []
    for model in IMAGE_MODELS:
        try:
            resp = client.models.generate_content(model=model, contents=prompt, config=config)
            for part in resp.candidates[0].content.parts or []:
                if part.inline_data and part.inline_data.data:
                    return part.inline_data.data, model
            errors.append(f"{model}: no image in the response")
        except Exception as e:
            errors.append(f"{model}: {type(e).__name__}: {str(e)[:160]}")
    raise RuntimeError("; ".join(errors))


def to_jpeg(data: bytes, out: Path) -> int:
    """Resize to MAX_SIDE px on the long side and save as JPEG under MAX_BYTES. Uses Pillow when
    installed, otherwise macOS `sips`."""
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "src.img"
        src.write_bytes(data)
        for quality in (80, 72, 64, 56):
            _convert(src, out, quality)
            if out.stat().st_size <= MAX_BYTES:
                break
    return out.stat().st_size


def _convert(src: Path, out: Path, quality: int) -> None:
    try:
        from PIL import Image  # optional
    except ImportError:
        sips = shutil.which("sips")
        if not sips:
            raise RuntimeError("needs Pillow (pip install pillow) or macOS sips to resize images") from None
        subprocess.run(  # noqa: S603 (fixed arguments, our own temp file)
            [
                sips,
                "-s",
                "format",
                "jpeg",
                "-s",
                "formatOptions",
                str(quality),
                "-Z",
                str(MAX_SIDE),
                str(src),
                "--out",
                str(out),
            ],
            check=True,
            capture_output=True,
        )
        return
    with Image.open(src) as im:
        im = im.convert("RGB")
        im.thumbnail((MAX_SIDE, MAX_SIDE))
        im.save(out, "JPEG", quality=quality, optimize=True)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--labels-only", action="store_true", help="write plates.json without generating images")
    p.add_argument("--only", nargs="*", help="plate ids to generate")
    p.add_argument("--force", action="store_true", help="regenerate images that already exist")
    args = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(message)s")

    plates = write_labels()
    if args.labels_only:
        print(f"wrote {PLATES_JSON} ({len(plates)} plates)")
        return 0

    from google import genai

    from evals.harness import gemini_key

    key = gemini_key()
    if not key:
        print("GEMINI_API_KEY is not set", file=sys.stderr)
        return 2
    client = genai.Client(api_key=key)
    made: dict[str, str] = {}
    failed = []
    for plate in plates:
        if args.only and plate["id"] not in args.only:
            continue
        out = PLATES_DIR / f"{plate['id']}.jpg"
        if out.exists() and not args.force:
            continue
        t = time.monotonic()
        try:
            data, model = generate_image(client, plate["prompt"])
        except RuntimeError as e:
            failed.append(plate["id"])
            print(f"{plate['id']}: FAILED {e}", file=sys.stderr)
            continue
        size = to_jpeg(data, out)
        made[plate["id"]] = model
        print(f"{plate['id']}: {model}, {size / 1000:.0f} KB, {time.monotonic() - t:.0f} s")
    write_labels(made)
    total = sum(f.stat().st_size for f in PLATES_DIR.glob("*.jpg")) if PLATES_DIR.exists() else 0
    print(f"{len(made)} generated, {len(failed)} failed; plates total {total / 1000:.0f} KB")
    with contextlib.suppress(Exception):
        client.close()
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
