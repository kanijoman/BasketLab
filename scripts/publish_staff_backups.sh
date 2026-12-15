#!/bin/bash
# Publish the cold backups of the staff database (#1367) as the ONE commit of a branch of basketlab-archive-ext, overwriting what was there: usage `publish_staff_backups.sh <folder> <remote> <branch>`.
# <folder>/backups holds the copies that are kept. The history is thrown away on purpose: a copy the retention removed must not stay reachable in an old commit (the RGPD promise of 12 months at
# most). The branch is its own: `main`, where the other jobs write their folders, is never touched.
set -euo pipefail
folder=$1 remote=$2 branch=$3
cd "$folder"
if [ -z "$(ls -A backups 2>/dev/null)" ]; then echo "::error::there are no copies in $folder/backups: nothing is published" >&2; exit 1; fi
rm -rf .git
git init -q -b "$branch"
git add -A backups
git -c user.name="github-actions[bot]" -c user.email="41898282+github-actions[bot]@users.noreply.github.com" commit -q -m "Staff backups $(date -u +%Y-%m-%dT%H:%MZ)"
git push -q --force "$remote" "HEAD:refs/heads/$branch"
