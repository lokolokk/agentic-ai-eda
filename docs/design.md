# Design: the calm lab report

One look for the app and `report.html` (plan rule 15, 17). Made with `frontend-design` (plan, then review against the brief); colors checked with `dataviz`. Light only: dark mode is out of scope ([PRD, App UI intent](prd.md#app-ui-intent-confirmed-2026-12-21)), so the validator ran in light mode only.

**Subject:** a recruiter watches an agent clean a CSV and prove its numbers. **World:** a lab notebook, a printed report: white paper, ink, one stamp color. **Character:** calm, exact, plain. **Memorable thing (the one bright element):** the trail, three plain tags that say who did each step.

## Base palette (white page, 5 colors)

| Name | Hex | Used for | On white |
|---|---|---|---|
| page | `#ffffff` | the page | |
| text | `#1b1f24` | all body text, headings, tag labels | 16.6:1 |
| muted | `#5b6470` | captions, axis text, trail detail | 6.0:1 |
| hairline | `#d9dde2` | rules and table lines (1px) | lines only |
| accent | `#1f5fbf` | the lit station, links, the one primary button, the chart's main series | 6.1:1 |

The accent is the only brand color. It never sits inside a tag. Other chart series use text/muted grey, never a second hue.

## Meaning set (color carries a meaning, always with a label)

| Meaning | Hex | How it shows |
|---|---|---|
| AI decided | `#6a4ce2` violet | 8px dot, then the words in text ink |
| You decided | `#c77700` amber | 8px dot, then the words in text ink |
| Code checked | `#00978a` teal | 8px dot, then the words in text ink |
| ✓ checked claim | `#006c10` green | the ✓ glyph; the claim text stays in text ink |
| Dropped claim | `#e0555a` red | a ✗ glyph and the word "Dropped"; text stays in text ink |
| Station: done | text ink | the name, with a ✓ |
| Station: lit (running) | accent | the name, 2px accent underline |
| Station: waiting for you (Approve) | amber `#c77700` | the name in `#8a4b00`, 2px amber underline; same hue as You decided because a person is the next step |
| Station: later | `#6b7480` (4.7:1) | the name, 2px hairline underline |

Rules: a tag is a dot plus a label, never colored text (the three hues are 3.5 to 5.6:1 on white, so they only mark; the words are ink). Status and tag colors are used only for their meaning. Red and amber are never the only difference between two things: ✗ and the word "Dropped" carry it.

## Validator (dataviz `validate_palette.js`, light, surface `#ffffff`, `--pairs all`)

```
tags   #6a4ce2,#c77700,#00978a
  Lightness band PASS · Chroma floor PASS · CVD separation PASS (worst #00978a vs #c77700, ΔE 12.8 protan)
  Normal-vision floor PASS (worst ΔE 22.0) · Contrast vs surface PASS (all >= 3:1)  -> ALL CHECKS PASS

accent + ✓ + dropped   #1f5fbf,#006c10,#e0555a
  Lightness band PASS · Chroma floor PASS · CVD separation PASS (worst #e0555a vs #006c10, ΔE 8.9 protan)
  Normal-vision floor PASS (worst ΔE 26.9) · Contrast vs surface PASS (all >= 3:1)  -> ALL CHECKS PASS
```

Notes from the runs (so nobody "fixes" them wrong):
- The first graphite tag (`#3a4450`) failed the chroma floor (a grey reads as "no color"), so Code checked became teal.
- The first green/red pair (`#1a7f3c`/`#dc3c3d`) was a CVD WARN (ΔE 6.5), so ✓ got the darker green and dropped the lighter red.
- Accent blue next to the violet tag fails (ΔE 5.6), so the accent never appears inside a tag, and a tag never appears on the lit station.
- Amber next to dropped red fails (ΔE 5.8). They never share a row: amber marks "a person decides", red only marks a dropped claim, and the ✗ plus the word carry the meaning. Amber, teal and red are under 4.5:1 on white, so each always sits next to a visible label (dataviz relief rule).
- Chart colors: one series uses the accent; any further series use text ink and muted grey with a direct label. No chart needs a second hue today. A chart that does must re-run the validator first.

## Type (roles, no downloads)

Stack for everything: `system-ui, -apple-system, "Segoe UI", sans-serif`. The report is one downloaded file and the in-app browser has no internet, so no web fonts. Streamlit's theme sets the app's font; T13 settles how much of this stack the app can own.

| Role | Size / line | Weight | Color |
|---|---|---|---|
| Answer (the ✓ line) | 24 / 32 | 500 | text |
| Page title | 28 / 36 | 500 | text |
| Section heading | 18 / 24 | 500 | text |
| Body | 15 / 22 | 400 | text |
| Caption, axis text, trail detail | 13 / 20 | 400 | muted |
| Big number (a result, a count) | 32 / 36 | 500, tabular figures | text |
| Table cell, numbers | 14 / 20 | 400, tabular figures | text |

Two weights (400, 500). Sentence case everywhere. No ALL CAPS labels, no italics for emphasis, no letter spacing. Lines under 75 characters. Numbers use thousands commas everywhere (`42,845`).

## Space, shape, depth

- 4px grid: 4, 8, 12, 16, 24, 32, 48. Inside a group 4 to 8, between groups 16 to 24, between sections 32 to 48.
- Page: one column, max 880px wide, 24px side padding. Charts fill the column.
- Radius: 6px on buttons and inputs; nothing else is rounded. No cards, no shadows, no boxes around results. Sections are separated by space and one hairline.
- Motion: the lit station changes at 150ms (color only). Nothing loops, pulses or slides.

## Layout (top to bottom, the 7 musts in order)

```
 1  Upload and question
 ┌──────────────────────────────────────────────────────────┐
 │ [ Choose a CSV ]  online_retail_5k.csv                    │
 │ Your question  which countries buy the most?   [ Run ]    │   <- Run is the one primary (accent fill)
 └──────────────────────────────────────────────────────────┘

 2  CSV preview            first 10 rows, hairline table, muted header

 3  Station map            Upload ✓  Issues ✓  Plan ✓  Approve  Clean  Charts  Claims  Report
                           ───────  ───────  ──────  ═══════   ─────  ──────  ──────  ──────
                           (done)   (done)   (done)  (amber)   (grey, later)

 4  Approval form          one form, one "Approve fixes" button (accent fill)
                           Remove 79 duplicate rows              ( ) yes  ( ) no   note: ______
                           Drop 12 rows with UnitPrice 0         ( ) yes  ( ) no   note: ______

 5  Results (no box)
      ✓ United Kingdom bought the most: 42,845 units           <- the answer, 24px
      ● AI decided    Planned 3 fixes for your question          <- trail, 5 lines, each opens
      ● You decided   Approved 3
      ● Code checked  79 rows removed, as planned
      ● AI decided    Picked 3 charts
      ● Code checked  3 claims ✓, 1 dropped
      [ chart: bars from 0, values on bars, plain axis names, tall ]
        ✓ United Kingdom has 93.73% of units
        ✗ Dropped: Norway 75, the table says 73
        ● Code checked  Only 2 days of data, so this compares the days. It can't show a trend.
      Before and after data   (5,000 rows -> 4,909 rows; changed cells marked)
      Data details            (folded: profile and totals)

 6  Chat box               "Ask a follow-up"   [ Send ]      short station map: Router · tool · Claims check

 7  Downloads              [ cleaned.csv ]  [ report.html ]   (secondary buttons: hairline, no fill)
```

Alignment: everything left-aligned to one edge. Numbers right-aligned in tables.

## Principles

1. One bright thing: the trail. Everything else is paper and ink.
2. Color means one thing each, and every color is next to a word.
3. A chart is allowed to say "not enough data" instead of drawing something misleading (ADR-0018).
4. The screen and the download are the same pieces (rule 15): no second stylesheet for the app.
5. Write words from the reader's side: "Approve fixes", "Only 2 days of data", not "Run pipeline" or "N/A".

## Review against the brief (defaults avoided, and what changed)

| Default or first try | Why it is a default | Now |
|---|---|---|
| Tags as tinted pills | the "badge" look the brief rules out; user picked the dot look (2026-12-22) | dot plus text |
| Graphite for Code checked | failed the chroma floor | teal `#00978a` |
| Small ALL CAPS "AI DECIDED" labels | the commonest generated-page tell | sentence case |
| Header line "N rows · M columns · K duplicates" (today's report) | meta string joined with middle dots | three short lines or a small table |
| Cream page, terracotta accent | listed as an AI default; brief says white | white page, blue accent |
| Mono font for small labels | default, no reason here | system sans, tabular figures only for numbers |
| `→` on buttons, 01/02/03 numbers | the stations are a real sequence, so the map keeps its order, but no numbers | ✓ marks, no numbers |
| Cards for each result | identical-card-grid look | no boxes; space and hairlines |

`unslop` audits the finished app and report (T16, T20).
