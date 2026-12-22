from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

DIST = Path(__file__).resolve().parents[2] / "web" / "dist"
CSP = (
    "default-src 'self'; img-src 'self' data:; object-src 'none'; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
)

router = APIRouter(include_in_schema=False)
assets = StaticFiles(directory=DIST / "assets", check_dir=False)


@router.get("/")
async def index() -> FileResponse:
    page = DIST / "index.html"
    if not page.is_file():
        raise HTTPException(404, "The web UI is not built. Run: npm --prefix web run build")
    return FileResponse(page, headers={"Content-Security-Policy": CSP})
