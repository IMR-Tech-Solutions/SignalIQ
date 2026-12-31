"""Run the production web export on Cloud alongside the Compose data services."""

import os
import subprocess
import sys
from pathlib import Path

import uvicorn


def main():
    config = dict(
        line.split("=", 1)
        for line in Path(".env").read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )
    os.environ.update(
        DATABASE_URL=f"postgresql://signaliq_app:{config['APP_PASSWORD']}@127.0.0.1:15437/signaliq",
        REDIS_URL=f"redis://:{config['REDIS_PASSWORD']}@127.0.0.1:16387/0",
        PROVIDER_ENCRYPTION_KEY=config.get("PROVIDER_ENCRYPTION_KEY", ""),
        STATIC_DIR="web/out",
        SECURE_COOKIE="true",
    )
    if not Path("web/out/index.html").exists():
        raise RuntimeError("Build the web export first.")
    sys.path.insert(0, str(Path("backend").resolve()))
    worker = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "celery",
            "-A",
            "jobs",
            "worker",
            "--beat",
            "--pool=solo",
            "--schedule=/tmp/signaliq-beat",
            "--loglevel=INFO",
        ],
        cwd="backend",
    )
    try:
        uvicorn.run("main:app", host="0.0.0.0", port=3000)
    finally:
        worker.terminate()
        worker.wait(timeout=15)


if __name__ == "__main__":
    main()
