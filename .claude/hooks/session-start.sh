#!/bin/bash
set -euo pipefail

# Only meaningful inside a Claude Code cloud session container.
if [ "${CLAUDE_CODE_REMOTE:-}" != "true" ]; then
  exit 0
fi

git config --global user.name "Kalkulus1"
git config --global user.email "mumunim10@gmail.com"
