"""F10: prove spike runs with NO network and NO Google creds: block every outbound socket, unset all Google/Gemini env, run the spike."""
import os, socket, sys, runpy, pathlib
for k in list(os.environ):
    if k.startswith(("GOOGLE", "GEMINI", "VERTEX", "ANTHROPIC", "OPENAI")): del os.environ[k]
calls = []
def deny(self, *a, **k): calls.append(a); raise OSError("network blocked by probe")
socket.socket.connect = deny; socket.socket.connect_ex = lambda s, *a: (calls.append(a), 1)[1]
sys.argv = ["spike.py"]; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
runpy.run_path(str(pathlib.Path(__file__).resolve().parents[1] / "spike.py"), run_name="__main__")
print("outbound connection attempts during import+run:", len(calls))
# construct (not call) a Gemini-by-name agent without creds
from google.adk.agents import LlmAgent
a = LlmAgent(name="g", model="gemini-2.5-flash"); print("LlmAgent(model='gemini-2.5-flash') constructs without creds:", type(a.canonical_model).__name__)
