"""Start all three services with one command:  python run_all.py

Task 1 -> http://localhost:8001   (Knowledge Brain)
Task 2 -> http://localhost:8002   (Inbox Agent)
Task 3 -> http://localhost:8003   (Meeting to Scope)
"""
import subprocess
import sys

SERVICES = [
    ("task1-knowledge-brain", "app.main:app", 8001),
    ("task2-inbox-agent", "src.main:app", 8002),
    ("task3-meeting-to-scope", "app.main:app", 8003),
]


def main() -> None:
    processes = []
    for folder, app, port in SERVICES:
        command = [sys.executable, "-m", "uvicorn", app, "--port", str(port)]
        processes.append(subprocess.Popen(command, cwd=folder))
    try:
        for process in processes:
            process.wait()
    except KeyboardInterrupt:
        for process in processes:
            process.terminate()


if __name__ == "__main__":
    main()
