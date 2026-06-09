"""
eco_toolbox v2 -- Build & Package Script
========================================
One-command build to produce dist/eco_toolbox.exe

Usage:
    python build_exe.py              # Full build (install deps + PyInstaller)
    python build_exe.py --quick      # Skip dependency install
    python build_exe.py --clean      # Clean build artifacts first
"""
import os
import subprocess
import sys
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent

# Force UTF-8 on Windows
os.environ.setdefault("PYTHONIOENCODING", "utf-8")
os.environ.setdefault("PYTHONUTF8", "1")
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def run(cmd_args, desc=""):
    print(f"\n{'='*60}")
    print(f"  {desc or ' '.join(cmd_args)}")
    print(f"{'='*60}")
    # Use list-based args to avoid shell encoding issues on Windows
    if isinstance(cmd_args, str):
        subprocess.check_call(cmd_args, shell=True, cwd=str(ROOT))
    else:
        subprocess.check_call(cmd_args, cwd=str(ROOT))


def main():
    import argparse
    ap = argparse.ArgumentParser(description="Build eco_toolbox.exe")
    ap.add_argument("--quick", action="store_true", help="Skip dependency install")
    ap.add_argument("--clean", action="store_true", help="Remove build/ and dist/ first")
    args = ap.parse_args()

    if args.clean:
        for d in ["build", "dist", "__pycache__"]:
            p = ROOT / d
            if p.exists():
                print(f"  Cleaning {p}...")
                shutil.rmtree(p, ignore_errors=True)
        for pyc in ROOT.rglob("*.pyc"):
            pyc.unlink(missing_ok=True)

    if not args.quick:
        run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
            "Installing dependencies...")

    # Verify key dependencies
    print("\n  Verifying dependencies...")
    for mod in ["geopandas", "rasterio", "mgwr", "networkx", "fastapi", "uvicorn"]:
        try:
            __import__(mod)
            print(f"    [OK] {mod}")
        except ImportError:
            print(f"    [MISSING] {mod} -- will be optional at runtime")

    run([sys.executable, "-m", "PyInstaller", "eco_toolbox.spec", "--noconfirm"],
        "Building eco_toolbox.exe with PyInstaller...")

    exe = ROOT / "dist" / "eco_toolbox.exe"
    if exe.exists():
        size_mb = exe.stat().st_size / 1024 / 1024
        print(f"\n{'='*60}")
        print(f"  Build successful!")
        print(f"  Output: {exe} ({size_mb:.1f} MB)")
        print(f"  Run: {exe}")
        print(f"{'='*60}")
    else:
        print("\n  Build failed -- eco_toolbox.exe not found in dist/")
        sys.exit(1)


if __name__ == "__main__":
    main()
