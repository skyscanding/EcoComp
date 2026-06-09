"""
eco_toolbox v2 -- One-click launcher
=====================================
Launches the web server. Three modes:
  - Default: start server, open browser
  - --desktop: native desktop window (pywebview, no browser needed)
  - --no-browser: server only (headless)

Usage:
    python run.py                     # Server + browser
    python run.py --desktop           # Native window (QGIS-like)
    python run.py --no-browser        # Server only
    python run.py --port 8765         # Custom port
    python run.py --install           # Install dependencies first
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import webbrowser
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--desktop", action="store_true",
                        help="Launch native desktop window (no browser)")
    parser.add_argument("--native", action="store_true",
                        help="Launch pure native Qt UI (PySide6, zero browser/webview)")
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parent

    if args.install:
        print("Installing dependencies from requirements.txt ...")
        subprocess.check_call([sys.executable, "-m", "pip", "install", "-r",
                               str(root / "requirements.txt")])

    # Setup paths
    sys.path.insert(0, str(root))
    sys.path.insert(0, str(root / "analysis_lib"))
    sys.path.insert(0, str(root / "backend"))

    print("=" * 60)
    print("  eco_toolbox v2 -- Ecological Spatial Computing Toolbox")
    print("=" * 60)
    print(f"  Working dir:  {root}")
    print(f"  Port:         {args.port}")
    mode = "Desktop (native window)" if args.desktop else ("Headless" if args.no_browser else "Browser")
    print(f"  Mode:         {mode}")
    print("-" * 60)

    # Auto-detect: if running as PyInstaller .exe, default to desktop webview mode
    if getattr(sys, 'frozen', False) and not args.no_browser:
        args.desktop = True

    if args.native:
        try:
            from native_ui import run_native
            run_native(args.port)
            return
        except ImportError as e:
            print(f"  WARNING: PySide6 not available ({e})")
            print("  Install with: pip install PySide6")

    if args.desktop:
        try:
            from desktop_app import run_desktop
            run_desktop(args.port)
            return
        except ImportError as e:
            print(f"  WARNING: pywebview not available ({e})")
            print("  Falling back to browser mode. Install with: pip install pywebview")

    import uvicorn
    from backend.main import app

    if not args.no_browser:
        url = f"http://127.0.0.1:{args.port}"
        print(f"\n  Opening browser at {url} ...")
        webbrowser.open(url)

    print(f"\n  Server: http://0.0.0.0:{args.port}")
    print(f"  Press Ctrl+C to stop.\n")
    uvicorn.run(app, host="0.0.0.0", port=args.port, log_level="info")


if __name__ == "__main__":
    main()
