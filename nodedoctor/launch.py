"""Container entry point: start the newest valid copy of the app.

The image's own code is the fallback. A tree downloaded by Settings > Update now (kept in the
data volume) is used only when it is newer than the image and imports cleanly.
"""
from __future__ import annotations

import os
import subprocess
import sys

from . import selfupdate

IMAGE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def choose(data_dir: str, image_root: str = IMAGE_ROOT, check=None) -> str:
    over = selfupdate.current(data_dir)
    if not over:
        return image_root
    if selfupdate.vt(selfupdate.tree_version(over)) <= selfupdate.vt(selfupdate.tree_version(image_root)):
        return image_root                      # a newer image was installed: it wins
    ok = (check or importable)(over)
    if not ok:
        selfupdate.note(data_dir, "failed", "The downloaded update did not start; using the installed version.")
    return over if ok else image_root


def importable(root: str) -> bool:
    try:
        r = subprocess.run([sys.executable, "-c", "import nodedoctor.server"], cwd=root,
                           env={**os.environ, "PYTHONPATH": root}, timeout=30,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return r.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def main() -> None:
    root = choose(os.environ.get("DATA_DIR", "/data"))
    env = {**os.environ, "PYTHONPATH": root, "NODE_DOCTOR_SELF_UPDATE": "1",
           "NODE_DOCTOR_LAUNCHER": IMAGE_ROOT}
    os.chdir(root)
    os.execve(sys.executable, [sys.executable, "-m", "nodedoctor.server"], env)


if __name__ == "__main__":
    main()
