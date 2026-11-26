import os
import tempfile
from pathlib import Path
import secrets

os.environ.setdefault("JWT_SECRET", secrets.token_urlsafe(40))
# Never migrate the developer's real database when running the test suite.
_test_dir = tempfile.TemporaryDirectory()
os.environ["DATABASE_URL"] = "sqlite:///" + str(Path(_test_dir.name) / "lifespan.db")
