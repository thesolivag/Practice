# SLK Chart Alerts for iPhone Safari

This builds an iOS container app and Safari Web Extension from the existing
SLK extension. The floating panel supports chart-symbol detection, searchable
markets, price alerts and confirmation alerts on the same supported chart sites.
Tap **SLK alerts** on iPhone (hover is not needed). Alerts are evaluated on the
SLK backend's broker feed and delivered to Telegram, even after Safari closes.

## Build status and installation

The **iPhone Safari extension** GitHub Actions workflow generates an Xcode project
using Apple's official converter, compiles the simulator app, and compiles an
unsigned device archive. Download its `SLK-Safari-Xcode-project` artifact on a Mac.
These artifacts are development outputs, NOT an installable iPhone ZIP or IPA.
They do not publish to TestFlight or the App Store.

To build locally on macOS with Xcode and iOS SDK installed:

```sh
bash ios/safari/build.sh
```

Open the generated `.xcodeproj` inside `build/safari/project`. Select your Apple
team for **both** the app and extension targets under Signing & Capabilities.
Change the `com.solivag.slkalerts` identifier and its extension identifier if your
team needs different unique IDs. Connect your iPhone, select it as the destination,
and Run from Xcode. A free Personal Team can have provisioning limitations and
short-lived installations; use a paid Apple Developer Program team for TestFlight
or App Store distribution. Xcode may request Developer Mode on the phone.

For TestFlight, archive with your distribution signing settings in Xcode, then
use Organizer → Distribute App → App Store Connect. Set up the app record and
complete Apple's metadata/privacy requirements. External testers may require
Apple's beta review. Never upload signing keys, certificates or account passwords
to the repository. CI intentionally contains no signing credentials.

## On the iPhone, after installing the signed app

1. Open Settings → Apps → Safari → Extensions (older iOS: Settings → Safari →
   Extensions). Enable SLK Chart Alerts.
2. In Safari, open https://www.slkradar.com/charts. Open the page menu → Manage
   Extensions and allow SLK on this site. Also allow its SLK backend domain if
   Safari requests permission. This does not work in iPhone Chrome or Telegram's
   embedded browser.
3. In the Telegram Mini App → Browsers, generate a **Chrome extension** code.
   This existing code type pairs either browser extension; do not use a normal
   Browser login code.
4. Return to Safari's page menu → Extensions → SLK Chart Alerts, paste the code
   and connect. Return to the chart and tap the floating **SLK alerts** button.
5. Confirm the market, search if necessary, choose Price or Confirmation and save.
   Manage/revoke the session in the Mini App's Browsers section.

If the panel is missing, confirm site permission and reload the Safari page.
The chart's cursor price is not imported. Enter your level or use the broker quote.

## Security and validation

Safari uses a nonpersistent background script, not Chrome's service worker.
Tokens live in extension-origin IndexedDB because Safari does not provide
Chrome's `storage.local.setAccessLevel` isolation API. Content scripts receive
only allowed API results, never session tokens. No native messaging is needed.
The API origin and operation allowlist remain those of the shared extension.

The packaging script fails if shared credential initialization changes, so a
future security change cannot silently drop the Safari storage adaptation.
Compilation is not a physical-device test: before distributing, verify enabling
site permissions, pairing, market changes, price/confirmation creation, expiry,
revocation, touch dragging and background resume on a real iPhone. Use test alerts
for that check; the automated tests do not send real Telegram messages.
