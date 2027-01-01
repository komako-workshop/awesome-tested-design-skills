#!/usr/bin/env bash
# Daily sync: rebuild the READMEs from the live catalog and push only when something changed.
#
#   bash scripts/sync_daily.sh
#
# Meant to be called once a day, right after the catalog on stringers.io has been published.
# It touches nothing outside this repository and exits non-zero (pushing nothing) if any step fails.
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."

BRANCH=main
GENERATED=(README.md README.zh-CN.md data/catalog.json skills/find-design-skills/SKILL.md
           .claude-plugin/plugin.json .claude-plugin/marketplace.json)

if [ -n "$(git status --porcelain --untracked-files=no)" ]; then
  echo "sync_daily: the working tree has uncommitted changes; refusing to sync over them" >&2
  exit 1
fi

# 1. Start from the latest origin/main.
git fetch --quiet origin "$BRANCH"
git checkout --quiet "$BRANCH"
git merge --quiet --ff-only "origin/$BRANCH"

# 2. Regenerate from the live catalog, then make sure the result still passes the offline tests.
python3 scripts/generate_readme.py
if ! TEST_LOG=$(python3 -m unittest discover -s tests 2>&1); then
  echo "sync_daily: the regenerated files fail the unit tests; nothing was committed" >&2
  printf '%s\n' "$TEST_LOG" | tail -n 25 >&2
  git checkout --quiet -- "${GENERATED[@]}" 2>/dev/null || true
  exit 1
fi

# 3. Commit and push only if something changed.
sync_repo_description() {
  local gh_bin desc cur
  gh_bin=$(command -v gh 2>/dev/null || ([ -x "$HOME/.local/bin/gh" ] && echo "$HOME/.local/bin/gh") || true)
  [ -n "$gh_bin" ] || return 0
  desc=$(python3 -c '
import json
s = json.load(open("data/catalog.json"))["stats"]
print("Awesome Tested Design Skills for Claude Code, Cursor, Codex & Meta Muse — %s open-source UI, frontend, motion, 3D & video AI design Skills tested side-by-side (%s worth installing, %s publicly excluded), updated daily with live video previews." % (format(s["tested"], ","), format(s["worth_installing"], ","), format(s["excluded"], ",")))
')
  cur=$("$gh_bin" repo view komako-workshop/awesome-tested-design-skills --json description --jq .description 2>/dev/null || true)
  if [ "$cur" != "$desc" ]; then
    "$gh_bin" repo edit komako-workshop/awesome-tested-design-skills --description "$desc" >/dev/null 2>&1 || true
  fi
}

git add -- "${GENERATED[@]}"
if git diff --cached --quiet; then
  sync_repo_description
  echo "sync_daily: already up to date"
  exit 0
fi

TESTED=$(python3 -c "import json; print(json.load(open('data/catalog.json'))['stats']['tested'])")
git -c user.name="$(git config user.name || echo stringers-sync)" \
    -c user.email="$(git config user.email || echo stringers-sync@users.noreply.github.com)" \
    commit --quiet -m "docs: daily sync awesome tested design skills (${TESTED} tested)"
git push --quiet origin "HEAD:$BRANCH"
sync_repo_description
echo "sync_daily: pushed $(git rev-parse --short HEAD) (${TESTED} tested)"
