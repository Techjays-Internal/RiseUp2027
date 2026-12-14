from slugs import slugify, truncate_slug, unique_slug


def test_slugify_basic():
    assert slugify("Hello World") == "hello-world"


def test_slugify_strips_symbols():
    assert slugify("  Rock & Roll!  ") == "rock-roll"
    assert slugify("a__b", sep="_") == "a_b"


def test_truncate_slug():
    assert truncate_slug("short") == "short"
    assert truncate_slug("a-very-long-slug-that-goes-on", limit=10) == "a-very-lon"


def test_unique_slug():
    assert unique_slug("post", set()) == "post"
    assert unique_slug("post", {"post", "post-2"}) == "post-3"
