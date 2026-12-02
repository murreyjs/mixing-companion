#!/bin/sh
# setup-leap.sh: set up the LEAP submodule, its Claude Code skills and kb/.
#
# Usage: tools/setup-leap.sh [--pinned]
#   (default)  update leap/ to the latest commit on its tracked branch (main)
#   --pinned   check out the leap commit this repo records instead
#
# Runs leap's own configurator non-interactively with only the Claude guide
# and skills steps enabled. Every other step (other agents, check-md install,
# QMD, .gitignore, submodule.recurse) is answered "no". Safe to rerun.

set -eu

usage() {
  sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'
}

pinned=false
for arg in "$@"; do
  case "$arg" in
    --pinned) pinned=true ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $arg" >&2; usage >&2; exit 1 ;;
  esac
done

cd "$(git rev-parse --show-toplevel)"

# 1. Submodule
if [ "$pinned" = true ]; then
  echo "==> Checking out the recorded leap commit"
  git submodule update --init leap
else
  echo "==> Updating leap to the latest commit on its tracked branch"
  git submodule update --init --remote leap
fi

# 2. Leap's configurator: kb/, leap.user, skills into .claude/commands/.
# CLAUDE.md already exists, so non-interactive mode leaves it untouched.
echo "==> Running leap/scripts/setup-leap.sh"
bash leap/scripts/setup-leap.sh -n --claude --skills

# 3. Project LEAP settings (never overwritten)
settings=kb/leap-settings.md
if [ -e "$settings" ]; then
  echo "==> $settings exists; leaving it as is"
else
  echo "==> Creating $settings"
  cat > "$settings" <<'EOF'
# LEAP Settings

**Purpose:** Project-specific LEAP configuration for the Mixing Companion.<br>
**Template:** `leap/kb/template-leap-settings.md`

---

## LEAP Compliance Target

**Current Target:** Level 1 (Essential)

**Rationale:** Adopt the core loop (goals, plan and completion summary per feature branch) without duplicating the design docs in `docs/`.

## Test Coverage Requirements

Level 1 baseline: 50% or the project minimum, whichever is higher. Each feature's "Done when" criteria in `docs/IMPLEMENTATION.md` §3 are the real bar.

## Project-Specific Conventions

- `docs/IMPLEMENTATION.md` is the source of truth. On any conflict with `kb/`, it wins.
- `kb/` holds only LEAP workflow files: feature goals, plans, phase docs, handoffs, completion summaries and PR descriptions.
- Architecture decisions stay in `docs/ADR.md`, not `kb/adr/`.
- The hard rules in `CLAUDE.md` take precedence over LEAP guidance.
EOF
fi

echo "==> Done. Skills:"
ls -1 .claude/commands/leap-*.md
