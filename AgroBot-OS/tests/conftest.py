"""All tests use isolated simulation data, irrespective of the deployed .env."""
import os
import tempfile
from pathlib import Path

_runtime = tempfile.TemporaryDirectory(prefix="agrobot-test-")
root = Path(_runtime.name)
os.environ["AGROBOT_SIMULATION_MODE"] = "true"
os.environ["AGROBOT_AUTH_ENABLED"] = "false"
os.environ["AGROBOT_DATA_DIR"] = str(root)
os.environ["AGROBOT_DB_PATH"] = str(root / "test.db")
os.environ["AGROBOT_CAPTURES_DIR"] = str(root / "captures")
os.environ["AGROBOT_MISSIONS_DIR"] = str(root / "missions")
