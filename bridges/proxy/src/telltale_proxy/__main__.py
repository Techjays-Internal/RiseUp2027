"""``python -m telltale_proxy serve|upstream|check`` (see ``serve.py``)."""

import sys

from telltale_proxy.serve import main

sys.exit(main())
