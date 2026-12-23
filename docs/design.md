# Design: the Stitch look

One look for the app and `report.html` (plan rules 20 to 27, [ADR-0020](adr/0020-the-stitch-look-and-an-app-only-style-file.md)). Target pictures: [`design-stitch/`](design-stitch/). Light only. Built task by task (todo T23 to T29): colors, fonts, tags, top bar and steps are in (T23), the Upload screen and its fold (T24), the Approve cards (T25), the result cards (T26), the chat column (T27), the states with no picture (T28); chat column and chart colors are not yet.

## Colors

| Name | Hex | Used for | Contrast |
|---|---|---|---|
| canvas | `#f8f9fb` | the app's page (the report is white) | |
| surface | `#ffffff` | inputs, the file name chip, later cards | |
| text | `#191c1d` | body and headings | 16.3:1 |
| muted | `#40484b` | captions, trail detail | 8.9:1 |
| hairline | `#cbd5e1` | 1px lines and borders | lines only |
| primary | `#004352` | primary button, links, the lit step, changed cells | 10.4:1 |
| verified | `#15803d` | done steps, the ✓ of a checked claim | 4.8:1 |
| waiting | `#b45309` | the Approve step's circle and line; its words are `#92400e` | 5.0:1 (white on it), 6.7:1 |
| dropped | `#ba1a1a` | the ✗ of a dropped claim, undone rows | 6.1:1 |

Tags (who did it) are tinted pills with their words inside: AI decided `#0c4a6e` on `#e0f2fe`, You decided `#78350f` on `#fef3c7`, Code checked `#14532d` on `#dcfce7` (all above 8:1).

Charts draw their one series in the primary `#004352` (10.4:1 on canvas). `validate_palette.js` fails it as a categorical color (too dark and grey); that is accepted for a single series with its values written on it. A chart with a second series must pick new colors and run the validator.

## Color is never the only sign (dataviz `validate_palette.js`, light, surface `#f8f9fb`)

Green, red and amber are **not** told apart by color alone by color-blind readers: green/red ΔE 4.4 (deutan), green/amber ΔE 6.8 (protan); red/amber is close even with full color vision (ΔE 9.2). These are status marks, not chart series, so each one carries a shape or words: `✓`, `✗` and "Dropped", "Waiting for you", the words in each tag. A new use of these colors must do the same.

## Type

| Role | Font | Size / line | Weight |
|---|---|---|---|
| Headings, the answer | Space Grotesk | 20/26 section, 26/32 answer, 28/36 report title | 600 to 700 |
| Body, buttons, tables | Geist | 15/22 (tables 14/20) | 400 to 600 |
| File name, step numbers | Geist Mono | 12 to 13 | 500 |

The app serves the three fonts from `app/static/` (`app/static/FONTS.md`). The report falls back to system fonts. Sentence case everywhere; numbers in tables use tabular figures.

## Frame

- Wide page, at most 1440px. Top bar: the name, then the file's own name.
- The eight steps sit under it, always shown: `✓` done, a number in a circle for the rest, the lit one teal, Approve amber with "Waiting for you" while it waits.
- Radius 8px on buttons and inputs, 6px on tags and chips, 12px on cards. No shadows.
- Upload: a white card (heading, one line, file box, chosen file with its size, question, Run), then a card with the first rows, numbers on the right. After Run both are hidden and "New file" appears at the right of the top bar, once the run pauses or ends.
- Results: white cards. The answer card carries three numbers (rows before and after, cells changed, claims checked and dropped), in the app and in `report.html`; then How this was made, one card per chart with its claims, before and after, dropped claims.
- Right column: a "Chat width" slider (30 to 55%, starts at 40), the chat card, the two downloads. It stays put and scrolls on its own, the chat box at its bottom; under 640 px it scrolls with the page. While an answer is being made the slider, "New file" and "Add to report" are gone, because a click would cut it short. After a re-clean the page jumps to the top.
- On a phone (640 px or narrower) everything is one column and the steps sit in two rows of four. An error is a red line "The run stopped." with the reason under it, wrapped.
- Re-clean in the chat column: the same cards, tagged "New" or "From your last cleaning", a "Stays the same" line above them, then "Yes, redo the cleaning" and "No, keep what I have".
- Approve: one white card per fix (grey severity tag, what it does, what it would touch, "AI suggests" and the reason, Yes / No as two buttons with the picked one dark and a ✓, note). A fix the AI set aside says so and asks "Restore and apply?". Fixes that need no answer are listed in a "Runs by itself" card on the right.

## Principles

1. The answer comes first; the trail says who did each step.
2. Color means one thing each, and every color is next to a word.
3. A chart is allowed to say "not enough data" instead of drawing something misleading (ADR-0018).
4. The screen and the download are the same pieces (rule 15): the app-only file styles only Streamlit's frame and widgets (ADR-0020).
5. Write words from the reader's side: "Send answers", "Only 2 days of data", not "Run pipeline" or "N/A".

## `unslop` audit (2026-12-23, Upload, Approve, Results)

No gradients, glows, emoji icons, badges or hype words. Fixed: the extra space above chart card headings. Suggestions, not done:

- Each result chart says its title twice (card heading and plot title).
- A wide empty gap sits above "Done." and above the Approve heading.
- A claim can say `42845` where the chart says `42,845` (the AI's own words).
- Headings use weight 600 to 700; `unslop` prefers at most 600. The Stitch design chose this.

