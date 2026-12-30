"""Isolated Windows recovery console, loopback only. No live credentials or Ollama."""
import os
import sys
import subprocess
from pathlib import Path
from threading import Timer

PORT=8778


def offline():
    os.environ["BB_RECOVERY_STAGE"]="1"
    for k in ("BB_OPERATOR_URL","BB_DATABASE_URL","TAVILY_API_KEY","BB_STUDIO_STAGE"):
        os.environ.pop(k,None)
    def guard(event,args):
        if event=="socket.connect" and (args[1][0]!="127.0.0.1" or (args[1][1] not in (PORT,54329) and sys._getframe(1).f_code.co_name!="_fallback_socketpair")):
            raise PermissionError("External networking is disabled in this assessment.")
        if event=="socket.getaddrinfo" and args[0] not in ("127.0.0.1","localhost",None):
            raise PermissionError("External DNS is disabled in this assessment.")
    sys.addaudithook(guard)


def main():
    offline()
    os.environ["GROWTH_PORT"]=str(PORT)
    from tools.lead_demo import require_stage
    require_stage()
    if "--worker" in sys.argv:
        from app.research.lead_worker import main as worker
        sys.argv=sys.argv[:1]
        return worker()
    import uvicorn
    from app.main import create_app
    app=create_app()
    config=uvicorn.Config(app,host="127.0.0.1",port=PORT,access_log=False,proxy_headers=False,log_level="warning")
    socket=config.bind_socket()
    server=uvicorn.Server(config)
    launch=Path("private/lead-review.html")
    with launch.open("w",encoding="utf-8") as file:
        file.write(f'<form method="post" action="http://127.0.0.1:{PORT}/session">'
                   f'<input type="hidden" name="launch" value="{app.state.access.pilot}"></form>'
                   '<script>document.forms[0].submit()</script>')
    worker=None if os.environ.get("BB_CONTROLLED_ORDER") or "--review-only" in sys.argv else subprocess.Popen([sys.executable,"-B","-m","tools.lead_console","--worker"],
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    timer=Timer(600,setattr,args=(server,"should_exit",True))
    if "--temporary" in sys.argv:
        timer.start()
    try:
        print("Isolated console ready. Open private/lead-review.html, then Lead Intelligence.",flush=True)
        server.run(sockets=[socket])
    except KeyboardInterrupt:
        pass
    finally:
        timer.cancel()
        if worker:
            worker.terminate()
            worker.wait(timeout=12)
        launch.unlink(missing_ok=True)


if __name__=="__main__":
    main()
