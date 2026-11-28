#!/usr/bin/env python3
"""Verify a modern module and produce a signed, aligned SAI split bundle atomically."""
import argparse
import sys
import hashlib
import json
import os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from shared_signing import signing_environment
import re
import shutil
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def run(*arguments, env=None):
    result = subprocess.run([str(arg) for arg in arguments], env=env, capture_output=True, text=True)
    if result.returncode:
        message = (result.stderr or result.stdout)[-2000:]
        for key in ("TEMPLATE_KS_PASS", "TEMPLATE_KEY_PASS"):
            secret = (env or os.environ).get(key)
            if secret:
                message = message.replace(secret, "<redacted>")
        raise RuntimeError(f"{Path(arguments[0]).name} failed ({result.returncode}): {message}")
    return result.stdout


def signer(path):
    output = run("apksigner", "verify", "--min-sdk-version", "28", "--verbose", "--print-certs", path)
    certificates = set(re.findall(
        r"^(?:Signer #\d+|V\d+(?:\.\d+)* Signer):? certificate SHA-256 digest: ([0-9a-f]{64})\s*$",
        output, re.M))
    if re.findall(r"^Number of signers: (\d+)\s*$", output, re.M) != ["1"] or len(certificates) != 1:
        raise ValueError(f"Expected one signing certificate: {Path(path).name}")
    return certificates.pop()


def apk_identity(path):
    output = run("aapt2", "dump", "badging", path)
    package = next(line for line in output.splitlines() if line.startswith("package:"))
    fields = dict(re.findall(r"([A-Za-z]+)='([^']*)'", package))
    return fields["name"], fields["versionCode"], fields.get("split", "")


def validate_identities(identities):
    if not identities or len({(name, version) for name, version, _ in identities}) != 1:
        raise ValueError("Every original APK must have the same package and versionCode")
    splits = [split for _, _, split in identities]
    if splits.count("") != 1 or len(set(splits)) != len(splits):
        raise ValueError("Require exactly one base and unique split IDs")
    if any(split and not re.fullmatch(r"[A-Za-z0-9_.-]+", split) for split in splits):
        raise ValueError("Invalid split identity")


def check_destination(path, protected):
    if path.is_dir():
        raise ValueError(f"Expected an output file: {path}")
    for source in protected:
        if (path == source or path in source.parents or source in path.parents
                or (path.exists() and source.exists() and path.samefile(source))):
            raise ValueError(f"Output path conflicts with an input or another output: {path}")


def publish_bundle(bundle, output, receipt_path, receipt):
    if receipt_path is None:
        bundle.replace(output)
        return
    receipt_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".receipt-", dir=receipt_path.parent) as folder:
        staged = Path(folder) / "receipt.json"
        staged.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
        bundle.replace(output)
        staged.replace(receipt_path)


def verify_embedded(base, module_hash, original_hash):
    with zipfile.ZipFile(base) as archive:
        names = archive.namelist()
        config_name = "assets/lspatch/config.json"
        original = "assets/lspatch/origin.apk"
        modules = [n for n in names if re.fullmatch(r"assets/lspatch/modules/[^/]+\.apk", n)]
        if names.count(config_name) != 1 or names.count(original) != 1 or len(modules) != 1:
            raise ValueError("Require exactly one loader configuration, original APK and embedded module")
        config = json.loads(archive.read(config_name))
        loader = config.get("lspConfig") if isinstance(config, dict) else None
        if (not isinstance(loader, dict) or loader.get("VERSION_CODE") != 487 or loader.get("API_CODE") != 102
                or config.get("useManager") is not False or config.get("sigBypassLevel") != 2
                or config.get("debuggable") is not False):
            raise ValueError("Unexpected LSPatch build or embedded configuration")
        for name, expected in ((original, original_hash), (modules[0], module_hash)):
            with archive.open(name) as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                    raise ValueError(f"Embedded payload differs from its input: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--module", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--receipt", type=Path)
    parser.add_argument("apks", nargs="+", type=Path, help="Original unpatched base and every required split")
    args = parser.parse_args()
    module, output = args.module.resolve(), args.output.resolve()
    receipt_path = args.receipt.resolve() if args.receipt else None
    inputs = [path.resolve() for path in args.apks]
    env = signing_environment()
    key = Path(env["TEMPLATE_KS_PATH"])
    if not key.is_absolute():
        raise ValueError("TEMPLATE_KS_PATH must be absolute")
    for path in (module, key, *inputs):
        if not path.is_file():
            raise ValueError(f"Required input missing: {path}")
    check_destination(output, (module, key, *inputs))
    if receipt_path:
        check_destination(receipt_path, (module, key, output, *inputs))
    cert = subprocess.run(["keytool", "-exportcert", "-keystore", str(key), "-storepass:env",
                           "TEMPLATE_KS_PASS", "-alias", env["TEMPLATE_KEY_ALIAS"]],
                          env=env, capture_output=True)
    if cert.returncode:
        raise ValueError("Could not read the configured signing certificate")
    certificate = hashlib.sha256(cert.stdout).hexdigest()
    expected = env.get("TEMPLATE_CERT_SHA256", certificate).strip().replace(":", "").lower()
    if not re.fullmatch(r"[0-9a-f]{64}", expected) or certificate != expected:
        raise ValueError("Signing key does not match TEMPLATE_CERT_SHA256")
    if signer(module) != expected:
        raise ValueError("Module does not use the configured signing identity")
    run("zipalign", "-c", "-P", "16", "4", module)
    identities = [apk_identity(path) for path in inputs]
    validate_identities(identities)
    if len({signer(path) for path in inputs}) != 1:
        raise ValueError("Original base and splits must share one verified signing identity")
    target_package = identities[0][0]
    if apk_identity(module)[0] == target_package:
        raise ValueError("Module and target must be different packages")
    with zipfile.ZipFile(module) as archive:
        entry = archive.read("META-INF/xposed/java_init.list").decode().strip()
        properties = archive.read("META-INF/xposed/module.prop").decode()
        scope = archive.read("META-INF/xposed/scope.list").decode().splitlines()
        if not entry or not re.search(r"^minApiVersion\s*=\s*102\s*$", properties, re.M) or target_package not in map(str.strip, scope):
            raise ValueError("Module must declare API 102, a modern entry point and this target's scope")
    for path in inputs:
        with zipfile.ZipFile(path) as archive:
            if "assets/lspatch/config.json" in archive.namelist():
                raise ValueError("Use original APKs, not a previously patched target")
    module_hash = digest(module)
    original_hash = digest(next(path for path, (_, _, split) in zip(inputs, identities) if not split))
    jar = Path(run(ROOT / "tools/download-lspatch.sh").strip())
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="lspatch-", dir=output.parent) as folder:
        stage = Path(folder)
        prepared = stage / "inputs"
        prepared.mkdir()
        originals = {}
        for path, (_, _, split) in zip(inputs, identities):
            destination = prepared / ("split_" + split + ".apk" if split else "base.apk")
            shutil.copyfile(path, destination)
            originals[split] = destination
        ordered = [originals[""]] + [originals[split] for split in sorted(originals) if split]
        run("java", "-cp", jar, ROOT / "tools/RunLspatch.java", jar, key, "-m", module, "-o", stage, "-l", "2", *ordered, env=env)
        patched = sorted(stage.glob("*.apk"))
        if len(patched) != len(identities):
            raise ValueError("Patching changed the APK count")
        final_apks = {}
        for path in patched:
            aligned = subprocess.run(["zipalign", "-c", "-P", "16", "4", str(path)], capture_output=True)
            if aligned.returncode:
                replacement = path.with_suffix(".aligned.apk")
                run("zipalign", "-P", "16", "-f", "4", path, replacement)
                run("apksigner", "sign", "--ks", key, "--ks-pass", "env:TEMPLATE_KS_PASS", "--ks-key-alias",
                    env["TEMPLATE_KEY_ALIAS"], "--key-pass", "env:TEMPLATE_KEY_PASS", "--min-sdk-version", "28",
                    "--alignment-preserved", "true", "--v4-signing-enabled", "false", replacement, env=env)
                replacement.replace(path)
            run("zipalign", "-c", "-P", "16", "4", path)
            if signer(path) != expected:
                raise ValueError("Patched APK signing identity mismatch")
            final_apks[apk_identity(path)] = path
        if set(final_apks) != set(identities):
            raise ValueError("Patching changed the package/version/split composition")
        base = next(path for (_, _, split), path in final_apks.items() if not split)
        verify_embedded(base, module_hash, original_hash)
        bundle = stage / "candidate.apks"
        with zipfile.ZipFile(bundle, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as archive:
            for path in patched:
                archive.write(path, path.name)
        with zipfile.ZipFile(bundle) as archive:
            if archive.testzip():
                raise ValueError("Bundle CRC validation failed")
        receipt = {"module_sha256": module_hash, "original_base_sha256": original_hash, "bundle_sha256": digest(bundle),
                   "certificate_sha256": expected,
                   "identities": identities, "patcher": "LSPatch 1.2 build 487", "signature_level": 2,
                   "zip_alignment": 16384}
        publish_bundle(bundle, output, receipt_path, receipt)
    print(json.dumps({"bundle": str(output), **receipt}, indent=2))


if __name__ == "__main__":
    main()
