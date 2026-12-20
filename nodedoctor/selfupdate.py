"""Self-update for the container (Pi Desktop / Docker) copy.

A container can't replace its own image, so a newer release of the app code is downloaded
into the data volume and the launcher (nodedoctor.launch, always the image's own copy)
starts the newest valid tree. Only the project's GitHub main branch over HTTPS is used, only
plain files under nodedoctor/ are unpacked, and only a version newer than the running one is
accepted. If a downloaded tree does not start, the launcher falls back to the image.
"""
from __future__ import annotations

import io
import json
import os
import re
import shutil
import tarfile
import time

TARBALL_URL = "https://codeload.github.com/Nexus-PVE/node-doctor/tar.gz/refs/heads/main"
MAX_BYTES = 5_000_000
MAX_FILES = 200
_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-]*$")
_VER = re.compile(r"^\d+\.\d+\.\d+$")


def vt(v: str) -> tuple:
    return tuple(int(x) for x in v.split(".")) if _VER.match(v or "") else ()


def tree_version(root: str) -> str:
    """VERSION = "x.y.z" from a tree's nodedoctor/server.py ('' if unreadable)."""
    try:
        with open(os.path.join(root, "nodedoctor", "server.py"), encoding="utf-8") as f:
            m = re.search(r'^VERSION = "(\d+\.\d+\.\d+)"', f.read(20000), re.M)
        return m.group(1) if m else ""
    except OSError:
        return ""


def app_dir(data_dir: str) -> str:
    return os.path.join(data_dir, "app")


def current(data_dir: str) -> str:
    """Path of the downloaded tree chosen for the next start ('' if none)."""
    try:
        with open(os.path.join(app_dir(data_dir), "current"), encoding="ascii") as f:
            name = f.read(40).strip()
    except OSError:
        return ""
    if not re.match(r"^v\d+\.\d+\.\d+$", name):
        return ""
    p = os.path.join(app_dir(data_dir), name)
    return p if os.path.isdir(os.path.join(p, "nodedoctor")) else ""


def download(timeout: float = 30) -> bytes:
    import urllib.request
    req = urllib.request.Request(TARBALL_URL, headers={"User-Agent": "NodeDoctor-selfupdate"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310 (fixed https URL)
        data = r.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise ValueError("The download is larger than expected.")
    return data


def unpack(blob: bytes, dest: str) -> None:
    """Write only regular files below <top>/nodedoctor/ into dest/nodedoctor/."""
    n = 0
    with tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz") as tf:
        for m in tf:
            parts = m.name.split("/")
            if len(parts) < 3 or parts[1] != "nodedoctor" or not m.isfile():
                continue
            rel = parts[1:]
            if len(rel) > 4 or not all(_NAME.match(p) for p in rel) or m.size > 1_000_000:
                raise ValueError("Unexpected file in the download.")
            n += 1
            if n > MAX_FILES:
                raise ValueError("Too many files in the download.")
            target = os.path.join(dest, *rel)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            src = tf.extractfile(m)
            with open(target, "wb") as out:
                shutil.copyfileobj(src, out)
    if n == 0:
        raise ValueError("The download holds no app files.")


def install(data_dir: str, running: str, fetch=download) -> str:
    """Download and stage a newer release. Returns its version; raises ValueError otherwise."""
    root = app_dir(data_dir)
    os.makedirs(root, exist_ok=True)
    tmp = os.path.join(root, "incoming")
    shutil.rmtree(tmp, ignore_errors=True)
    try:
        unpack(fetch(), tmp)
        new = tree_version(tmp)
        if not vt(new) or vt(new) <= vt(running):
            raise ValueError(f"No newer version to install (published: {new or 'unknown'}).")
        final = os.path.join(root, f"v{new}")
        shutil.rmtree(final, ignore_errors=True)
        os.replace(tmp, final)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    cur = os.path.join(root, "current")
    with open(cur + ".tmp", "w", encoding="ascii") as f:
        f.write(f"v{new}\n")
    os.replace(cur + ".tmp", cur)
    for name in os.listdir(root):                      # keep only the new tree
        if re.match(r"^v\d+\.\d+\.\d+$", name) and name != f"v{new}":
            shutil.rmtree(os.path.join(root, name), ignore_errors=True)
    return new


def note(data_dir: str, state: str, message: str) -> None:
    try:
        os.makedirs(app_dir(data_dir), exist_ok=True)
        p = os.path.join(app_dir(data_dir), "status.json")
        with open(p + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"state": state, "message": message, "at": int(time.time())}, f)
        os.replace(p + ".tmp", p)
    except OSError:
        pass


def status(data_dir: str) -> dict | None:
    try:
        with open(os.path.join(app_dir(data_dir), "status.json"), encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else None
    except (OSError, ValueError):
        return None
