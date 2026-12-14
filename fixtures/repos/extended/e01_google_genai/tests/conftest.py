import sys
import types

google = types.ModuleType("google")
google.__path__ = []
genai = types.ModuleType("google.genai")
genai.Client = object
google.genai = genai
sys.modules["google"] = google
sys.modules["google.genai"] = genai
