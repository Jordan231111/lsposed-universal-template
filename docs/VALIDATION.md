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

For a Java-only distribution, add `-Ptemplate.javaOnly=true` to the build and run the Java-only
fixture. Inspect both debug and release APKs for the expected ABI set. For a shared settings
file, include two processes that edit different keys and a restart that reads both changes.
