"""Shows every place that still needs YOUR work, in red:  python my_work.py

Each spot in the code and docs is marked with the red circle emoji and the words YOUR WORK.
"""
import sys
from pathlib import Path

MARK = "🔴"
RED, RESET = "\033[91m", "\033[0m"
SKIP = {".git", "__pycache__", ".pytest_cache", "node_modules"}
SUFFIXES = {".py", ".md", ".json", ".html", ".txt", ".example"}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    count = 0
    for path in sorted(Path(".").rglob("*")):
        if not path.is_file() or SKIP & set(path.parts) or path.name == "my_work.py":
            continue
        if path.suffix not in SUFFIXES:
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if MARK in line:
                count += 1
                print(f"{RED}{path}:{number}  {line.strip()}{RESET}")
    print(f"\n{count} places need your work.")


if __name__ == "__main__":
    main()
