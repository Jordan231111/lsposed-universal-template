# Regression and device checks

Tests, doubles, QA libraries and captures are outside the Android source sets. Nothing in this
directory is linked into the release module. No real game features are installed by these tests.

## Host contracts

Run `python3 -m unittest discover -s tests -v` from the repository root. Requirements: Python 3.11+,
JDK 21, Node.js and Clang++ with AddressSanitizer/UndefinedBehaviorSanitizer. No emulator or Frida
server is needed. Set `TEMPLATE_TEST_ROOT` to a configured copy to exercise its renamed sources.

The tests compile production Java implementations against small framework doubles and the actual
C++ IL2CPP core against an opaque synthetic runtime. Scanner function bodies are extracted
verbatim for portable sanitizer checks. Other checks exercise public configure/ELF/packaging
commands, Frida agent ownership and current APIs, and compiled documentation examples/local links.
These contracts complement real Android tests; doubles do not establish device compatibility.

Build both native ABIs and run both lint variants:

```sh
./gradlew :app:assembleDebug :app:assembleRelease :app:lintDebug :app:lintRelease
```

Builds use the shared identity in [SIGNING.md](../SIGNING.md).

## Owned native fixtures

With an explicitly selected device and the repository's NDK/ShadowHook dependencies installed:

```sh
python3 tests/device/audit_native.py --device DEVICE_SERIAL --delay 210 \
  --output artifacts/native-delay.json
python3 tests/device/audit_native.py --device DEVICE_SERIAL --il2cpp-observer \
  --output artifacts/observer.json
```

The first executable loads an owned library, resolves exports, performs 100 shared proxy calls,
unhooks and verifies restoration/retirement. The second exports an opaque synthetic IL2CPP API
and tests the production observer's readiness gate and two shutdown/restart lifetimes. Both use
unique device directories and remove them afterward. `--abi armeabi-v7a` requires a device that
can execute 32-bit ARM binaries; an ARM64-only emulator cannot establish that coverage.

## Live IL2CPP compatibility

Start an owned/authorized test application with a matching Frida server, then run:

```sh
python3 tests/device/audit_il2cpp.py --device DEVICE_SERIAL --package com.example.target \
  --bridge /absolute/path/frida-il2cpp-bridge/dist/index.js \
  --output artifacts/il2cpp-runtime.json
```

The external C++ library compiles the production core unchanged. It tests framework-only primitive
and reference invocations, exact Int64 handling, caught managed exceptions, readonly preservation
and delegate-based address calibration. It installs no gameplay hooks and launches/stops no app.
`--bind-only` checks exported API binding. The runner needs root to stage/remove its uniquely named
library in the target's code cache. It unloads the QA library before detaching. Keep the target's
lifetime stable during instrumentation; a debugger is not a crash isolation boundary.

## Embedded APK integration

```sh
python3 tests/device/build_embedded_fixture.py --test-signing --output artifacts/owned-qa
# Install every APK inside artifacts/owned-qa/fixture.apks together with SAI, or extract and use adb install-multiple.
python3 tests/device/check_embedded_fixture.py --device DEVICE_SERIAL \
  --fixture artifacts/owned-qa/fixture.json
```

The builder creates a random package identity, an owned ARM64 native/Java host plus a configuration
split, and an isolated configured module copy. Its native adapter hooks the host's exported test
function through the normal feature runtime. The test-signing option
generates and discards a key for this run. Add `--java-only` to build a Java-only host and module.
Run the same checker on either fixture. Omit `--test-signing` to verify a configured distribution identity.
The fixture uses the delivery packager and checks its final embedded bytes. The UI checker reads
the visible settings after a cold restart using ordinary ADB. It also verifies live native settings,
dependency gating, original-function restoration, exact entry,
late registration, host removal of the bubble, activity recreation, rotation and resume.

The native feature suite covers failed installation/removal, dependency resource retention,
retirement, rapid coalesced updates and graphs spanning several atomic gate words.
The IL2CPP fixture also checks that metadata failure removes the temporary invocation probe
and that readiness/retirement callbacks fire for the expected lifetimes.

To check a long menu, register enough features to fill several screens. Scroll midway down
the list and resize the window until the column count changes. The first visible feature
should stay in the first row. Increase the system text size, then hide and reopen the menu
and check that the same controls and values are visible.

Uninstall the generated host when finished and remove its ignored build directory. Never install
an unconfigured template over an unrelated module that happens to use the same package name.
See [verification procedures](../docs/VALIDATION.md) for coverage and limitations.
