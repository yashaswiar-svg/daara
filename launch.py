"""One-command setup for Windows, macOS and Linux. No global packages are changed."""

import os
import subprocess
import sys
import venv
from pathlib import Path

root = Path(__file__).resolve().parent
os.chdir(root)
cache = root.parent / ".cache"
for key, folder in (("TORCH_HOME", "torch"), ("YOLO_CONFIG_DIR", "ultralytics")):
    path = cache / folder
    path.mkdir(parents=True, exist_ok=True)
    os.environ.setdefault(key, str(path))
env = root / ".venv"
python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def main():
    if sys.version_info[:2] not in {(3, 11), (3, 12), (3, 13)}:
        print("Use 64-bit Python 3.11, 3.12 or 3.13. Python 3.12 is recommended.")
        return 1
    if not python.exists():
        print("Creating a private Python environment in .venv ...", flush=True)
        venv.create(env, with_pip=True)
    req = root / "requirements.txt"
    stamp = env / "dhaaga-installed.txt"
    if (
        not stamp.exists()
        or stamp.read_bytes() != req.read_bytes()
        or "--install" in sys.argv
    ):
        print(
            "Setting up the local analysis tools. The first run needs internet.",
            flush=True,
        )
        subprocess.run(
            [
                str(python),
                "-m",
                "pip",
                "install",
                "--disable-pip-version-check",
                "-r",
                str(req),
            ],
            check=True,
        )
        stamp.write_bytes(req.read_bytes())
    if "--setup-only" in sys.argv:
        return 0
    flags = ["--no-browser"] if "--no-browser" in sys.argv else []
    return subprocess.call([str(python), "start.py", *flags])


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nStudio closed.")
    except (subprocess.CalledProcessError, OSError) as exc:
        print("Could not finish setup:", exc)
        print("See README.md for manual setup.")
        sys.exit(1)
