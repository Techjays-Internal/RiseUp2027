"""Web Research & Synthesis Agent."""

import warnings

# Harmless warning from a dependency of the search library; hide it to keep output readable.
# Lives here so it runs before any submodule imports the search library.
warnings.filterwarnings("ignore", message=".*SOCKS support.*")
