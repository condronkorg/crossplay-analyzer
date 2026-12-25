#!/usr/bin/env bash
mkdir -p shots; adb install apps/android/app/build/outputs/apk/debug/app-debug.apk || exit 1
timeout 540 python3 -u apps/probe.py build12 2>&1 | tee shots/probe12.txt
