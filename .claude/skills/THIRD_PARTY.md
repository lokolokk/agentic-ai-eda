# Third-party skills

Copied into this repo as plain files (read in full before commit). No installer, no plugin, no hooks, nothing global. Nothing here runs code on its own.

## frontend-design

- Source: https://github.com/anthropics/skills, folder `skills/frontend-design/`
- Pinned commit: `c82f95bc9d46711013adb11f692bcd915f559ce0` (2026-12-04)
- License: Apache License 2.0. The full text is kept beside the skill in `frontend-design/LICENSE.txt`.
- Copied unmodified (2 files: `SKILL.md`, `LICENSE.txt`).

## unslop

- Source: https://github.com/heydamir/unslop, folder `skills/unslop/`
- Pinned commit: `7b01aa91a3f0074dadc00d6d4b3d098ab12dcbfd` (2026-12-18)
- Author: Damir Sokolovsky ([@heydamir](https://x.com/heydamir), https://heydamir.design/unslop)
- License: [Creative Commons Attribution 4.0 International (CC BY 4.0)](https://creativecommons.org/licenses/by/4.0/). Credit: "unslop" by Damir Sokolovsky, https://github.com/heydamir/unslop. Copied unmodified at the commit above; the credit lines inside `SKILL.md` and `references/` stay.
- Copied unmodified (17 files, including `scripts/*.mjs` and `references/refs/*.webp`).
- The `scripts/` (Node, need Playwright and ffmpeg) only serve the optional "story video" and page snapshot steps. They are never run in this project.

## Not added

`impeccable`: its installer turns on telemetry, adds hooks and downloads a binary (PRD, App UI intent).
