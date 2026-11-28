import secrets
from pathlib import Path

from fastapi import FastAPI, HTTPException
from starlette.responses import FileResponse, JSONResponse

from . import device_api, phone, public_api, tools
from .config import get_settings


class BearerAuth:
    """ASGI wrapper: every /mcp request needs Authorization: Bearer <MCP_TOKEN>."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope["headers"])
            got = headers.get(b"authorization", b"").decode()
            token = get_settings().mcp_token
            if not token or not secrets.compare_digest(got, f"Bearer {token}"):
                await JSONResponse({"error": "unauthorized"}, status_code=401)(scope, receive, send)
                return
        await self.app(scope, receive, send)


mcp_app = tools.mcp.http_app(path="/", stateless_http=True, json_response=True)
app = FastAPI(title="GigBuddy", lifespan=mcp_app.lifespan)
app.include_router(device_api.router)
app.include_router(public_api.router)
app.include_router(phone.router)
app.mount("/mcp", BearerAuth(mcp_app))


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/pitch", include_in_schema=False)
def pitch():
    """Public pitch deck: a single self-contained HTML file dropped into DATA_DIR (not in git)."""
    deck = Path(get_settings().data_dir) / "pitch.html"
    if not deck.is_file():
        raise HTTPException(404, "no pitch deck uploaded")
    return FileResponse(deck, media_type="text/html")
