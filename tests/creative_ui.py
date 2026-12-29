"""Staging browser exercise with a disposable loopback credential and isolated worker."""
import json
import secrets
import subprocess
import sys
import threading
import time

import uvicorn

from app.campaign import Session
from app.core import Settings
from app.creative.store import Store
from app.main import create_app
from tests.creative_stage import seed


def main():
    seed()
    store=Store(True)
    settings=Settings(GROWTH_PORT=8869)
    app=create_app(settings,creative=store)
    config=uvicorn.Config(app,host="127.0.0.1",port=8869,access_log=False,log_level="warning")
    socket=config.bind_socket()
    server=uvicorn.Server(config)
    thread=threading.Thread(target=server.run,kwargs={"sockets":[socket]},daemon=True)
    file=store.root/"open.html"
    thread.start()
    worker=subprocess.Popen([sys.executable,"-B","-m","app.creative.worker","--stage"],
                            creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        for _ in range(100):
            if server.started:
                break
            time.sleep(.05)
        assert server.started
        file.write_text(f"""<!doctype html><form method="post" action="{settings.origin}/session">
            <input type="hidden" name="launch" value="{app.state.access.launch}">
            </form><script>document.forms[0].submit()</script>""",encoding="utf-8")
        subprocess.run(["node","tests/creative_browser.cjs","change","--stage"],check=True,timeout=80)
        token=secrets.token_urlsafe(32)
        app.state.access.sessions[token]=Session()
        subprocess.run(["node","tests/dashboard_rail.cjs"],check=True,timeout=90,
                       input=json.dumps(dict(origin=settings.origin,token=token)),text=True)
    finally:
        server.should_exit=True
        thread.join(5)
        file.unlink(missing_ok=True)
        worker.terminate()
        worker.wait(timeout=5)
        socket.close()


if __name__=="__main__":
    main()
