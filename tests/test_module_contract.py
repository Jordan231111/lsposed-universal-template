"""The descriptor and linked ZIP layout have independent failure modes."""
import hashlib
import io
import json
from pathlib import Path
import runpy
import struct
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import module_contract as contract

packager = runpy.run_path(str(ROOT / "tools/package-lspatch.py"))


class ContractTests(unittest.TestCase):
    def test_reject_untrusted_instructions_and_ambiguous_values(self):
        raw = (ROOT / "app/src/native/assets/packaging.json").read_bytes()
        doc = contract.parse(raw)
        for changes in ({"schema": True}, {"requires": ["unknown"]}, {"requires": list(contract.PROFILES)},
                        {"script": "build.sh"}, {"native": {"module": "../module.so", "host": None}},
                        {"target": ["com.example.one"] * 2}, {"architecture": "x86"}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                contract.parse(json.dumps({**doc, **changes}).encode())
        for bad in (b'{"schema":1,' + raw[1:], raw + b" " * 16384):
            with self.assertRaises(ValueError):
                contract.parse(bad)

    def test_nested_link_does_not_disable_validation(self):
        # Model the same local header referenced by the inner and outer directories.
        memory = io.BytesIO()
        with zipfile.ZipFile(memory, "w") as nested:
            nested.writestr("shared", b"file")
        original = memory.getvalue()
        name = "assets/lspatch/origin.apk"
        config = {"useManager": False, "debuggable": False, "sigBypassLevel": 2,
                  "lspConfig": {"VERSION_CODE": 487, "API_CODE": 102}}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "base.apk"
            with zipfile.ZipFile(path, "w") as outer:
                outer.writestr(name, original)
                outer.writestr("shared", b"file")
                outer.writestr("assets/lspatch/config.json", json.dumps(config))
                outer.writestr("assets/lspatch/modules/com.test.apk", b"module")
            data = bytearray(path.read_bytes())
            link = data.rindex(b"shared") - 46
            self.assertEqual(data[link:link+4], b"PK\x01\x02")
            struct.pack_into("<I", data, link + 42, 30 + len(name))
            path.write_bytes(data)
            with zipfile.ZipFile(path) as z:
                self.assertEqual(z.read("shared"), b"file")
                with self.assertRaises(zipfile.BadZipFile):
                    z.read(name)
            check = packager["verify_embedded"]
            module = hashlib.sha256(b"module").hexdigest()
            expected = hashlib.sha256(original).hexdigest()
            check(path, module, expected)
            with self.assertRaises(ValueError):
                check(path, module, "0" * 64)
            for position in (0, 14, 30, data.index(b"file")):
                damaged = data.copy()
                damaged[position] ^= 1
                path.write_bytes(damaged)
                with self.assertRaises(ValueError):
                    check(path, module, expected)
