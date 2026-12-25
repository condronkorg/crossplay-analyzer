#!/usr/bin/env bash
mkdir -p shots; set -x
adb root; sleep 3; adb wait-for-device
adb remount -R 2>&1 | tail -3; sleep 15; adb wait-for-device; timeout 200 adb shell 'while [ "$(getprop sys.boot_completed)" != 1 ]; do sleep 1; done'
adb root; sleep 3; adb wait-for-device; adb remount 2>&1 | tail -2
adb shell pm path com.android.webview; D=$(adb shell pm path com.android.webview | sed 's/package://;s#/[^/]*$##' | tr -d '\r')
adb shell rm -rf "$D"; adb shell stop; adb shell start; sleep 25; timeout 200 adb shell 'while ! pm path android >/dev/null 2>&1; do sleep 1; done'; sleep 15
adb uninstall com.android.webview; timeout 200 adb install -r -d /tmp/wv/chrome-android-desktop/apks/SystemWebView.apk
adb shell cmd webviewupdate set-webview-implementation com.android.webview; adb shell dumpsys webviewupdate | head -12
adb install apps/android/app/build/outputs/apk/debug/app-debug.apk || exit 1
set +x; timeout 540 python3 -u apps/probe.py newest 2>&1 | tee shots/probe12.txt
adb logcat -d | grep -iE "chromium|webview|crosscheck" | tail -40
