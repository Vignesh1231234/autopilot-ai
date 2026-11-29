"""Entrypoint for the loopback-published Compose service."""

import uvicorn

from .app import create_app


if __name__ == "__main__":
    uvicorn.run(create_app(), host="0.0.0.0", port=8788, proxy_headers=False,
                access_log=False, ws="websockets-sansio")
