"""The outlets Story Check reads.

Selection rule (see DECISIONS.md): widely read English-language outlets with a public
RSS feed whose article pages can be fetched, at least two per region where possible.
The country and region of an outlet come from this table, never from the model.
No outlet carries a political label.
"""
from __future__ import annotations

OUTLETS = {
    "bbc": {"name": "BBC News", "country": "UK", "region": "Europe",
            "feeds": ["https://feeds.bbci.co.uk/news/world/rss.xml"]},
    "guardian": {"name": "The Guardian", "country": "UK", "region": "Europe",
                 "feeds": ["https://www.theguardian.com/world/rss"]},
    "dw": {"name": "Deutsche Welle", "country": "Germany", "region": "Europe",
           "feeds": ["https://rss.dw.com/rdf/rss-en-world"]},
    "france24": {"name": "France 24", "country": "France", "region": "Europe",
                 "feeds": ["https://www.france24.com/en/rss"]},
    "npr": {"name": "NPR", "country": "USA", "region": "North America",
            "feeds": ["https://feeds.npr.org/1004/rss.xml"]},
    "fox": {"name": "Fox News", "country": "USA", "region": "North America",
            "feeds": ["https://moxie.foxnews.com/google-publisher/world.xml"]},
    "cbs": {"name": "CBS News", "country": "USA", "region": "North America",
            "feeds": ["https://www.cbsnews.com/latest/rss/world"]},
    "abc": {"name": "ABC News", "country": "USA", "region": "North America",
            "feeds": ["https://abcnews.go.com/abcnews/internationalheadlines"]},
    "aljazeera": {"name": "Al Jazeera", "country": "Qatar", "region": "Middle East",
                  "feeds": ["https://www.aljazeera.com/xml/rss/all.xml"]},
    "thehindu": {"name": "The Hindu", "country": "India", "region": "South Asia",
                 "feeds": ["https://www.thehindu.com/news/international/feeder/default.rss"]},
    "indianexpress": {"name": "The Indian Express", "country": "India", "region": "South Asia",
                      "feeds": ["https://indianexpress.com/section/world/feed/"]},
    "ndtv": {"name": "NDTV", "country": "India", "region": "South Asia",
             "feeds": ["https://feeds.feedburner.com/ndtvnews-world-news"]},
    "abcau": {"name": "ABC News Australia", "country": "Australia", "region": "Asia-Pacific",
              "feeds": ["https://www.abc.net.au/news/feed/51120/rss.xml"]},
    "cna": {"name": "CNA", "country": "Singapore", "region": "Asia-Pacific",
            "feeds": ["https://www.channelnewsasia.com/api/v1/rss-outbound-feed?_format=xml&category=6311"]},
}
