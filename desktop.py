"""Entrada de la app de escritorio: servidor local en un hilo + ventana nativa (pywebview)."""
import atexit
import socket
import subprocess
import sys
import threading
import time

import uvicorn
import webview

from app import slskd_manager, updater
from app.main import app


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started and thread.is_alive():
        time.sleep(0.1)
    if not server.started:
        subprocess.run(["osascript", "-e",
            'display alert "musicHunter no pudo arrancar" message '
            '"Detalles en ~/Library/Application Support/musicHunter/musicHunter.log"'])
        sys.exit(1)

    window = webview.create_window(
        "musicHunter", f"http://127.0.0.1:{port}",
        width=1400, height=900, min_size=(1000, 700),
    )
    # Cmd+Q termina el proceso sin volver de webview.start(): apagar slskd aquí también
    window.events.closed += slskd_manager.kill_now
    atexit.register(slskd_manager.kill_now)
    updater.quit_app = window.destroy
    webview.start()

    # Ventana cerrada: parar uvicorn (el lifespan detiene slskd)
    server.should_exit = True
    thread.join(timeout=10)


if __name__ == "__main__":
    main()
