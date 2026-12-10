# XYPopup V1.3 cloud build

This isolated branch contains the tweak source used by the macOS GitHub Actions build.
The workflow builds a Theos package and publishes the generated artifacts for download.
The bundle filter currently contains the placeholder com.example.targetapp; replace it with the real target app bundle identifier before injecting into an IPA.
The logo asset from the local V1.3 archive has not yet been uploaded to this branch, so the compiled tweak can be built but the packaged runtime logo resource still needs to be added before testing the complete branded popup.
