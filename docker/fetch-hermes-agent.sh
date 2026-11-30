#!/usr/bin/env bash
# Вендорит hermes-agent@18a76be12 в docker/hermes-agent для сборки образа
# terralogic-engine. Почему так: wheel/sdist upstream запрещает (setup.py
# guard), а codeload.github.com периодически отдаёт HTTP 429 — поэтому
# забираем конкретный коммит через git fetch, а не архив по URL.
#
# Запускать один раз перед первой сборкой: docker/fetch-hermes-agent.sh
set -euo pipefail

COMMIT=18a76be124d7c16ed98b629a358b23fef76a7f46
DEST="$(cd "$(dirname "$0")" && pwd)/hermes-agent"

if [ -f "$DEST/pyproject.toml" ]; then
    echo "already vendored: $DEST"
    exit 0
fi

mkdir -p "$DEST"
git -C "$DEST" init -q
git -C "$DEST" remote add origin https://github.com/NousResearch/hermes-agent.git 2>/dev/null || true
git -C "$DEST" fetch -q --depth 1 origin "$COMMIT"
git -C "$DEST" checkout -q FETCH_HEAD

# для editable-установки через uv sync нужны только python-пакеты
rm -rf "$DEST"/{.git,node_modules,tests,website,web,apps,ui-tui,optional-skills,docs,.github,venv}

echo "vendored hermes-agent@$COMMIT -> $DEST"
