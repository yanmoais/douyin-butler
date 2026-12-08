"""Entrypoint for running Douyin Butler locally (`python server.py`)."""
from __future__ import annotations

import uvicorn

from backend.app import app
from backend.config import HOST, PORT

if __name__ == "__main__":
    uvicorn.run(app, host=HOST, port=PORT, log_level="info")
