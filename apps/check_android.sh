#!/usr/bin/env bash
mkdir -p shots; adb install /tmp/b9.apk || exit 1
timeout 300 python3 -u apps/probe.py build9 2>&1 | tee shots/probe9.txt
adb shell am force-stop org.crosscheck.app.debug
adb install -r apps/android/app/build/outputs/apk/debug/app-debug.apk || exit 1
timeout 300 python3 -u apps/probe.py build12 2>&1 | tee shots/probe12.txt
