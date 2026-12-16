#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/../.."
output="${1:-build/safari}"
mkdir -p "$output"
output="$(cd "$output" && pwd)"
python3 ios/safari/prepare.py "$output/resources"
xcrun safari-web-extension-converter "$output/resources" \
  --project-location "$output/project" --app-name "SLK Chart Alerts" \
  --bundle-identifier com.solivag.slkalerts --ios-only --swift --copy-resources --no-open --no-prompt
project="$(find "$output/project" -name '*.xcodeproj' -maxdepth 3 -print -quit)"
test -n "$project"
xcodebuild -list -json -project "$project" > "$output/schemes.json"
scheme="$(python3 - "$output/schemes.json" <<'PY'
import json,sys
schemes=json.load(open(sys.argv[1]))['project']['schemes']
apps=[s for s in schemes if 'Extension' not in s]
if len(apps)!=1: raise SystemExit(f'Expected one app scheme, found {apps}')
print(apps[0])
PY
)"
xcodebuild -project "$project" -scheme "$scheme" -configuration Debug \
  -sdk iphonesimulator -destination 'generic/platform=iOS Simulator' \
  -derivedDataPath "$output/DerivedData" CODE_SIGNING_ALLOWED=NO build
# This validates device compilation too. It is NOT an installable signed IPA.
xcodebuild -project "$project" -scheme "$scheme" -configuration Release \
  -destination 'generic/platform=iOS' -archivePath "$output/SLK-unsigned.xcarchive" \
  CODE_SIGNING_ALLOWED=NO archive
