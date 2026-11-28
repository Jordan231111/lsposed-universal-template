# LSPosed Universal Template

An Android 9+ module foundation for authorized Java/Kotlin and ARM/ARM64 native instrumentation.
The modern libxposed API-102 module runs under Vector or inside an LSPatch target. The default
build includes Java controls and ARM native helpers. A Java-only build provides the same Java
entry points, settings and menu for hosts using other ABIs. The example controls are ready to
connect to host-specific features.

## Supported foundation

- Application/context bootstrap, exact package/process scope, and a lifecycle-bound [responsive feature menu](docs/MOD_MENU_STYLE.md).
- Persistent bool and numeric controls, explicit numeric steps, direct input, and live updates.
- ShadowHook shared-mode infrastructure and event-driven native-library discovery.
- Optional compiled IL2CPP helpers: opaque metadata, full method signatures, typed field APIs,
  owned thread attachments, GC roots, managed exception results, and calibrated native addresses.
- A single read-only Frida reconnaissance agent; optional loader observation is explicit.
- Verified release signing and an atomic, validated LSPatch/SAI bundle command.

**Compatibility is evidence-based.** Engine detection is diagnostic, not permission to call an
engine API. A protected runtime with replaced exports, a changed native ABI, or a stripped member
can require an explicit adapter. No template can infer every application's semantics.
See [IL2CPP contracts](docs/ENGINE_IL2CPP.md), [other engines](docs/ENGINE_NATIVE_WORKFLOWS.md),
and [validation](docs/VALIDATION.md) for the supported contracts and verification procedure.

## Toolchain

| Component | Pin |
| --- | --- |
| Android Gradle Plugin | 9.5.3 |
| Gradle | 9.9.3, distribution SHA-256 verified |
| JDK | 21 for builds and LSPatch; Java sources target 17 |
| compile/target SDK | 37; device minimum 28 |
| NDK | 30.0.16248370 (r30 LTS) |
| Android SDK CMake | 4.1.2 |
| AndroidX Annotation | 1.11.0, compileOnly |
| libxposed API | 102.0.0, compileOnly |
| ShadowHook | 2.0.1, Maven Prefab |
| Frameworks | Vector 2.2; LSPatch 1.2 build 487 |

Framework versions remain independent from the module's native dependency. Host Frida, server,
and bridges must be a tested matching set; see [the Frida workflow](docs/FRIDA_EMULATOR_QUICKSTART.md).
SDK CMake is intentionally pinned separately from a desktop CMake installation.

## Configure and build

```sh
python3 tools/configure-template.py \
  --package com.yourname.yourmodule --name "Your Module" \
  --target com.example.target --author "YourName" --native-lib module_runtime
./gradlew -Ptemplate.localTestSigning=true :app:assembleDebug
```

Edit `TemplateConfig.java` for target processes and optional IL2CPP initialization. The configure
command keeps Java packages, JNI registration, module metadata and native library names aligned.
Use `-Ptemplate.javaOnly=true` for a module without packaged native libraries. The flag can
also be set in `gradle.properties` as `template.javaOnly=true`.

The first build generates a local test key. **Sign every distributable module with the shared
`jordan-modules` key.** The default profile is `~/.android/signing/jordan-modules.json`.
The build and packager verify the repository's pinned release certificate.
[Signing instructions and fingerprint](SIGNING.md)

Engine detection runs on a bounded background worker. It reads the base and split archives
once per installed path, retries unavailable archives, and checks for libraries loaded since the
previous sample. The first activity can resume while diagnostics are running.

```sh
./gradlew :app:assembleRelease
```

For rootless delivery, use the [bundle workflow](docs/LSPATCH_NONROOT.md).

## Adding a feature

Register application-specific controls in `ModuleFeatures.register()`. Existing registration
callers and late registration remain supported, including values already loaded from disk.

```java
FeatureRegistry.register(FeatureRegistry.Feature.bool("feature", "Feature", false));
FeatureRegistry.register(FeatureRegistry.Feature.integer("amount", "Amount", 1, 1, 100));
FeatureRegistry.register(FeatureRegistry.Feature.number("ratio", "Ratio", 1f, 0f, 2f, 0.05f));
```

The open menu picks up new and redefined controls. Replacing a numeric definition normalizes
the live setting to its new bounds and step. Integer controls are limited to
the exact float integer range (±16,777,216). Numeric input is finite, bounded,
and normalized to its declared step. Five-argument `number` preserves continuous float values.
Settings use `.<module applicationId>.settings.json` inside the target's files directory, avoiding
collisions between modules. Set `FEATURE_STATE_FILE_NAME` to use an application-specific existing
settings file.

Slider previews update live. Completing a drag or closing the panel commits pending changes.
Each process keeps its live values and listeners locally. Writers serialize commits to the
shared file and merge changed keys, including values registered after startup. Independent
edits survive a restart. For the same key the last committed change wins. A failed write
leaves the previous complete file available and can be retried.

Native settings reach `module_features.cpp` through a coherent JNI snapshot. Define feature
groups with explicit dependencies and apply/remove callbacks, then check the group's gate from
its proxy. The worker coalesces updates, handles partial installation cleanup and prevents stale
settings from being republished. It starts only when adapters are configured. Java adapters also
have package-load and application-context integration points.

The native startup control governs initial loading. The master switch governs groups that
follow it. Independent groups can have their own toggles.
The [adapter guide and executable fixture](docs/FEATURE_ADAPTERS.md) cover integration,
thread ownership, direct instruction edits, hot-update interpreters and commands.

## Checks

```sh
python3 -m unittest discover -s tests -v
./gradlew :app:assembleDebug :app:assembleRelease :app:lintDebug :app:lintRelease
```

[Tests](tests/README.md) compile production implementations and exercise negative contracts.
Tests, device fixtures, captures and instrumentation do not enter the module source sets.
Runtime compatibility still needs representative target/ABI tests. `autoHotReload=false` is
intentional: a consuming module must implement teardown before supporting code reload.

The default APK packages ARM32 and ARM64. A Java-only APK contains no native libraries and
has no module ABI filter. Host, loader and framework support determine which processes can run it.
