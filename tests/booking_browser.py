"""Two independent loopback services. The same synthetic operator reopens the stage."""
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time
from uuid import uuid4

import uvicorn

from app.booking.routes import Booking
from app.core import Settings
from app.main import create_app
from app.research import store


def exercise(workspace, restart):
    with tempfile.TemporaryDirectory() as folder, socket.socket() as sock:
        store.PRIVATE = Path(folder)
        (store.PRIVATE / "operator").write_text(workspace)
        sock.bind(("127.0.0.1",0))
        settings = Settings(GROWTH_PORT=sock.getsockname()[1])
        app = create_app(settings, booking=Booking(stage=True))
        server = uvicorn.Server(uvicorn.Config(app,access_log=False,log_level="warning",proxy_headers=False))
        thread = threading.Thread(target=server.run,kwargs={"sockets":[sock]},daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            payload = dict(origin=settings.origin, launch=app.state.access.pilot, restart=restart)
            subprocess.run(["node",str(Path(__file__).with_suffix(".cjs"))],check=True,
                           timeout=120,text=True,input=json.dumps(payload))
        finally:
            server.should_exit=True
            thread.join(5)


if __name__=="__main__":
    if len(sys.argv)==2:
        exercise(sys.stdin.read(),sys.argv[1]=="reopen")
    else:
        workspace=str(uuid4())
        for name in ("first","reopen"):
            subprocess.run([sys.executable,"-B","-m","tests.booking_browser",name],
                           text=True,input=workspace,timeout=140,check=True)
