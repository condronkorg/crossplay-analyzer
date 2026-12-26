#!/usr/bin/env bash
# Installs the debug app on the connected Android device, checks it, and keeps the output in shots/.
set -uo pipefail
mkdir -p shots
adb install apps/android/app/build/outputs/apk/debug/app-debug.apk 2>&1 | tee shots/android-install.txt; [ "${PIPESTATUS[0]}" = 0 ] || exit 1
python3 apps/check_android.py shots 2>&1 | tee shots/android-check.txt
result=$?
if [ "$result" = 0 ]; then
  python3 apps/check_background.py shots 2>&1 | tee shots/android-background.txt
  result=${PIPESTATUS[0]}
fi
[ "$result" = 0 ] || adb logcat -d > shots/android-log.txt
exit "$result"
