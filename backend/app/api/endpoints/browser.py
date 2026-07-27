import asyncio
import shlex

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

router = APIRouter()

ALLOWED_PREFIXES = (
    "https://www.facebook.com/",
    "https://facebook.com/",
    "https://m.facebook.com/",
    "https://www.instagram.com/",
    "https://instagram.com/",
    "https://www.tiktok.com/",
    "https://tiktok.com/",
    "https://www.youtube.com/",
    "https://youtube.com/",
    "https://youtu.be/",
    "https://www.youtube-nocookie.com/",
    "https://accounts.google.com/",
    "https://trendgen.pro/",
    "https://app.trendgen.pro/",
    "https://browser.trendgen.pro/",
)


class OpenUrlIn(BaseModel):
    url: str = Field(..., min_length=8, max_length=4000)


def _safe_url(url: str) -> str:
    u = (url or "").strip()
    if not u.startswith("https://"):
        raise HTTPException(status_code=400, detail="Only https URLs allowed")
    if not any(u.startswith(p) for p in ALLOWED_PREFIXES):
        raise HTTPException(status_code=400, detail="URL host not allowed")
    return u


@router.post("/open")
async def open_in_browser(body: OpenUrlIn):
    """Open URL in shared Trend Browser (MVP). Later: per-user session."""
    url = _safe_url(body.url)
    inner = (
        f"export DISPLAY=:1; "
        f"chromium --new-window {shlex.quote(url)} >/dev/null 2>&1 &"
    )
    cmd = f"docker exec -u abc trendgen_browser bash -lc {shlex.quote(inner)}"

    try:
        proc = await asyncio.create_subprocess_shell(
            cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=20)
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="browser open timeout")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"browser open failed: {e}")

    if proc.returncode != 0:
        err = (stderr or b"").decode(errors="replace")[:800]
        out = (stdout or b"").decode(errors="replace")[:400]
        raise HTTPException(
            status_code=500,
            detail=f"docker exec rc={proc.returncode}: {err or out or 'unknown'}",
        )

    return {"ok": True, "opened": url}
