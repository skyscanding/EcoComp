"""
eco_toolbox v2 — Desktop Application Shell
============================================
Native desktop window (no browser needed) using system WebView.
Provides a QGIS-like native window experience.

Tech: pywebview (Edge WebView2 on Windows, WebKit on macOS/Linux)
"""
from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import webview


def start_server(port: int = 8765):
    """Start FastAPI backend in a background thread."""
    if getattr(sys, 'frozen', False):
        ROOT = Path(sys._MEIPASS)
    else:
        ROOT = Path(__file__).resolve().parent
    sys.path.insert(0, str(ROOT))
    sys.path.insert(0, str(ROOT / "analysis_lib"))
    sys.path.insert(0, str(ROOT / "backend"))

    import uvicorn
    from backend.main import app
    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


def run_desktop(port: int = 8765, title: str = "eco_toolbox v2"):
    """Launch the native desktop application window."""
    # Start backend in background thread
    server_thread = threading.Thread(target=start_server, args=(port,), daemon=True)
    server_thread.start()

    # Wait for server to be ready
    url = f"http://127.0.0.1:{port}"
    print(f"Starting desktop application...")
    print(f"  Backend: {url}")
    print(f"  Window: {title}")

    for _ in range(30):
        try:
            import urllib.request
            urllib.request.urlopen(url, timeout=1)
            break
        except Exception:
            time.sleep(0.5)

    # Create native desktop window
    window = webview.create_window(
        title=title,
        url=url,
        width=1400,
        height=900,
        min_size=(1024, 680),
        resizable=True,
        fullscreen=False,
        easy_drag=False,
        text_select=True,
    )

    webview.start(gui=None, debug=False)  # gui=None = auto-detect system WebView


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(description="eco_toolbox v2 Desktop")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--title", type=str, default="eco_toolbox v2 — 生态空间计算工具箱")
    args = ap.parse_args()
    run_desktop(args.port, args.title)
