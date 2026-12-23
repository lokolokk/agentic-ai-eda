---
name: "Agentic EDA"
description: "An analytical, high-precision light-mode design system for verifiable AI data exploration and human-in-the-loop data cleaning."
---

## Overview

Agentic EDA is built for analysts, operations leads, and data-curious teams who need to trust every number an AI reports. The visual language is inspired by modern analytical lab instruments and financial ledgers: cool paper surfaces, crisp hairline borders, tabular monospace figures, and restrained semantic color coding that distinguishes AI proposals, human approvals, and code-verified facts at a glance.

The design style is **Modern Analytical Minimalism**: flat tonal layers separated by 1px hairline borders, generous whitespace around the primary answer, and zero decorative clutter.

## Colors

The palette anchors on **Slate Teal** (`#004352` / `#0F5C6E`) for primary actions and active analytical focus, paired with **Cool Paper** (`#F8F9FB`) surfaces and **Warm Amber** (`#B45309`) accents for human-in-the-loop decisions. Semantic provenance tags each have their own high-contrast container pair:

- **Code checked / Verified (`verified`):** Emerald green (`#15803D` on `#DCFCE7` container) reserved strictly for code-verified answers, completed pipeline steps, and proven claims.
- **AI decided (`ai-tag`):** Crisp sky-slate (`#0C4A6E` on `#E0F2FE` container) for autonomous agent proposals.
- **You decided (`user-tag`):** Warm amber (`#78350F` on `#FEF3C7` container) for explicit user approvals and overrides.

```yaml
colors:
  verified: "#15803D"
  on-verified: "#FFFFFF"
  verified-container: "#DCFCE7"
  on-verified-container: "#14532D"
  ai-tag: "#0369A1"
  on-ai-tag: "#FFFFFF"
  ai-tag-container: "#E0F2FE"
  on-ai-tag-container: "#0C4A6E"
  user-tag: "#B45309"
  on-user-tag: "#FFFFFF"
  user-tag-container: "#FEF3C7"
  on-user-tag-container: "#78350F"
  light:
    primary: "#004352"
    on-primary: "#FFFFFF"
    primary-container: "#0F5C6E"
    on-primary-container: "#FFFFFF"
    secondary: "#4B626A"
    on-secondary: "#FFFFFF"
    secondary-container: "#CEE7F0"
    on-secondary-container: "#1D343B"
    tertiary: "#682C00"
    on-tertiary: "#FFFFFF"
    tertiary-container: "#8C3D00"
    on-tertiary-container: "#FFFFFF"
    error: "#BA1A1A"
    on-error: "#FFFFFF"
    error-container: "#FFDAD6"
    on-error-container: "#93000A"
    background: "#F8F9FB"
    on-background: "#191C1D"
    surface: "#F8F9FB"
    surface-dim: "#D8DADC"
    surface-bright: "#FFFFFF"
    surface-container-lowest: "#FFFFFF"
    surface-container-low: "#F2F4F5"
    surface-container: "#ECEEEF"
    surface-container-high: "#E7E8EA"
    surface-container-highest: "#E1E3E4"
    on-surface: "#191C1D"
    surface-variant: "#DBE4E8"
    on-surface-variant: "#40484B"
    outline: "#70787C"
    outline-variant: "#CBD5E1"
    inverse-surface: "#2E3132"
    inverse-on-surface: "#EFF1F2"
    inverse-primary: "#90D0E5"
  dark:
    primary: "#90D0E5"
    on-primary: "#003642"
    primary-container: "#0F5C6E"
    on-primary-container: "#DBF5FF"
    secondary: "#B2CAD3"
    on-secondary: "#1D343B"
    secondary-container: "#364C54"
    on-secondary-container: "#CEE7F0"
    tertiary: "#FFB68E"
    on-tertiary: "#532200"
    tertiary-container: "#8C3D00"
    on-tertiary-container: "#FFDBCA"
    error: "#FFB4AB"
    on-error: "#690005"
    error-container: "#93000A"
    on-error-container: "#FFDAD6"
    background: "#111415"
    on-background: "#E1E3E4"
    surface: "#111415"
    surface-dim: "#111415"
    surface-bright: "#363A3B"
    surface-container-lowest: "#0B0F10"
    surface-container-low: "#191C1D"
    surface-container: "#1D2021"
    surface-container-high: "#272A2C"
    surface-container-highest: "#323536"
    on-surface: "#E1E3E4"
    surface-variant: "#40484B"
    on-surface-variant: "#BFC8CC"
    outline: "#899296"
    outline-variant: "#40484B"
    inverse-surface: "#E1E3E4"
    inverse-on-surface: "#2E3132"
    inverse-primary: "#206679"
```

## Typography

A three-role technical type system: **Space Grotesk** for display answers and section headings, **Geist** for crisp UI copy and tables, and **Geist Mono** for file names, metrics, code-checked badges, and tabular numeric figures. All numeric readouts use `tabular-nums`.

```yaml
typography:
  display-lg:
    fontFamily: "Space Grotesk"
    fontSize: 36px
    fontWeight: 700
    lineHeight: 42px
    letterSpacing: -0.75px
  display-lg-mobile:
    fontFamily: "Space Grotesk"
    fontSize: 28px
    fontWeight: 700
    lineHeight: 34px
    letterSpacing: -0.5px
  headline-lg:
    fontFamily: "Space Grotesk"
    fontSize: 26px
    fontWeight: 600
    lineHeight: 32px
    letterSpacing: -0.4px
  headline-md:
    fontFamily: "Space Grotesk"
    fontSize: 20px
    fontWeight: 600
    lineHeight: 26px
    letterSpacing: -0.25px
  title-lg:
    fontFamily: "Geist"
    fontSize: 16px
    fontWeight: 600
    lineHeight: 22px
    letterSpacing: -0.1px
  title-md:
    fontFamily: "Geist"
    fontSize: 14px
    fontWeight: 600
    lineHeight: 20px
    letterSpacing: 0px
  body-lg:
    fontFamily: "Geist"
    fontSize: 15px
    fontWeight: 400
    lineHeight: 22px
    letterSpacing: 0px
  body-md:
    fontFamily: "Geist"
    fontSize: 14px
    fontWeight: 400
    lineHeight: 20px
    letterSpacing: 0px
  body-sm:
    fontFamily: "Geist"
    fontSize: 13px
    fontWeight: 400
    lineHeight: 18px
    letterSpacing: 0px
  label-lg:
    fontFamily: "Geist"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0.1px
  label-md:
    fontFamily: "Geist"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0.15px
  label-sm:
    fontFamily: "Geist"
    fontSize: 12px
    fontWeight: 600
    lineHeight: 14px
    letterSpacing: 0.25px
  mono-md:
    fontFamily: "Geist Mono"
    fontSize: 13px
    fontWeight: 500
    lineHeight: 18px
    letterSpacing: 0px
  mono-sm:
    fontFamily: "Geist Mono"
    fontSize: 12px
    fontWeight: 500
    lineHeight: 16px
    letterSpacing: 0px
```

## Layout & Spacing

Desktop-first **Focused Workspace Split** that uses the full viewport width (`max-w-[1440px] mx-auto`): a full-width top bar and compact 8-step progress bar sit above a 12-column grid (8 columns for the primary analytical flow—Answer first, Evidence second, Details last—and 4 columns for the persistent Follow-up Chat & Export dock). Built on a strict 4px/8px spacing scale.

```yaml
spacing:
  gutter-xs: 4px
  gutter-sm: 8px
  gutter-md: 16px
  gutter-lg: 24px
  gutter-xl: 32px
  section: 28px
  page-margin: 24px
```

## Elevation & Depth

Flat tonal layering with **Crisp Hairlines**. Primary cards sit on `surface-container-lowest` (`#FFFFFF`) over a `surface` (`#F8F9FB`) canvas, bounded by 1px `outline-variant` borders (`#CBD5E1`) with zero heavy drop shadows. Secondary summary strips and dropped-claim callouts use `surface-container-low` (`#F2F4F5`) to recede quietly.

## Shapes

Controlled, technical radii: `8px` (`DEFAULT`) for buttons, inputs, and chat bubbles; `12px` (`md`) for primary analytical cards and panels; `6px` (`sm`) for inline code badges and provenance tags; `9999px` (`full`) for stepper nodes and status pills.

```yaml
rounded:
  sm: 6px
  DEFAULT: 8px
  md: 12px
  lg: 16px
  full: 9999px
```

## Motion & Micro-interaction

Motion is crisp, immediate, and strictly functional. Interactive hover states and button presses resolve in `100ms`, while panel transitions settle in `200ms` with an ease-out curve. Nothing loops or pulses.

```yaml
motion:
  state-change:
    duration: 100ms
    delay: 0ms
    timingFunction: ease-out
  surface-enter:
    duration: 200ms
    delay: 0ms
    timingFunction: cubic-bezier(0.2, 0, 0, 1)
```

## Voice & Content Strategy

- **Tone:** Direct, evidence-backed, and transparent. State what was measured, what was changed, and how it was verified—never hype or hedge.
- **Capitalisation:** Sentence case for headings, timeline entries, and button labels (`Download cleaned CSV`, `New file`).
- **Numbers:** Always use `tabular-nums`, comma thousand-separators (`5,000`, `97,878.97`), and exact two-decimal precision for currency/spend figures.

## Components

Component implementations live as individual HTML sticker sheet files in
`components/`. Each file contains the canonical, styled HTML components with
`<!-- COMPONENT: name -->` comment markers. Read each file before use.

- **Badge** → `@components/badge.html` — `badge-numeric`, `badge-dot`
- **Button** → `@components/button.html` — `button-primary`, `button-icon`, `button-with-icon`
- **Card** → `@components/card.html` — `card-elevated`, `card-action`, `card-interactive`, `card-interactive-2`
- **Table** → `@components/table.html` — `table-standard`, `table-interactive`, `table-selectable`
