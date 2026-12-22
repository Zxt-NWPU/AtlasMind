"""Local development entry point for the mobile reference client."""

from pathlib import Path
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from .api import app

ROOT = Path(__file__).resolve().parents[3]
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
)


@app.get("/design/{name}")
def design(name: str):
    from fastapi import HTTPException

    if name not in ("style.css", "avatars.png"):
        raise HTTPException(404)
    return FileResponse(ROOT / "prototype" / name)


app.mount(
    "/", StaticFiles(directory=ROOT / "apps/reference", html=True), name="reference"
)
