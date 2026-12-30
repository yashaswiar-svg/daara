"""Run a local FastAPI server. Wait for startup before opening a browser."""

import os
import sys
import threading
import time
import webbrowser
from pathlib import Path

import uvicorn


def show(server, url):
    for _ in range(300):
        if server.started:
            webbrowser.open(url)
            return
        time.sleep(0.2)


if __name__ == "__main__":
    os.chdir(Path(__file__).resolve().parent)
    port = int(os.getenv("DHAAGA_PORT", "8000"))
    url = f"http://127.0.0.1:{port}/"
    config = uvicorn.Config(
        "studio.app:app", host="127.0.0.1", port=port, access_log=False
    )
    server = uvicorn.Server(config)
    print(f"Dhaaga Studio will open at {url}", flush=True)
    if "--no-browser" not in sys.argv:
        threading.Thread(target=show, args=(server, url), daemon=True).start()
    server.run()
