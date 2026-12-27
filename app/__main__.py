"""Run one private operator process with python -m app."""
import os

import uvicorn

from .core import ROOT, Settings
from .main import create_app


def main() -> None:
    config = Settings()
    app = create_app(config)
    directory = ROOT.parent / "private"
    directory.mkdir(exist_ok=True)
    file = directory / "open.html"
    # Acquire the port before replacing the launcher for any existing process.
    server = uvicorn.Config(app, host="127.0.0.1", port=config.port, access_log=False,
                            proxy_headers=False, server_header=False, log_level="warning")
    socket = server.bind_socket()
    temp = directory / f".launch-{os.getpid()}"
    temp.write_text(f"""<!doctype html><meta name="referrer" content="no-referrer">
    <title>Open Growth OS</title><form method="post" action="{config.origin}/session">
    <input type="hidden" name="launch" value="{app.state.access.launch}">
    <button>Open Growth OS</button></form><script>document.forms[0].submit()</script>""", encoding="utf-8")
    temp.replace(file)
    print(f"Growth OS on {config.origin} - open private/open.html to sign in.", flush=True)
    try:
        uvicorn.Server(server).run(sockets=[socket])
    finally:
        socket.close()
        file.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
