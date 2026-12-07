import os
import sys
from pathlib import Path

os.environ.setdefault("PYDANTIC_AI_NO_BANNER", "1")
os.environ.setdefault("DATA_DIR", str(Path(__file__).parent / ".data"))  # never touch the app's real database
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
