"""Send log records from test runs to a temporary file, not the project's logs/agent.log."""

import os
import tempfile

os.environ["LOG_FILE"] = os.path.join(tempfile.mkdtemp(prefix="weather-agent-logs-"), "test.log")
