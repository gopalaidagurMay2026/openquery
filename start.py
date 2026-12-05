import os
import platform
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
VENV_DIR = ROOT / ".venv"
IS_WIN = platform.system() == "Windows"


def venv_python() -> str:
    return str(VENV_DIR / ("Scripts/python.exe" if IS_WIN else "bin/python"))


def ensure_venv() -> None:
    if not VENV_DIR.exists():
        print("Creating virtual environment (.venv)...")
        subprocess.run([sys.executable, "-m", "venv", str(VENV_DIR)], check=True)
    py = venv_python()
    print("Installing/verifying Python dependencies...")
    subprocess.run([py, "-m", "pip", "install", "-q", "-e", "."], cwd=ROOT, check=True)
    req_file = ROOT / "backend" / "requirements.txt"
    if req_file.exists():
        subprocess.run([py, "-m", "pip", "install", "-q", "-r", str(req_file)], check=True)


def check_ollama() -> None:
    try:
        with urllib.request.urlopen("http://localhost:11434", timeout=1.0):
            print("[OK] Local Ollama detected on :11434")
    except Exception:
        print("[INFO] Local Ollama not detected — running in Free Cloud API mode.")


def main() -> None:
    ensure_venv()
    check_ollama()

    env_file = ROOT / "backend" / ".env"
    env_example = ROOT / ".env.example"
    if not env_file.exists() and env_example.exists():
        shutil.copy(env_example, env_file)
        print("[INFO] Created backend/.env from .env.example")

    py = venv_python()
    procs = []

    print("Starting FastAPI backend on http://localhost:8000 ...")
    procs.append(
        subprocess.Popen(
            [py, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"],
            cwd=ROOT / "backend",
        )
    )

    npm_cmd = shutil.which("npm")
    frontend_dir = ROOT / "frontend"
    if npm_cmd and frontend_dir.exists():
        if not (frontend_dir / "node_modules").exists():
            print("Installing frontend npm packages (first run only)...")
            subprocess.run([npm_cmd, "install"], cwd=frontend_dir, shell=IS_WIN, check=True)
        print("Starting Next.js Web Studio on http://localhost:3000 ...")
        procs.append(subprocess.Popen([npm_cmd, "run", "dev"], cwd=frontend_dir, shell=IS_WIN))
        time.sleep(3)
        webbrowser.open("http://localhost:3000/dashboard")
    else:
        print("[WARN] Node/npm not found. Backend API is running at http://localhost:8000/docs")

    try:
        for p in procs:
            p.wait()
    except KeyboardInterrupt:
        print("\nShutting down OpenQuery...")
        for p in procs:
            p.terminate()


if __name__ == "__main__":
    main()
