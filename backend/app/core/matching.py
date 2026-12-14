"""Product matching and ranking, in code (both engines and the rule policy use it).

1. Exact product: "apple" must never become apple juice, pineapple or apple cider vinegar, and "apple juice"
   must never become apples. A product fits a request when
     - every word of the request (its name, its search phrase, or one of its match words) appears in the
       product name as a WHOLE word ('pineapple' does not contain the word 'apple', 'eggless' is not 'egg'), and
     - the product name has no "different product" word (juice, vinegar, noodles, crumbs, powder, ...) that the
       request didn't ask for ('apple juice' allows juice; 'apple' doesn't).
2. Ranking: among the products that fit, choose by the run's priority
     balanced   lowest cost for the need, but among options within 15% of the cheapest take the best rated,
                then the fastest delivery (the default)
     cheapest   lowest cost for the need, then the best rated
     top_rated  highest rating (with enough reviews), then more reviews, then the lowest cost
     fastest    shortest delivery time, then balanced
   (top_rated and fastest still avoid a pack far bigger than the need)
   Cost for the need = packs needed x pack price, so a 30-egg tray never wins for a need of 2.
   A product rated below MIN_RATING by at least MIN_REVIEWS buyers is never chosen.

"Nearest store": Instamart serves each delivery address from one dark store that Swiggy picks for that address
(normally the nearest). The only per-product signal is the delivery time (`sla`), so "nearest / fastest" ranks
by delivery time.
"""

import math
import re

PRIORITIES = ("balanced", "cheapest", "top_rated", "fastest")
MIN_RATING = 3.5      # below this (with enough reviews) a product is never chosen
MIN_REVIEWS = 50      # fewer reviews than this = rating unknown
BALANCED_SLACK = 1.15  # balanced: options within 15% of the cheapest compete on rating
# top_rated / fastest ignore price, but not waste: an option that leaves more than one whole need spare compared with
# the least wasteful option goes last (no 12-litre crate of milk for a need of 2 because it has the same rating).
UNKNOWN_RATING = 3.8  # what an unrated product counts as in balanced mode

# Words that turn a product into a different product. Allowed only when the request itself contains them.
DIFFERENT_PRODUCT = {
    "juice", "vinegar", "cider", "jam", "jelly", "squash", "syrup", "sauce", "ketchup", "puree", "paste",
    "powder", "flour", "masala", "mix", "chip", "crisp", "noodle", "pasta", "biscuit", "cookie", "cake", "candy",
    "toffee", "chocolate", "crumb", "slice", "canned", "pickle", "chutney", "shampoo", "soap", "wash", "shake",
    "smoothie", "flavour", "flavor", "flavoured", "flavored", "mayonnaise", "mayo", "spread", "bran", "sweetener",
    "whitener", "creamer", "essence", "seasoning", "soup", "ring", "pakoda", "bhujia", "namkeen", "combo",
    "zero", "diet", "lite", "free", "lassi", "buttermilk", "icecream", "kulfi", "halwa", "ladoo", "papad",
    "vermicelli", "semiya", "upma", "dosa", "idli", "batter", "oil", "bar", "drink",
}
# ...except where that word is simply how the product is sold ('atta' is wheat flour, turmeric is a powder,
# a soft drink is a drink).
NATURAL_FORMS = {
    "atta": {"flour"}, "maida": {"flour"}, "besan": {"flour"}, "ragi": {"flour"}, "turmeric": {"powder"},
    "haldi": {"powder"}, "chilli": {"powder"}, "chili": {"powder"}, "coriander": {"powder"}, "dhania": {"powder"},
    "garam": {"masala", "powder"}, "sambar": {"masala", "powder"}, "tea": {"powder", "dust"},
    "coffee": {"powder"}, "sunflower": {"oil"}, "groundnut": {"oil"}, "coconut": set(), "coca": {"drink"},
    "cola": {"drink"}, "coke": {"drink"}, "pepsi": {"drink"}, "sprite": {"drink"}, "soda": {"drink"},
    "thum": {"drink"}, "fanta": {"drink"}, "limca": {"drink"}, "mirinda": {"drink"}, "maaza": {"drink"},
    "chocolate": {"bar"}, "soap": {"bar"},
}
# Words that never decide the product on their own (sizes, marketing, packaging).
FILLER = {
    "fresh", "pack", "packet", "pcs", "piece", "bottle", "loaf", "the", "and", "with", "for", "more", "extra", "some",
    "premium", "daily", "best", "good", "quality", "original", "taste", "regular", "classic", "of", "kg", "gm", "ml",
    "ltr", "litre", "liter", "dozen", "approx", "nos", "unit", "item",
}


def tokens(text: str) -> list[str]:
    out = []
    for w in re.split(r"[^a-z0-9]+", (text or "").lower()):
        if len(w) < 2 or w.isdigit():
            continue
        if len(w) > 3 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 3 and w.endswith("es") and w[:-2].endswith(("ch", "sh", "to")):
            w = w[:-2]
        elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def request_phrases(item: dict) -> list[list[str]]:
    """The ways an item can be named: its name, its search phrase and each match word, as word lists."""
    raw = [item.get("name", ""), item.get("search_query", "")] + re.split(r"[,\n]", item.get("match", "") or "")
    phrases = []
    for r in raw:
        t = [w for w in tokens(r) if w not in FILLER]
        if t and t not in phrases:
            phrases.append(t)
    return phrases


# Other names for the same thing, added to a product's words ('Coca-Cola' is also 'coke', curd is 'dahi').
ALIASES = {"dahi": {"curd"}, "curd": {"dahi"}, "pyaz": {"onion"}, "onion": {"pyaz"}, "tamatar": {"tomato"},
           "tomato": {"tamatar"}, "haldi": {"turmeric"}, "turmeric": {"haldi"}, "arhar": {"toor"}, "toor": {"arhar"},
           "chakki": {"atta"}, "cheeni": {"sugar"}, "sugar": {"cheeni"}, "namak": {"salt"}, "salt": {"namak"},
           "nimbu": {"lemon"}, "lemon": {"nimbu"}, "anda": {"egg"}, "egg": {"anda"}, "doodh": {"milk"}, "milk": {"doodh"}}


# Tamil / Hindi words people type for kitchen items (Tanglish requests), mapped to the English item word.
TRANSLATE = {"arisi": "rice", "sakkarai": "sugar", "sakkara": "sugar", "cheeni": "sugar", "paal": "milk",
             "doodh": "milk", "muttai": "egg", "anda": "egg", "vengayam": "onion", "pyaz": "onion", "thakkali": "tomato",
             "tamatar": "tomato", "ennai": "oil", "uppu": "salt", "namak": "salt", "manjal": "turmeric", "haldi": "turmeric",
             "paruppu": "dal", "aata": "atta", "godhumai": "atta", "chai": "tea", "theyilai": "tea", "thayir": "curd",
             "dahi": "curd", "rotti": "bread", "elumichai": "lemon", "nimbu": "lemon", "seb": "apple"}


def translate(text: str) -> str:
    """Append the English word for every Tamil/Hindi kitchen word in the text ('arisi venum' -> '... rice')."""
    extra = [TRANSLATE[w] for w in re.split(r"[^a-z]+", (text or "").lower()) if w in TRANSLATE]
    return (text or "") + (" " + " ".join(extra) if extra else "")


def product_words(product_name: str) -> set[str]:
    name = set(tokens(product_name))
    for w in list(name):
        name |= ALIASES.get(w, set())
    if {"coca", "cola"} <= name:
        name.add("coke")
    return name


def same_product(item: dict, product_name: str) -> str | None:
    """None when the product is the item the user means; otherwise the reason it is a different product."""
    name = product_words(product_name)
    phrases = request_phrases(item)
    if not phrases:
        return None
    if not any(all(w in name for w in p) for p in phrases):
        want = " / ".join(" ".join(p) for p in phrases[:2])
        return f"this is not '{want}' (the name must contain those words as whole words)"
    asked = {w for p in phrases for w in p}
    natural = set().union(*(NATURAL_FORMS.get(w, set()) for w in asked))
    extra = sorted((name & DIFFERENT_PRODUCT) - asked - natural)
    if extra:
        return f"'{extra[0]}' makes it a different product from what was asked for"
    return None


def pack_units(size: str) -> int | None:
    """'6 pieces' -> 6, '2 Pieces x 2' -> 4, '1 dozen' -> 12, '4 pieces (approx. 500 g)' -> 4. None for weights."""
    s = (size or "").lower()
    mult = 1
    m = re.search(r"\bx\s*(\d+)\b", s)
    if m:
        mult = int(m.group(1))
    if "dozen" in s:
        n = re.search(r"(\d+)\s*dozen", s)
        return (int(n.group(1)) if n else 1) * 12 * mult
    m = re.search(r"(\d+)\s*(pieces|piece|pcs|pc|eggs|units|nos|bottles|bottle|cans|can|packs|pack)\b", s)
    if m:
        return int(m.group(1)) * mult
    return mult if mult > 1 else None  # '500 ml x 2' = 2 packets


def rating_of(variant: dict) -> tuple[float | None, int]:
    r = variant.get("rating")
    if not isinstance(r, dict):
        return None, 0
    try:
        value = float(r.get("value"))
    except (TypeError, ValueError):
        return None, 0
    count = str(r.get("count") or "0").lower().replace(",", "").strip()
    mult = 1000 if count.endswith("k") else 100000 if count.endswith("l") else 1
    try:
        n = int(float(count.rstrip("kl") or 0) * mult)
    except ValueError:
        n = 0
    return value, n


def eta_minutes(variant: dict) -> int | None:
    sla = variant.get("sla")
    if not isinstance(sla, dict):
        return None
    try:
        v = int(float(sla.get("value")))
    except (TypeError, ValueError):
        return None
    return v * 60 if str(sla.get("unit", "")).upper().startswith("H") else v


def is_ad(product: dict, variant: dict) -> bool:
    badges = product.get("badges") or []
    return bool(product.get("isPromoted")) or any(isinstance(b, dict) and "AD" in str(b.get("type", "")) for b in badges)


def low_rated(variant: dict) -> str | None:
    value, n = rating_of(variant)
    if value is not None and n >= MIN_REVIEWS and value < MIN_RATING:
        return f"rated {value:g}★ by {n} buyers, below the {MIN_RATING:g}★ minimum"
    return None


def detect_priority(message: str) -> str | None:
    """A priority stated in the user's own message ('cheapest', 'best rated', 'urgent'), or None."""
    m = (message or "").lower()
    if re.search(r"\b(cheap|cheapest|cheaper|lowest price|low price|budget|sasta|kammi vilai|less price|economical)\b", m):
        return "cheapest"
    if re.search(r"\b(best|top|highest|high|good)[ -]?(rated|rating|ratings|reviewed|quality)\b|\bbest quality\b", m):
        return "top_rated"
    if re.search(r"\b(fastest|fast|urgent|urgently|asap|quick|quickly|immediately|right now|nearest|closest|seekiram)\b", m):
        return "fastest"
    return None


def rank(cands: list[dict], need: int, by_packs: bool, priority: str) -> list[dict]:
    """Order eligible candidates (dicts with price, units, rating, reviews, eta_min, max_quantity) for one need.
    Adds packs_for_need / cost_for_need to each. The first one is the pick."""
    for c in cands:
        units = 1 if by_packs else max(1, c.get("units") or 1)
        packs = need if by_packs else math.ceil(need / units)
        c["packs_for_need"] = min(packs, c.get("max_quantity") or packs)
        c["cost_for_need"] = round(c["packs_for_need"] * c["price"], 2)
        c["covers_need"] = c["packs_for_need"] >= packs  # Swiggy's per-order cap can make a pack fall short
    if not cands:
        return []

    def q(c):
        return c["rating"] if c.get("rating") is not None and c.get("reviews", 0) >= MIN_REVIEWS else None

    def eta(c):
        return c["eta_min"] if c.get("eta_min") is not None else 999

    full = [c for c in cands if c["covers_need"]] or cands
    cheapest = min(c["cost_for_need"] for c in full)

    def balanced(c):
        near = c["cost_for_need"] <= cheapest * BALANCED_SLACK
        return (not near, -(q(c) if q(c) is not None else UNKNOWN_RATING), eta(c), c["cost_for_need"], c.get("ad", False))

    def spare(c):
        units = 1 if by_packs else max(1, c.get("units") or 1)
        return c["packs_for_need"] * units - need

    least = min(spare(c) for c in full)

    def over(c):
        return spare(c) > least + need

    keys = {
        "cheapest": lambda c: (c["cost_for_need"], -(q(c) or 0), eta(c)),
        "top_rated": lambda c: (over(c), -(q(c) or 0), -c.get("reviews", 0), c["cost_for_need"], eta(c)),
        "fastest": lambda c: (over(c), eta(c)) + balanced(c),
        "balanced": balanced,
    }
    key = keys.get(priority, balanced)
    return sorted(cands, key=lambda c: (not c["covers_need"],) + key(c))  # covering the need comes first


PRIORITY_TEXT = {
    "balanced": "lowest cost for the need; among options within 15% of it, the best rated, then the fastest delivery",
    "cheapest": "lowest cost for the need (the user asked for the cheapest)",
    "top_rated": "highest rating with at least 50 reviews (the user asked for the best rated)",
    "fastest": "shortest delivery time (the user asked for it fast / from the nearest store)",
}
