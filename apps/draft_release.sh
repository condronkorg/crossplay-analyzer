#!/usr/bin/env bash
# Adds this run's files to its draft GitHub release. Publish the draft by hand to release the apps.
set -uo pipefail
tag="apps-build-$GITHUB_RUN_NUMBER-$GITHUB_JOB"
files=()
for file in "$@"; do [ -f "$file" ] && files+=("$file"); done
[ "${#files[@]}" -gt 0 ] || exit 0
gh release create "$tag" --repo "$GITHUB_REPOSITORY" --draft --prerelease --target "$GITHUB_SHA" \
  --title "Phone apps, build $GITHUB_RUN_NUMBER ($GITHUB_JOB)" --notes "Built from $GITHUB_SHA." "${files[@]}"
