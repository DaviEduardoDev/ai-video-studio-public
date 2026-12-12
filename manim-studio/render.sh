#!/usr/bin/env bash
set -e
export PATH="$HOME/.local/bin:$PATH"
SCENE_NAME="${1:-AIVideoShowcase}"
SCENE_FILE="${2:-scenes/showcase.py}"

cd "$(dirname "$0")"
~/.local/bin/micromamba run -p "$PWD/.conda-env" manim -qh "$SCENE_FILE" "$SCENE_NAME"
