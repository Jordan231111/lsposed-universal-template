# Android signing

The maintainer uses the following profile for release modules and their packaged hosts.
Downstream projects can select their own signing identity.

| Setting | Value |
| --- | --- |
| Keystore | `~/.android/signing/jordan-modules.p12` |
| Local build profile | `~/.android/signing/jordan-modules.json` |
| Alias | `jordan-modules` |
| Format / key | PKCS12 / RSA 4096 |
| Certificate signature | SHA256withRSA |
| Valid until | 2036-11-25 17:56:13 UTC |
| Certificate SHA-256 | `5486b776291d98b9bc5a70586b9af89afce8674fd462889238c0ebd99786a1c1` |

Gradle and the packaging tools read the local profile automatically. It points to an owner-only
password file in the same directory. Keep all three files outside Git. Select another profile
location with `ANDROID_SIGNING_PROFILE` when building on a different machine.

For a first build on another machine, run `./gradlew -Ptemplate.localTestSigning=true :app:assembleDebug`.
For distribution, set up your own PKCS12 identity and use absolute paths in the profile.

```json
{
  "schema": 1,
  "storeType": "PKCS12",
  "keystore": "/absolute/private/module.p12",
  "passwordFile": "/absolute/private/module.password",
  "alias": "module",
  "certificateSha256": "<64 hex digits of your signing certificate>"
}
```

CI stages the same key from the repository secrets `TEMPLATE_KS_BASE64`, `TEMPLATE_KS_PASS`,
`TEMPLATE_KEY_ALIAS` and `TEMPLATE_KEY_PASS`. The public repository variable
`TEMPLATE_CERT_SHA256` contains the certificate above. `tools/setup_shared_signing.py` verifies
the staged key and removes it on failure; workflow cleanup removes it after the build.
Pull requests and pushes with all five signing inputs absent run CI with a temporary test key.
A partially configured push fails at the signing step. The distribution packager always requires
a verified explicit identity.

Command-line packaging also accepts the complete `TEMPLATE_KS_PATH`, `TEMPLATE_KS_PASS`,
`TEMPLATE_KEY_ALIAS`, `TEMPLATE_KEY_PASS` and `TEMPLATE_CERT_SHA256` environment. Partial
configuration fails. Passwords pass through environment variables and stay out of process arguments.

Use the module's documented Gradle task for the release APK. Original publisher certificates are
derived or verified separately when preparing game hosts. Install every patched split together.
APK ZIP alignment and native ELF segment alignment require independent verification.

Every APK signing build rechecks the live private key, certificate pin and validity, including
builds that reuse Gradle's configuration cache.
