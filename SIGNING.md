# Android signing

Use the **`jordan-modules`** signing key for every distributable module built from this template.
The Gradle build, CI signing setup and bundle packager verify the same public certificate pin.
[Distribution certificate](gradle/signing-certificate.sha256)

| Item | Shared release identity |
| --- | --- |
| Default local profile | `~/.android/signing/jordan-modules.json` |
| Keystore | `~/.android/signing/jordan-modules.p12` |
| Key alias | `jordan-modules` |
| Format | PKCS12 |
| Certificate SHA-256 | `5486b776291d98b9bc5a70586b9af89afce8674fd462889238c0ebd99786a1c1` |

On another machine, point `ANDROID_SIGNING_PROFILE` at a profile for the **same key**, or use
the environment variables below. The keystore can live at a different path. Keep the key,
password file and profile outside Git. The password file contains one line and preserves spaces.

An independently maintained fork that intentionally distributes under its own identity sets its
own public fingerprint in `gradle/signing-certificate.sha256` and configures its matching key.

```json
{
  "schema": 1,
  "storeType": "PKCS12",
  "keystore": "/absolute/private/jordan-modules.p12",
  "passwordFile": "/absolute/private/jordan-modules.password",
  "alias": "jordan-modules",
  "certificateSha256": "<SHA-256 from gradle/signing-certificate.sha256>"
}
```

CI stages the same key from the repository secrets `TEMPLATE_KS_BASE64`, `TEMPLATE_KS_PASS`,
`TEMPLATE_KEY_ALIAS` and `TEMPLATE_KEY_PASS`. The public repository variable
`TEMPLATE_CERT_SHA256` contains the SHA-256 digest of the selected certificate. `tools/setup_shared_signing.py` verifies
the staged key and removes it on failure; workflow cleanup removes it after the build.
Pull requests and pushes with all five signing inputs absent run CI with a temporary test key.
A partially configured push fails at the signing step. The distribution packager always requires
a verified explicit identity.

Command-line packaging also accepts the complete `TEMPLATE_KS_PATH`, `TEMPLATE_KS_PASS`,
`TEMPLATE_KEY_ALIAS`, `TEMPLATE_KEY_PASS` and `TEMPLATE_CERT_SHA256` environment. Partial
configuration fails. Passwords pass through environment variables and stay out of process arguments.

Build a distributable APK and compare its SHA-256 certificate digest with the pin above:

```sh
./gradlew :app:assembleRelease
apksigner verify --verbose --print-certs app/build/outputs/apk/release/app-release.apk
```

Every distribution signing build rechecks the live private key, certificate pin and validity, including
builds that reuse Gradle's configuration cache.

## Disposable builds

For local QA use `./gradlew -Ptemplate.localTestSigning=true :app:assembleDebug`. The embedded
test fixture accepts `--test-signing` and sets the disposable certificate only in its generated
project copy. Distribute APKs built with the shared release identity.
