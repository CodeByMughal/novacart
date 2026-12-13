"""Run Phase 1 from PowerShell with python local.py. No cloud credentials needed."""
import argparse
import ast
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
REPORTS = ROOT / "reports"
SERVICES = ("catalog-service", "order-service", "frontend")


def run(*args, cwd=ROOT, env=None):
    print(">", *args, flush=True)
    subprocess.run(args, cwd=cwd, check=True, env=env)


def prepare(name, folder):
    venv = ROOT / ".venv" / name
    python = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.exists():
        run(sys.executable, "-m", "venv", venv)
    run(python, "-m", "pip", "install", "-r", folder / "requirements.txt")
    return python


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", nargs="?", default="all",
                        choices=["check", "unit", "start", "selenium", "stop", "all"])
    phase = parser.parse_args().phase
    if phase == "stop":
        run("docker", "compose", "down")
        return
    if phase in ("check", "all"):
        for folder in ("services", "tests", "load"):
            for path in (ROOT / folder).rglob("*.py"):
                if ".venv" not in path.parts:
                    ast.parse(path.read_bytes(), filename=str(path))
        print("Python syntax OK")
        run("docker", "compose", "config", "--quiet")
        run("docker", "compose", "-f", "docker-compose.test.yml", "config", "--quiet",
            env=dict(os.environ, DOCKERHUB_USER="example", IMAGE_TAG="validation"))
        print("Both Compose configurations passed separately.")
        if phase == "check":
            return
    REPORTS.mkdir(exist_ok=True)
    if phase in ("unit", "all"):
        for name in SERVICES:
            folder = ROOT / "services" / name
            python = prepare(name, folder)
            run(python, "-m", "pytest", "tests", "-v",
                f"--junitxml={REPORTS / (name + '.xml')}", cwd=folder)
        print("All service suites passed. Capture 01-local-unit-tests.png")
    if phase in ("start", "all"):
        run("docker", "version")
        run("docker", "compose", "up", "--build", "-d", "--wait", "--wait-timeout", "180")
        run("docker", "compose", "ps")
        print("Check http://localhost:5000 and http://localhost:5000/status")
        print("Capture 02-local-app-shop.png and 03-local-status-page.png")
    if phase in ("selenium", "all"):
        python = prepare("browser", ROOT / "tests" / "functional")
        env = dict(os.environ, BASE_URL="http://localhost:5000",
                   SCREENSHOT_DIR=str(REPORTS / "screenshots"))
        env.pop("SELENIUM_URL", None)
        run(python, "-m", "pytest", "tests/functional", "-v",
            "--html=reports/functional.html", "--self-contained-html", env=env)
        print("Capture 04-local-selenium-pass.png. See reports/functional.html")
    if phase in ("start", "all", "selenium"):
        print("Stop after review with python local.py stop (keeps database volume).")


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as error:
        sys.exit(error.returncode)
    except OSError as error:
        sys.exit(str(error))
