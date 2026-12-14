import re


def slugify(text, sep="-"):
    text = text.strip().lower()
    text = re.sub(r"[^a-z0-9]+", sep, text)
    return text.strip(sep)


def truncate_slug(slug, limit=20):
    if len(slug) <= limit:
        return slug
    return slug[:limit].rstrip("-")


def unique_slug(slug, existing):
    if slug not in existing:
        return slug
    n = 2
    for n in range(2, len(existing) + 3):
        candidate = f"{slug}-{n}"
        if candidate not in existing:
            return candidate
    return f"{slug}-{n + 1}"
