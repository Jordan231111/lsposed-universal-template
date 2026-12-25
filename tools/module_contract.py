"""Schema 1 is data. No commands, URLs, paths or trust anchors come from the APK."""
import hashlib
import json
import re
import zipfile

PROFILES = ("microg-sign-in-v1", "microg-legacy-v1", "microg-credentials-v1", "microg-play-games-v1")
RUNTIME = {"type": "lspatch", "mode": "embedded", "api": 102}
ENTRY = "assets/packaging.json"
LIBRARY = re.compile(r"lib[A-Za-z0-9_+.-]{1,120}\.so")
PACKAGE = re.compile(r"[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)+")


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate packaging field")
    return obj


def parse(raw):
    if not 0 < len(raw) <= 16384:
        raise ValueError("Expected 1 to 16384 bytes of packaging metadata")
    doc = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if not isinstance(doc, dict) or set(doc) != {
            "schema", "target", "module", "architecture", "runtime", "native", "requires"}:
        raise ValueError("Unsupported packaging fields")
    if type(doc["schema"]) is not int or doc["schema"] != 1 or doc["architecture"] != "arm64-v8a":
        raise ValueError("Unsupported packaging schema or ABI")
    targets = [doc["target"]] if isinstance(doc["target"], str) else doc["target"]
    if (not isinstance(targets, list) or not targets
            or not all(isinstance(p, str) and PACKAGE.fullmatch(p) for p in [*targets, doc["module"]])
            or len(set(targets)) != len(targets) or doc["module"] in targets):
        raise ValueError("Invalid module or target package")
    if doc["runtime"] != RUNTIME or type(doc["runtime"]["api"]) is not int:
        raise ValueError("Unsupported embedded runtime")
    required = doc["requires"]
    if required != [] and (not isinstance(required, list) or len(required) != 1 or required[0] not in PROFILES):
        raise ValueError("Unsupported host integration")
    native = doc["native"]
    if (not isinstance(native, dict) or set(native) != {"host", "module"}
            or any(name is not None and (not isinstance(name, str) or not LIBRARY.fullmatch(name))
                   for name in native.values())):
        raise ValueError("Invalid native library requirement")
    return doc


def read_module(apk, package, target=None):
    with zipfile.ZipFile(apk) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or ENTRY not in names or z.getinfo(ENTRY).file_size > 16384:
            raise ValueError("Expected one bounded packaging descriptor and unique entries")
        raw = z.read(ENTRY)
        doc = parse(raw)
        scope = z.read("META-INF/xposed/scope.list").decode().splitlines()
        targets = [doc["target"]] if isinstance(doc["target"], str) else doc["target"]
        if package != doc["module"] or scope != targets or (target and target not in targets):
            raise ValueError("Module identity or target differs from the packaging descriptor")
        prop = z.read("META-INF/xposed/module.prop").decode().splitlines()
        for key, expected in (("id", package), ("minApiVersion", "102"), ("targetApiVersion", "102")):
            if [s.partition("=")[2].strip() for s in prop if s.partition("=")[0].strip() == key] != [expected]:
                raise ValueError("Invalid module property " + key)
        entry = z.read("META-INF/xposed/java_init.list").decode().strip().splitlines()
        if "assets/xposed_init" in names or len(entry) != 1 or not entry[0].startswith(package + "."):
            raise ValueError("Expected one modern module entry point")
        library = doc["native"]["module"]
        if library is None:
            if any(n.startswith("lib/") and n.endswith(".so") for n in names):
                raise ValueError("Java-only descriptor on a native module")
        elif "lib/arm64-v8a/" + library not in names:
            raise ValueError("Required ARM64 module library is missing")
    return doc, hashlib.sha256(raw).hexdigest()
