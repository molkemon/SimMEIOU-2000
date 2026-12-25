"""The server process of the launcher: simlab.serve, ended cleanly when the launcher closes our standard input or disappears.
(A program without a console cannot send Ctrl+C on Windows, and this way no server is left behind when the launcher crashes.)"""
import os, signal, sys, threading, time
from pathlib import Path


def watch():
    while True:
        try:
            if not os.read(0, 1024):
                break
        except OSError:
            break
    signal.raise_signal(signal.SIGINT)          # the server stops its simulations and saves their place in the queue
    time.sleep(20)
    os._exit(1)


def main():
    server = str(Path(__file__).resolve().parents[1] / 'server')
    sys.path.insert(0, server)
    os.chdir(server)
    from simlab import serve
    threading.Thread(target=watch, daemon=True).start()
    return serve.main()


if __name__ == '__main__':
    sys.exit(main())
