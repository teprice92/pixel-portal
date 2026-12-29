# Pixel Portal for Android

A small app around Pixel Portal's own page: it finds the Pi on the home Wi-Fi (also after its address changes), shows the
page full screen, and handles the back button, picking logos and saving backups. Almost everything you see comes from the Pi, so
updating the Pi updates the app too; a new APK is only needed when something in this folder changes.

The Pi hands out the built app itself: `web/app/pixel-portal.apk`, offered by the **Get the app** button.

## Build
Needs a JDK (17+), Gradle 8.13+ and the Android SDK (`ANDROID_HOME`).
```
cd android
export PIXELPORTAL_KEYSTORE=/path/to/pixel-portal.keystore PIXELPORTAL_KEY_PASSWORD=...
gradle test lintRelease assembleRelease
cp app/build/outputs/apk/release/app-release.apk ../web/app/pixel-portal.apk
```
For a new version, raise `versionCode` and `versionName` in `app/build.gradle` and `web/app/version.json`: phones with an older
app then see a button to update in Settings → System.

**The key:** Android only installs an update over the old app if both were signed with the same key. This repository is public, so
the key isn't in it; its owner has the file. With a new key it still works, but uninstall the old app first. Nothing is lost:
all settings are on the Pi.
