#!/usr/bin/env bash
mkdir -p shots; adb root; sleep 3; adb wait-for-device
adb install apps/android/app/build/outputs/apk/debug/app-debug.apk || exit 1
timeout 600 python3 -u apps/probe.py fixed 2>&1 | tee shots/probe.txt
