"""Run one private operator process with python -m app."""
import os

import uvicorn

from .core import ROOT, Settings
from .main import create_app


def main(*, voice=None, booking=None) -> None:
    config = Settings()
    app = create_app(config, voice=voice, booking=booking)
    directory = ROOT.parent / "private"
    directory.mkdir(exist_ok=True)
    suffix = "" if config.port == 8765 else f"-{config.port}"
    file = directory / f"open{suffix}.html"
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
    from .research.store import PRIVATE
    pilot = directory / f"open-research{suffix}.html"
    if (PRIVATE / "operator").exists():
        pilot.write_text(file.read_text(encoding="utf-8").replace(
            app.state.access.launch, app.state.access.pilot), encoding="utf-8")
    if app.state.booking:
        if pilot.exists():
            print(f"Open private/{pilot.name} then Voice Studio. Test calendar only.", flush=True)
        else:
            print("Private operator identity unavailable. Booking is locked.", flush=True)
    else:
        if pilot.exists():
            print(f"Saved research workspace - open private/{pilot.name} then Lead Intelligence.", flush=True)
        print(f"Growth OS on {config.origin} - open private/{file.name} to sign in.", flush=True)
    try:
        uvicorn.Server(server).run(sockets=[socket])
    except KeyboardInterrupt:
        pass
    finally:
        socket.close()
        file.unlink(missing_ok=True)
        pilot.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
