import sys
import types

# The Python helper has no third-party imports; stub anything that might be
# pulled in by accident so the suite stays offline.
for name in ("openai",):
    sys.modules.setdefault(name, types.ModuleType(name))
