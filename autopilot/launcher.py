import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import ProxyHandler, build_opener
import webbrowser

from .app import create_app, private_ticket, state_root


def is_ready(origin):
    try:
        with build_opener(ProxyHandler({})).open(origin + "/health", timeout=1) as response:
            return json.load(response).get("application") == "AutoPilot AI"
    except (OSError, ValueError):
        return False


def main():
    parser = argparse.ArgumentParser(description="Start the local AutoPilot AI companion.")
    parser.add_argument("--serve", action="store_true", help="Run in the foreground.")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--port", type=int, default=int(os.getenv("AUTOPILOT_PORT", "8788")))
    options = parser.parse_args()
    origin = f"http://127.0.0.1:{options.port}"
    root = state_root()
    if options.serve:
        import uvicorn
        uvicorn.run(create_app(root, options.port), host="127.0.0.1", port=options.port, access_log=False,
                    proxy_headers=False, ws="websockets-sansio")
        return
    if not is_ready(origin):
        root.mkdir(parents=True, exist_ok=True)
        with (root / "companion.log").open("a", encoding="utf-8") as log:
            flags = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
            child = subprocess.Popen(
                [sys.executable, "-m", "autopilot.launcher", "--serve", "--port", str(options.port)],
                stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                cwd=Path(__file__).resolve().parents[1], **flags,
            )
        for _ in range(55):
            if is_ready(origin):
                break
            if child.poll() is not None:
                raise SystemExit(f"Companion exited with code {child.returncode}. See {root / 'companion.log'}.")
            time.sleep(0.2)
        else:
            raise SystemExit(f"Companion did not become ready. See {root / 'companion.log'}.")
    if not options.no_browser:
        webbrowser.open(origin + "/#ticket=" + private_ticket(root), new=2)
    print(f"AutoPilot AI is running at {origin}/")


if __name__ == "__main__":
    main()
