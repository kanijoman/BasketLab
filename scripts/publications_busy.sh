#!/usr/bin/env bash
# How many of the publications that write to the store of images (web-data, web-data-ext, talent-data) are running or queued (#1275). Prints the number; it never fails because of it.
# Used by web-media-gc.yml twice: to wait for the publications to finish and, in the step of the push, seconds before it.
set -u
busy=0
for workflow in web-data.yml web-data-ext.yml talent-data.yml; do
  for status in in_progress queued; do
    n=$(gh run list --workflow "$workflow" --status "$status" --json databaseId --jq length 2>/dev/null || echo 0)
    busy=$((busy + ${n:-0}))
  done
done
echo "$busy"
