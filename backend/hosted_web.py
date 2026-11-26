"""Serve the built React application and BilikiFlight API on one origin."""
import os
from pathlib import Path

from starlette.datastructures import Headers
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

# CORS, password-reset links and the origin check must use the public URL.
if os.environ.get("RENDER_EXTERNAL_URL"):
    os.environ.setdefault("FRONTEND_ORIGIN", os.environ["RENDER_EXTERNAL_URL"])

from app.main import app


class Frontend(StaticFiles):
    async def get_response(self, path, scope):
        parts = Path(path).parts
        if parts and parts[0] == "api":
            raise HTTPException(status_code=404)
        try:
            return await super().get_response(path, scope)
        except HTTPException as error:
            # React Router handles navigation; missing assets keep their 404.
            if (
                error.status_code != 404
                or scope["method"] not in {"GET", "HEAD"}
                or "text/html" not in Headers(scope=scope).get("accept", "")
                or (parts and parts[0] in {"assets", "images"})
                or any(part.startswith(".") for part in parts)
                or Path(path).suffix
            ):
                raise
            return await super().get_response("index.html", scope)


dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if not (dist / "index.html").is_file():
    raise RuntimeError("Compilez le frontend avec npm run build avant le démarrage.")
app.mount("/", Frontend(directory=dist, html=True), name="frontend")
