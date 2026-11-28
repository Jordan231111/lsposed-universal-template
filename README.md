# LSPosed Universal Template

Add a floating debug menu to an Android 9+ app or game you’re authorized to test. The
template remembers your switches and sliders. Your Java or C++ code decides what they do.

[Try the demo](#try-the-demo) · [Build for your app](#build-for-your-app) · [Add a control](#add-a-control) · [Explore capabilities](#capabilities-and-entry-points)

## Try the demo

Use **Python 3.11+** and **JDK 21**. In Android Studio’s SDK Manager, install **Android SDK
Platform 37** and **Build Tools 37.0.0**. [SDK setup](https://developer.android.com/tools/sdkmanager)

Clone this repository. From the folder containing `gradlew`, build a non-root demo app
with a disposable test key.

```sh
python3 tests/device/build_embedded_fixture.py --java-only --test-signing \
  --output artifacts/demo
```

Copy `artifacts/demo/fixture.apks` to your phone and install it with Split APKs Installer
(SAI). [Get SAI](https://github.com/Aefyr/SAI)

Open **Template QA Host**, tap the **Nyx** bubble and change **Example multiplier**.
Force-stop and reopen the app to see your saved value.

## Build for your app

1. **Choose the app.** Give `--package` a unique ID for your module. Set `--target` to the
   application ID of the app that should show the menu. Repeat `--target` for more apps.

   ```sh
   python3 tools/configure-template.py \
     --package com.example.readertools --name "Reader Tools" \
     --target com.example.reader --author "Your Name"
   ```

2. **Build a test APK.** Use the Java-only build for the menu and Java callbacks.

   ```sh
   ./gradlew -Ptemplate.javaOnly=true -Ptemplate.localTestSigning=true \
     :app:assembleDebug
   ```

   For **native C++**, install NDK `30.0.16248370` and CMake `4.1.2` through SDK Manager.
   Omit `-Ptemplate.javaOnly=true` to build for ARM32 and ARM64.

3. **Load the module.** Both options use modern libxposed API 102.

   - **Rooted · Vector 2.2** — Install `app/build/outputs/apk/debug/app-debug.apk`, enable
     **Reader Tools** for your target in Vector, then force-stop and reopen the target. [Vector](https://github.com/JingMatrix/Vector)
   - **Non-rooted · LSPatch 1.2** — Package a release-signed module with the target’s
     original APKs and install the resulting `.apks` with SAI. [Non-root bundle guide](docs/LSPATCH_NONROOT.md)

**For distribution**, sign every module with **`jordan-modules`**. Run
`./gradlew :app:assembleRelease` with the shared profile at
`~/.android/signing/jordan-modules.json`. Add `-Ptemplate.javaOnly=true` for a Java-only
release. [Signing setup and fingerprint](SIGNING.md) · [License](LICENSE)

## Add a control

To log app launches when a switch is on, replace these two methods in [ModuleFeatures.java](app/src/main/java/com/template/lsposed/ModuleFeatures.java).

```java
public static void register() {
    FeatureRegistry.register(
            FeatureRegistry.Feature.bool("log_start", "Log app starts", false));
}

public static void onApplicationReady(Context app) {
    if (FeatureState.isEnabled() && FeatureRegistry.getBool("log_start")) {
        android.util.Log.i("ReaderTools", "Started " + app.getPackageName());
    }
}
```

Update the installed module (Vector) or rebuild and reinstall the bundle (LSPatch).
Turn on **Log app starts** and restart the target. For the example app, Logcat will show
`ReaderTools: Started com.example.reader`.

## Capabilities and entry points

| I want to… | Start here |
| --- | --- |
| Select target packages and processes | [Template settings](app/src/main/java/com/template/lsposed/TemplateConfig.java) |
| Add switches, integer controls or stepped sliders | [Feature registry](app/src/main/java/com/template/lsposed/FeatureRegistry.java) · [Menu controls](docs/MOD_MENU_STYLE.md) |
| Run Java code at package load or after settings load | [Lifecycle callbacks](docs/FEATURE_ADAPTERS.md#integration-points) |
| Group native features by dependency or wait for a library | [C++ entry point](app/src/main/cpp/module_features.cpp) · [Feature groups](docs/FEATURE_ADAPTERS.md) · [ShadowHook](docs/SHADOWHOOK_NOTES.md) |
| Read Unity metadata or integrate another engine | [IL2CPP helpers](docs/ENGINE_IL2CPP.md) · [Engine guides](docs/ENGINE_NATIVE_WORKFLOWS.md) |
| Inspect ELF files, loaded classes or libraries | [Host tools](tools/README.md) · [Frida agent](docs/FRIDA_EMULATOR_QUICKSTART.md) |
| Test a change on a computer or device | [Test commands and fixtures](tests/README.md) |
