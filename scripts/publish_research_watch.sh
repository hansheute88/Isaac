#!/usr/bin/env bash
# Isaac Research Watch – branch prepare + digest publish.
#
# Split on purpose:
#   --prepare   fetch/create and check out the digest branch BEFORE the runner
#               writes files (avoids untracked-file checkout conflicts)
#   --publish   stage, commit, push; push/PR failures are soft warnings (exit 0)
#
# Exit codes:
#   0  success, nothing to do, or soft publish failure (missing remote/token)
#   1  real local failure (not a git repo, cannot check out, commit failed)
#
# Env:
#   RESEARCH_WATCH_BRANCH   default research-watch; main/master are hard-refused
#   RESEARCH_WATCH_REMOTE   default origin
#   RESEARCH_WATCH_DIR      default research_digests
#   RESEARCH_WATCH_PUSH     "0" disables push (commit stays local)
#   RESEARCH_WATCH_OPEN_PR  "1" attempts `gh pr create` (soft, default off)
#   GH_TOKEN / GITHUB_TOKEN optional token for gh
#   GH_BIN                  default gh
set -uo pipefail

MODE="${1:-}"
BRANCH="${RESEARCH_WATCH_BRANCH:-research-watch}"
REMOTE="${RESEARCH_WATCH_REMOTE:-origin}"
DIR="${RESEARCH_WATCH_DIR:-research_digests}"
PUSH="${RESEARCH_WATCH_PUSH:-1}"
OPEN_PR="${RESEARCH_WATCH_OPEN_PR:-0}"
GH_BIN="${GH_BIN:-gh}"
MESSAGE="${RESEARCH_WATCH_MESSAGE:-research-watch: digest $(date -u +%Y-%m-%dT%H:%MZ)}"

log() { printf '%s\n' "$*"; }
soft() { log "::warning::$*"; log "publish: soft-fail (exit 0) — $*"; exit 0; }
hard() { log "::error::$*"; log "publish: failed — $*"; exit 1; }

in_git_repo() { git rev-parse --is-inside-work-tree >/dev/null 2>&1; }
has_remote() { git remote get-url "$REMOTE" >/dev/null 2>&1; }

# The digest branch is the only ref this script may ever write. 'main'/'master'
# (also as refs/heads/…, origin/main, …) stay human-only: no env override can
# redirect a scheduled run onto an integration branch.
guard_branch() {
  local name="$BRANCH"
  name="${name#refs/heads/}"
  name="${name#refs/remotes/}"
  name="${name#remotes/}"
  name="${name#"$REMOTE"/}"
  case "$name" in
    main|master)
      hard "protected branch '$name' refused (RESEARCH_WATCH_BRANCH='$BRANCH') — digests go to a side branch, never '$name'"
      ;;
  esac
  return 0
}

configure_identity() {
  if [ -z "$(git config --get user.name || true)" ]; then
    git config user.name "isaac-research-watch"
  fi
  if [ -z "$(git config --get user.email || true)" ]; then
    git config user.email "actions@users.noreply.github.com"
  fi
}

prepare() {
  guard_branch
  in_git_repo || hard "not a git repository"
  configure_identity
  if ! has_remote; then
    log "prepare: remote '$REMOTE' not configured — local branch '$BRANCH' only"
    git checkout -B "$BRANCH" >/dev/null 2>&1 || hard "cannot create local branch '$BRANCH'"
    log "prepare: on local '$BRANCH' (no remote)"
    return 0
  fi
  if git fetch --quiet "$REMOTE" "$BRANCH" 2>/dev/null \
    && git rev-parse --verify --quiet "refs/remotes/$REMOTE/$BRANCH" >/dev/null; then
    log "prepare: tracking $REMOTE/$BRANCH"
    git checkout -B "$BRANCH" "refs/remotes/$REMOTE/$BRANCH" >/dev/null 2>&1 \
      || hard "cannot check out $REMOTE/$BRANCH (untracked files in the way?)"
  else
    log "prepare: '$BRANCH' not on '$REMOTE' yet — creating it"
    git checkout -B "$BRANCH" >/dev/null 2>&1 || hard "cannot create branch '$BRANCH'"
  fi
  log "prepare: on branch '$BRANCH'"
}

publish() {
  guard_branch
  in_git_repo || hard "not a git repository"
  configure_identity

  current="$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "")"
  if [ "$current" != "$BRANCH" ]; then
    log "publish: currently on '$current' — preparing '$BRANCH' first"
    prepare
  fi

  if [ ! -d "$DIR" ]; then
    log "publish: no '$DIR' directory — 0 commits (nothing to publish)"
    return 0
  fi

  git add -- "$DIR"
  if git diff --cached --quiet; then
    log "publish: no changes — 0 commits, working tree clean"
    return 0
  fi

  if ! git commit --quiet -m "$MESSAGE"; then
    hard "commit failed"
  fi
  COMMIT="$(git rev-parse --short HEAD)"
  log "publish: local commit $COMMIT on '$BRANCH'"

  if [ "$PUSH" = "0" ]; then
    log "publish: push disabled (RESEARCH_WATCH_PUSH=0) — commit $COMMIT stays local"
    return 0
  fi

  if ! has_remote; then
    log "publish: push skipped — remote '$REMOTE' not configured (commit $COMMIT not published)"
    return 0
  fi

  if git push --quiet "$REMOTE" "HEAD:$BRANCH"; then
    log "publish: pushed $COMMIT to $REMOTE/$BRANCH"
  else
    log "::warning::push failed (missing credentials, protected branch or network) — local commit $COMMIT is NOT published; remote stays unchanged"
  fi

  maybe_open_pr
  return 0
}

maybe_open_pr() {
  if [ "$OPEN_PR" != "1" ]; then
    return 0
  fi
  token="${GH_TOKEN:-${GITHUB_TOKEN:-}}"
  if ! command -v "$GH_BIN" >/dev/null 2>&1; then
    log "publish: PR skipped — '$GH_BIN' not installed (soft)"
    return 0
  fi
  if [ -z "$token" ]; then
    log "publish: PR skipped — no GH_TOKEN/GITHUB_TOKEN (soft)"
    return 0
  fi
  if "$GH_BIN" pr view "$BRANCH" >/dev/null 2>&1; then
    log "publish: PR for '$BRANCH' already exists"
    return 0
  fi
  if "$GH_BIN" pr create --base main --head "$BRANCH" \
      --title "Research watch digests" \
      --body "Automatische Research-Watch-Digests (Papers, Foren, OSS). Kein Kernel-Code." \
      >/dev/null 2>&1; then
    log "publish: PR opened for '$BRANCH'"
  else
    log "::warning::PR creation failed (permissions/base branch?) — digests are still on '$BRANCH'"
  fi
  return 0
}

case "$MODE" in
  --prepare) prepare ;;
  --publish) publish ;;
  *)
    log "usage: $0 --prepare | --publish"
    exit 2
    ;;
esac
