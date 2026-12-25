"""Bootstrap the pinned template tooling. The only inputs here are checkout pins."""
from functools import lru_cache
import hashlib
import json
import os
from pathlib import Path
import runpy
import tempfile
from types import SimpleNamespace
import urllib.request

LOCK = json.loads(Path(__file__).with_name("workshop.lock.json").read_bytes())


def checked_bytes(name):
    expected = LOCK["files"][name]
    revision = LOCK["commit"]
    cache = Path.home() / ".cache/lsposed-workshop" / revision
    cached = cache / name
    if os.environ.get("WORKSHOP_TOOLS_DIR"):
        data = (Path(os.environ["WORKSHOP_TOOLS_DIR"]) / name).read_bytes()
    elif cached.is_file():
        data = cached.read_bytes()
    else:
        url = f"https://raw.githubusercontent.com/Jordan231111/lsposed-universal-template/{revision}/tools/{name}"
        with urllib.request.urlopen(url, timeout=45) as response:
            data = response.read(1024 * 1024)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"Template checksum mismatch for {name}")
    if not cached.exists() and not os.environ.get("WORKSHOP_TOOLS_DIR"):
        cache.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=cache, delete=False) as file:
            file.write(data)
        Path(file.name).replace(cached)
    return data


@lru_cache(maxsize=None)
def load(name):
    if name not in ("module_contract", "prepare_workshop"):
        raise ValueError("Unknown template helper")
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / (name + ".py")
        path.write_bytes(checked_bytes(path.name))
        return SimpleNamespace(**runpy.run_path(str(path)))
