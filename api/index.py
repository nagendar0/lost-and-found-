"""Vercel Python serverless entrypoint exporting the FastAPI app."""

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

try:
    from app.main import app
except Exception as exc:  # pragma: no cover
    import json

    _err = json.dumps({"startup_error": type(exc).__name__, "message": str(exc)}).encode("utf-8")

    async def app(scope: dict[str, object], receive: object, send: object) -> None:  # type: ignore[no-redef]
        await send(  # type: ignore[operator]
            {
                "type": "http.response.start",
                "status": 500,
                "headers": [(b"content-type", b"application/json")],
            }
        )
        await send({"type": "http.response.body", "body": _err})  # type: ignore[operator]


__all__ = ["app"]
