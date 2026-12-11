# XYPopup V1.3 cloud build

This isolated branch contains the Theos tweak source and GitHub Actions workflow.

## Injection scope
The MobileSubstrate filter targets `com.apple.UIKit`, so the tweak can load in UIKit-based iOS app processes rather than one hard-coded app bundle. The runtime explicitly skips bundle identifiers beginning with `com.apple.` to avoid showing announcements inside Apple system apps. Apps that do not use UIKit or are not compatible with MobileSubstrate are not covered.

## Popup behavior
- Reads the remote configuration from `https://xiaoyun1995314.github.io/my-source/popup.json`.
- The popup is presented as a bottom-anchored sheet and respects the app safe-area bottom inset.
- The header labels are configurable through `brandTitle` and `brandSubtitle`.
- `displayMode: "once"` shows once per app installation; `displayMode: "interval"` uses `intervalDays` (minimum 1) per app.
- A display is recorded only after the user closes the popup or taps the primary action. Each app has its own standard user defaults storage.

## Build
GitHub Actions workflow: `.github/workflows/xy-popup-build.yml`.
The workflow restores the bundled logo from `logo.jpg.b64`, builds the Theos package, and uploads the .deb and dylib artifacts.
