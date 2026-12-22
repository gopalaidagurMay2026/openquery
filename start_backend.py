#!/usr/bin/env python3
import subprocess, time, sys, signal, os

os.chdir("./backend")

signal.signal(signal.SIGHUP, signal.SIG_IGN)

proc = subprocess.Popen(
    [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"],
    stdout=open("/tmp/backend.log", "w"),
    stderr=subprocess.STDOUT,
    start_new_session=True
)

print(f"Backend started with PID {proc.pid}")
print("Log: /tmp/backend.log")
