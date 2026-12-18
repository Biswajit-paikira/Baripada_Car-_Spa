"""Module entrypoint supporting `python -m app` with HOST and PORT env vars."""

import uvicorn

from app.config import get_settings

if __name__ == "__main__":
    cfg = get_settings()
    uvicorn.run(
        "app.main:app",
        host=cfg.host,
        port=cfg.port,
        proxy_headers=True,
        forwarded_allow_ips="*",
    )
