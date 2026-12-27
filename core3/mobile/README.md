# Paiesta Mobile 3.0.0 — Android, iPhone and Mac

The phone is a remote client for the Paiesta 3 collaboration API. React and Capacitor share the interface across Android and iOS; the application bundles its own web UI and uses Capacitor's native HTTP transport to reach the server without cross-origin browser restrictions. All inference, assistant execution, accounts and history live on the server. No model weights or inference engine are installed on the phone.

**Downloads:** [Android APK (debug-signed preview)](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/paiesta-3.0.0-android-debug.apk) · [iPhone/iPad and Mac PWA server update](https://github.com/amosayyebi/paiesta/releases/download/v3.0.0/paiesta-3.0.0-pwa.zip).

The PWA is served at `/mobile/` on the collaboration server, with no Apple membership requirement. See [PWA deployment](../PWA-DEPLOY.md). Install it from Safari on iPhone/iPad using Add to Home Screen, or on supported Mac versions using Add to Dock. Both clients need a reachable HTTPS collaboration server. Native device and hosted service testing remain pending.

## Preview on this computer

From the `mobile` directory with Node.js 22+ installed:

```powershell
npm ci
npm run build
npm run preview
```

Open `http://127.0.0.1:18900`. Leave the server field blank to use the preview proxy. By default it connects to the locally running Paiesta 3 service at `http://127.0.0.1:18893`. To use the isolated QA fixture, first start `python ../qa/qa_browser.py .. mobile-qa-data` in a different terminal, then set `$env:PAIESTA_PREVIEW_API='http://127.0.0.1:18894'` before running preview. Use fixture account `qa-alice` and password `fixture-ui-password-alice` only against that disposable local service. The QA model returns canned responses rather than actual inference.

The native app requires a valid HTTPS server address such as `https://cloud.example.com`. The existing browser web UI is not required on the phone. Only the remembered server address is persisted by this app; credentials, session token, conversation and unsent drafts are not stored by the app across process restarts. Session expiry leads back to sign-in.

## Android

Install Android Studio, JDK 21 and Android SDK Platform 36 with Android SDK Build-Tools through supported official tools. Configure `ANDROID_HOME` and `JAVA_HOME` for CLI builds. Open the already generated `android` project:

```powershell
npm ci
npm run sync
npx cap open android
```

Build the debug APK in Android Studio or run `android\gradlew.bat assembleDebug` from the `android` directory as `.\gradlew.bat assembleDebug`. The output is `android/app/build/outputs/apk/debug/app-debug.apk`. Use a real device or emulator to run the checklist below. For distribution, use a signed release AAB and keep its signing key outside the source tree. The minimum Android version is Android 7 (API 24).

## iPhone

On macOS with a supported Xcode installation:

```sh
npm ci
npm run sync
npx cap open ios
```

The existing Xcode project uses Swift Package Manager. Select a valid development team and a simulator or connected iPhone; build and test. Set the final bundle identifier and signing configuration before archiving. An Apple-signed distribution archive or IPA requires macOS/Xcode and appropriate provisioning. The generated project targets iOS 15 or later.

Both projects use application ID `com.paiesta.mobile`, marketing version `3.0.0` and custom Paiesta app and splash artwork. Confirm ownership/availability of the identifier before publishing. `npm run sync` rebuilds and copies the same client into both projects. To preconfigure your future cloud endpoint, set `VITE_PAIESTA_SERVER=https://your-cloud-domain` at build time; the native user can still enter their own HTTPS server.

## Cloud accounts and future commercial hosting

The account page represents the authenticated server account. Paiesta 3 currently provisions accounts through the operator CLI. Before commercial hosting, build server-side access plans, subscription status, quotas and per-account rate limits; enforce these on the server for every generation. Add a managed onboarding and account recovery flow, operational monitoring, backups and capacity management. Keep the phone app independent of the billing system. Integrate appropriate purchase/account-management flows only once the commercial model and distribution channels are defined. The current app does not collect money or claim that an account is paid. The existing Core licensing policy remains unchanged; the owner should explicitly define the hosted-service and mobile distribution terms before a commercial launch.

For remote access, configure the HTTPS reverse proxy described in `../deploy/README.md`; do not expose the local inference service directly. The current shared model has one generation slot, so the server needs capacity management before offering paid accounts at scale.

## Validation and release checklist

- `npm test`: transport validation, remote TLS address constraints, sending selected model/roles, expired session and connection failure handling.
- `npm run sync`: TypeScript check, web build, Android and iOS asset/plugin synchronization.
- Local browser: sign in, render personal workspace, choose server model and multiple assistants, send prompt, inspect server responses, create and switch spaces, sign out.
- Native device verification still required: install, launch, keyboard and safe areas, Android back navigation, iOS rotation, Wi-Fi/mobile HTTPS, invalid certificate rejection, background/resume during generation, network loss, expired account session, cancel permissions, clipboard, screen readers and account isolation.
- Test against a dedicated staging HTTPS server and signed release builds before production distribution. No real server was provisioned by this client build.
