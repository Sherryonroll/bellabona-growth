"""Isolated test console. No replacement of the user's normal private launcher."""
import os
import sys
from threading import Timer
from pathlib import Path

import uvicorn

stage="--pilot" not in sys.argv
os.environ.pop("BB_OPERATOR_URL",None)
if stage:
    os.environ["BB_RESEARCH_STAGE"]="1"
port=8766 if stage else 8767
os.environ["GROWTH_PORT"]=str(port)
from app.main import create_app

app=create_app()
server=uvicorn.Config(app,host="127.0.0.1",port=port,access_log=False,proxy_headers=False,log_level="warning")
socket=server.bind_socket()
folder=Path("private/research")
folder.mkdir(exist_ok=True)
path=folder/f"launch-{port}.html"
path.write_text(f'<form method="post" action="http://127.0.0.1:{port}/session">'
                f'<input type="hidden" name="launch" value="{app.state.access.pilot}"></form>'
                '<script>document.forms[0].submit()</script>',encoding="utf-8")
instance=uvicorn.Server(server)
timer=Timer(90,setattr,args=(instance,"should_exit",True))
if "--temporary" in sys.argv:
    timer.start()
try:
    instance.run(sockets=[socket])
finally:
    timer.cancel()
    socket.close()
    path.unlink(missing_ok=True)
