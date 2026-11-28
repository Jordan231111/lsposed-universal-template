#!/usr/bin/env python3
"""Build an owned two-APK host and a uniquely configured module; package without touching apps."""
import argparse
import hashlib
import json
import os
import platform
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import uuid
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from shared_signing import NAMES, signing_environment


def fixture_signing(directory):
    if any(os.environ.get(name) for name in NAMES):
        raise ValueError("Clear shared signing variables before selecting a disposable fixture key")
    key = directory / "fixture.p12"
    password = secrets.token_urlsafe(24)
    env = {**os.environ, "TEMPLATE_KS_PATH": str(key), "TEMPLATE_KS_PASS": password,
           "TEMPLATE_KEY_PASS": password, "TEMPLATE_KEY_ALIAS": "fixture"}
    options = ["-keystore", str(key), "-storetype", "PKCS12", "-storepass:env", "TEMPLATE_KS_PASS",
               "-alias", "fixture"]
    subprocess.run(["keytool", "-genkeypair", "-noprompt", *options, "-keyalg", "RSA", "-keysize", "2048",
                    "-validity", "1", "-dname", "CN=Disposable Device Fixture"], env=env, check=True, capture_output=True)
    cert = subprocess.check_output(["keytool", "-exportcert", *options], env=env)
    env["TEMPLATE_CERT_SHA256"] = hashlib.sha256(cert).hexdigest()
    return env


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path, help="New directory for this isolated QA build")
    parser.add_argument("--test-signing", action="store_true", help="Use a disposable key for this fixture build")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="template-fixture-key-") as directory:
        signing = fixture_signing(Path(directory)) if args.test_signing else signing_environment()
        build(args.output.resolve(), signing)


def build(work, signing):
    work.mkdir(parents=True, exist_ok=False)
    run_id = uuid.uuid4().hex[:12]
    package = "org.template.audit.run" + run_id
    host, module = package + ".host", package + ".module"
    sdk = Path(os.environ.get("ANDROID_HOME", Path.home() / "Library/Android/sdk"))
    android_jar = sdk / "platforms/android-37.0/android.jar"
    tools = sdk / "build-tools/37.0.0"
    log = work / "build.log"

    def run(*parts, cwd=None):
        with log.open("a") as stream:
            subprocess.run(list(map(str, parts)), cwd=cwd, stdout=stream, stderr=subprocess.STDOUT, check=True, env=signing)

    fixture = work / "host"
    fixture.mkdir()
    source = fixture / "MainActivity.java"
    source.write_text('''package org.template.audit.host;
import android.app.Activity;
import android.os.Bundle;
import android.widget.*;
import android.content.pm.ActivityInfo;
public final class MainActivity extends Activity {
  static { System.loadLibrary("fixture_host"); }
  private static native int computeValue(int input);
  @Override public void onCreate(Bundle state) {
    super.onCreate(state);
    if (getActionBar() != null) getActionBar().hide();
    LinearLayout layout = new LinearLayout(this); layout.setOrientation(1);
    layout.setOnApplyWindowInsetsListener((view, insets) -> {
      view.setPadding(24 + insets.getSystemWindowInsetLeft(), 24 + insets.getSystemWindowInsetTop(),
          24 + insets.getSystemWindowInsetRight(), 24 + insets.getSystemWindowInsetBottom());
      return insets;
    });
    TextView title = new TextView(this); title.setText("Owned template QA host"); layout.addView(title);
    Button nativeCheck = new Button(this); nativeCheck.setText("Check native feature");
    nativeCheck.setOnClickListener(v -> title.setText("Native fixture value " + computeValue(10)));
    layout.addView(nativeCheck);
    Button recreate = new Button(this); recreate.setText("Recreate Activity");
    recreate.setOnClickListener(v -> recreate()); layout.addView(recreate);
    Button landscape = new Button(this); landscape.setText("Landscape");
    landscape.setOnClickListener(v -> setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_LANDSCAPE)); layout.addView(landscape);
    Button portrait = new Button(this); portrait.setText("Portrait");
    portrait.setOnClickListener(v -> setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_PORTRAIT)); layout.addView(portrait);
    Button replace = new Button(this); replace.setText("Remove fixture bubble");
    replace.setOnClickListener(v -> {
      java.util.ArrayList<android.view.View> bubbles = new java.util.ArrayList<>();
      getWindow().getDecorView().findViewsWithText(bubbles, "Toggle feature menu",
          android.view.View.FIND_VIEWS_WITH_CONTENT_DESCRIPTION);
      if (bubbles.size() == 1 && bubbles.get(0).getParent() instanceof android.view.ViewGroup parent) {
        parent.removeView(bubbles.get(0));
        title.setText("Fixture removed the bubble");
      }
    });
    layout.addView(replace);
    setContentView(layout);
    layout.requestApplyInsets();
  }
}
''')
    classes, dex = fixture / "classes", fixture / "dex"
    classes.mkdir(); dex.mkdir()
    run("javac", "-source", "17", "-target", "17", "-classpath", android_jar, "-d", classes, source)
    run(tools / "d8", "--min-api", "28", "--lib", android_jar, "--output", dex, *classes.rglob("*.class"))
    ndk = re.search(r'ndkVersion\s*=\s*"([^"]+)"', (ROOT / "app/build.gradle.kts").read_text())[1]
    host_tools = "darwin-x86_64" if platform.system() == "Darwin" else "linux-x86_64"
    compiler = sdk / "ndk" / ndk / "toolchains/llvm/prebuilt" / host_tools / "bin/aarch64-linux-android28-clang++"
    native_host = fixture / "libfixture_host.so"
    run(compiler, "-shared", "-fPIC", "-static-libstdc++", "-O0", "-Wl,-z,max-page-size=16384",
        ROOT / "tests/device/feature_host.cpp", "-o", native_host)
    apks = []
    for split in ("", "config.qa"):
        name = "split_config.qa" if split else "base"
        manifest = fixture / (name + ".xml")
        manifest.write_text(f'''<manifest xmlns:android="http://schemas.android.com/apk/res/android"
 package="{host}" android:versionCode="1" android:versionName="1.0" {('split="' + split + '"') if split else ''}>
 <uses-sdk android:minSdkVersion="28" android:targetSdkVersion="37"/>
 <application android:label="Template QA Host" android:debuggable="true" android:hasCode="{'false' if split else 'true'}">
 {'' if split else '<activity android:name="org.template.audit.host.MainActivity" android:exported="true"><intent-filter><action android:name="android.intent.action.MAIN"/><category android:name="android.intent.category.LAUNCHER"/></intent-filter></activity>'}
 </application></manifest>''')
        unsigned, aligned, signed = [fixture / (name + suffix) for suffix in (".unsigned.apk", ".aligned.apk", ".apk")]
        run(tools / "aapt2", "link", "--manifest", manifest, "-I", android_jar, "-o", unsigned)
        if not split:
            with zipfile.ZipFile(unsigned, "a") as archive:
                archive.write(dex / "classes.dex", "classes.dex")
                archive.write(native_host, "lib/arm64-v8a/libfixture_host.so")
        run(tools / "zipalign", "-P", "16", "4", unsigned, aligned)
        run(tools / "apksigner", "sign", "--ks", signing["TEMPLATE_KS_PATH"], "--ks-pass", "env:TEMPLATE_KS_PASS",
            "--ks-key-alias", signing["TEMPLATE_KEY_ALIAS"], "--key-pass", "env:TEMPLATE_KEY_PASS", "--out", signed, aligned)
        apks.append(signed)
    copy = work / "module"
    ignore_generated = shutil.ignore_patterns(".git", ".gradle", "build", ".cxx", "artifacts", "__pycache__")
    def ignore(directory, names):
        skipped = ignore_generated(directory, names)
        if Path(directory).resolve() == work.parent:
            skipped.add(work.name)
        return skipped
    shutil.copytree(ROOT, copy, ignore=ignore)
    run(sys.executable, copy / "tools/configure-template.py", "--package", module, "--name", "Template QA",
        "--target", host, "--author", "Fixture", "--native-lib", "qa_runtime")
    extension = copy / "app/src/main/java" / module.replace(".", "/") / "ModuleFeatures.java"
    extension.write_text(extension.read_text().replace("public static void register() {", '''public static void register() {
        FeatureRegistry.register(FeatureRegistry.Feature.integer("qa_integer", "QA integer", 3, 1, 100));
        FeatureRegistry.register(FeatureRegistry.Feature.number("qa_fraction", "QA fraction", 1.125f, 0f, 1.125f, 0.5f));
        FeatureRegistry.register(FeatureRegistry.Feature.bool("qa_prerequisite", "QA prerequisite", true));
        FeatureRegistry.addListener(key -> {
            if (FeatureRegistry.KEY_ENABLED.equals(key) && !FeatureRegistry.getBool(key))
                FeatureRegistry.register(FeatureRegistry.Feature.bool("qa_late", "Late QA toggle", true));
        });'''))
    shutil.copyfile(ROOT / "tests/device/feature_adapter.cpp", copy / "app/src/main/cpp/module_features.cpp")
    run(copy / "gradlew", ":app:assembleRelease", cwd=copy)
    release = copy / "app/build/outputs/apk/release/app-release.apk"
    run(sys.executable, ROOT / "tools/package-lspatch.py", "--module", release,
        "--output", work / "fixture.apks", "--receipt", work / "bundle.json", *apks)
    receipt = {"host_package": host, "module_package": module, "activity": "org.template.audit.host.MainActivity",
               "bundle": str(work / "fixture.apks"), "module": str(release), "originals": list(map(str, apks))}
    (work / "fixture.json").write_text(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt, indent=2))


if __name__ == "__main__":
    main()
