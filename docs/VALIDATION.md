# Verification procedures

Run the host suite and build both variants:

```sh
python3 -m unittest discover -s tests -v
./gradlew :app:assembleDebug :app:assembleRelease :app:lintDebug :app:lintRelease
```

Host checks exercise persistence, feature boundaries, lifecycle ownership, opaque IL2CPP metadata,
managed errors, native lifetime invalidation, ELF scanning, packaging rejection and documentation.
ASan/UBSan checks compile the production native contracts. Synthetic results establish those
contracts; target runtime behavior needs device validation.

Use the device fixtures in [tests/README.md](../tests/README.md) for library loading, observer
readiness, retirement, JNI and embedded UI transitions. Test enabled, disabled, neutral and boundary
values; recreation, rotation, pause/resume and process restart; unsupported runtime contracts and
failed writes. Remove generated packages and trial output afterward.

Check APK signing, embedded bytes, split identities and CRC. Check ZIP entry offsets and ELF
PT_LOAD alignment independently. A 4 KiB device cannot establish 16 KiB runtime compatibility.
ARM32 packaging requires a separate executable ARM32 device test. Native hot reload requires
consumer teardown and remains disabled by default.

Measure startup, foreground CPU, frame pacing, allocations, IPC and disk operations on a
representative host. A useful control keeps the same host, loader and workload and omits the
module. Report the device, ABI, build, workload, sample duration and power conditions.

The template provides no application-specific gameplay or server-attestation implementation.
Missing exports, ambiguous metadata and incompatible layouts require a reviewed adapter.

## Template review on 2026-11-28

The host suite passed 73 checks on both the base template and a freshly renamed project.
Debug and minified release builds passed lint with AGP 9.5.3 and Gradle 9.9.3. The embedded
fixture was built with a disposable signing identity and with the distribution signing profile.

An Android 12 ARM64 run reproduced a release-only menu crash when ART verified an optimized
adapter call for the first visible row. Tracking the bound row's feature index fixed the crash.
The final fixture passed nine UI checks on Android 12 and Android 17 ARM64, including 150%
text scale on Android 17. The checks covered menu recovery, recycled controls, fractional
steps, late registration, saved settings, rotation, recreation and resume.

The native fixtures passed delayed discovery, retirement, two runtime lifetimes and four
cancellations before the first managed invocation on both devices. Android 17 ran with
16 KiB pages. ARM32 was built and packaged in this review. Runtime evidence is limited to ARM64.
