#!/usr/bin/env zsh
# screenshot installer — idempotent, safe to re-run. Skills only: no hooks or wrappers.

set -euo pipefail

REPO_DIR="${0:A:h}"

print "==> screenshot installer"
print ""

if command -v claude &>/dev/null; then
  claude plugin marketplace add "${REPO_DIR:h}" 2>/dev/null || true
  claude plugin install screenshot@losus-ai 2>/dev/null || true
  # install is a no-op when already installed; update pulls a bumped version
  claude plugin marketplace update losus-ai 2>/dev/null || true
  claude plugin update screenshot@losus-ai 2>/dev/null || true
  print "✓ Plugin registered with Claude Code"
else
  print "⚠ claude CLI not found — skipping plugin registration"
  print "  Run manually: claude plugin marketplace add ${REPO_DIR:h} && claude plugin install screenshot@losus-ai"
fi

print ""
print "==> screenshot installed."
print "    Skill available as /ss in every session."
