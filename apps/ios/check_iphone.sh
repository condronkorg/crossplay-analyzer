#!/usr/bin/env bash
# Runs the app's check on the oldest and newest iOS that this Mac can simulate, and keeps the output in shots/.
set -uo pipefail
mkdir -p shots
phones=$(xcrun simctl list devices available -j | python3 -c "
import json, re, sys
found = {}
for runtime, devices in json.load(sys.stdin)['devices'].items():
    version = re.search(r'iOS-(\d+)-(\d+)', runtime)
    phone = next((d['udid'] for d in devices if d['name'].startswith('iPhone')), None)
    if version and phone:
        found[tuple(map(int, version.groups()))] = phone
for version in sorted({min(found), max(found)}):
    print('.'.join(map(str, version)), found[version])")
echo "$phones"
xcodebuild build-for-testing -quiet -project Crosscheck.xcodeproj -scheme Crosscheck \
  -destination 'generic/platform=iOS Simulator' -derivedDataPath build/test || exit 1
result=0
while read -r version phone; do
  xcodebuild test-without-building -project Crosscheck.xcodeproj -scheme Crosscheck \
    -destination "id=$phone" -derivedDataPath build/test < /dev/null > "shots/iphone-$version.txt" 2>&1 || result=1
  grep -E 'APP CHECK|APP PAGE|error|Test Case' "shots/iphone-$version.txt" | cut -c1-1500
  xcrun simctl bootstatus "$phone" -b > /dev/null < /dev/null
  xcrun simctl install "$phone" build/test/Build/Products/Debug-iphonesimulator/Crosscheck.app < /dev/null
  xcrun simctl launch "$phone" org.crosscheck.app < /dev/null
  sleep 12
  xcrun simctl io "$phone" screenshot "shots/iphone-$version.png" < /dev/null
done <<< "$phones"
exit "$result"
