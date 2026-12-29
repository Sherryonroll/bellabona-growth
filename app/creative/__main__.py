"""Dedicated loopback operator entry. Start a single isolated background worker."""
import argparse
import os
import subprocess
import sys
import uvicorn

from ..core import Settings
from ..main import create_app
from .store import Store


def run(stage):
    store = Store(stage)
    config = Settings(GROWTH_PORT=8869 if stage else 8868)
    app = create_app(config, creative=store)
    store.recent()
    server = uvicorn.Config(app,host="127.0.0.1",port=config.port,access_log=False,
                            proxy_headers=False,server_header=False,log_level="warning")
    socket = server.bind_socket()
    file = store.root / "open.html"
    temp = file.with_name(f"launch-{os.getpid()}")
    temp.write_text(f"""<!doctype html><meta name="referrer" content="no-referrer">
    <title>Creative Studio</title><form method="post" action="{config.origin}/session">
    <input type="hidden" name="launch" value="{app.state.access.launch}">
    <button>Open Growth OS</button></form><script>document.forms[0].submit()</script>""", encoding="utf-8")
    temp.replace(file)
    child = subprocess.Popen([sys.executable,"-B","-m","app.creative.worker"]+(["--stage"] if stage else []),
                             creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        print(f"Open private/{store.name}/open.html · private assessment only",flush=True)
        uvicorn.Server(server).run(sockets=[socket])
    finally:
        child.terminate()
        child.wait(timeout=10)
        socket.close()
        file.unlink(missing_ok=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--stage",action="store_true")
    run(parser.parse_args().stage)
