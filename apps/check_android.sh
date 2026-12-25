#!/usr/bin/env bash
mkdir -p shots; adb install apps/android/app/build/outputs/apk/debug/app-debug.apk || exit 1
timeout 400 python3 -u apps/probe.py 2>&1 | tee shots/probe.txt
