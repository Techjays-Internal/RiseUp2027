import os; os.environ["PYDANTIC_AI_NO_BANNER"]="1"
import pathlib, tempfile
from pydantic_ai.messages import ModelResponse, ToolCallPart
from pydantic_ai.models.function import FunctionModel
from verify_offline import load
import spike
from agent.trace import Trace
key, store, period = load("03_sqli_single_a")
seen=[]; script=iter([{"verdict":"attack","summary":"x","evidence":["r_nope"]},{"verdict":"maybe","summary":"x"},{"verdict":"benign","summary":"ok"}])
def f(messages, info):
    for p in messages[-1].parts:
        seen.append((type(p).__name__, str(getattr(p,"content",p))[:230]))
    return ModelResponse(parts=[ToolCallPart(info.output_tools[0].name, next(script))])
spike.investigate(period, store, model=FunctionModel(f), trace=Trace(directory=pathlib.Path(tempfile.mkdtemp())))
for s in seen: print(s)
