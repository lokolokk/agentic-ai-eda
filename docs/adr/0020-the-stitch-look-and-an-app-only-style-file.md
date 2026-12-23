---
status: accepted
date: 2026-12-23
---

# The Stitch look, with an app-only style file beside the shared one

The user picked a new look (the Stitch designs in `docs/design-stitch/`): cool paper, slate teal, tinted tags, numbered steps, three own fonts. It replaces the "calm lab report" look of plan rule 17. [design.md](../design.md) holds the values. Streamlit stays, with its real widgets restyled.

This amends [ADR-0019](0019-app-and-report-share-pieces-through-st-html.md):

- The shared pieces and their CSS stay as they were: `parts/style.html.j2`, every rule under `.lab`, used by the app and `report.html`.
- A second file, `app/style.css`, styles the app's own frame and widgets. Every selector in it names a Streamlit container key (`.st-key-...`); a test checks it. `report.html` never gets it.
- The fonts live in `app/static/` and the app serves them (`server.enableStaticServing`, `[[theme.fontFaces]]`), so nothing is fetched from the internet. `report.html` does not carry them: it names them first and falls back to system fonts.

## Considered options

- **A custom front end:** rejected by the user. It would rebuild upload, approval and chat for the look alone.
- **All styles in the shared file:** rejected. The download would carry rules for widgets it does not have.
- **Fonts from Google's servers:** rejected. The app should work without the internet, and a page view should not be reported to a third party.
- **Fonts embedded in `report.html`:** rejected. It adds about 640 KB to every report.
