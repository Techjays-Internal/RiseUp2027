import sys
import types

litellm = types.ModuleType("litellm")
litellm.acompletion = None
sys.modules["litellm"] = litellm
