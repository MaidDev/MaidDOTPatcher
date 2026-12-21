#!/usr/bin/env python3
"""MaidDOTPatcher standalone launcher.

Satu exe, dua wajah: jendela native (WebView2 / Edge Chromium) bila runtime-nya
ada, browser bila tidak. Server HTTP tetap milik app.py; yang berbeda hanya
jendelanya. Port dicoba berurutan 47901..47920 supaya dua instance tidak
beradu.
"""
import socket
import sys
import threading
import webbrowser

import app


def free_port():
    for p in range(47901, 47921):
        s = socket.socket()
        try:
            s.bind(("127.0.0.1", p))
            s.close()
            return p
        except OSError:
            continue
    return 47901


def main():
    port = free_port()
    srv = app.ThreadingHTTPServer(("127.0.0.1", port), app.Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}"

    if "--browser" in sys.argv:
        webbrowser.open(url)
        srv.serve_forever()
        return 0

    try:
        import webview
        webview.create_window(
            "MaidDOTPatcher — Astra SOUL injector",
            url,
            width=1180,
            height=840,
            min_size=(760, 560),
            text_select=True,
        )
        webview.start()
    except Exception:
        webbrowser.open(url)
        srv.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
