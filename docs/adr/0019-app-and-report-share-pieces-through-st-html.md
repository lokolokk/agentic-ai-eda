---
status: accepted
date: 2026-12-22
---

# The app shows the report's own pieces through `st.html` and `st.plotly_chart`

The report's text pieces (answer, trail, claims, notes) are Jinja parts rendered to HTML and shown with `st.html`; charts are one `go.Figure` function shown with `st.plotly_chart(fig, theme=None)` and turned into HTML for the report. The T13 spike (Streamlit 1.68.0, in the in-app browser, no internet) showed `st.html` draws them with no box and no iframe, keeps a scoped `<style>` block, inline styles and `<details>`, and the chart draws with our colors and a zero baseline without any CDN. So the download looks like the screen (plan rule 15).

Rules that follow from the spike:

- The page is forced to the light theme (`.streamlit/config.toml`, `theme.base = "light"`), or Streamlit's own dark theme hides our ink text.
- Every piece's CSS is scoped under one class (`.lab`). `st.html` is not iframed, so unscoped CSS would restyle Streamlit itself.
- No `unsafe_allow_javascript`. Pieces are plain HTML and CSS; `<details>` does the opening.

## Considered options

- **A: show the whole report in a framed box** (`st.components.v1.html` or an iframe): kept as the fallback. It would work but leaves a box inside the page and a second scroll area, and the report's look would not be the app's look.
- **Rebuild the report in Streamlit widgets:** rejected. A second copy of the look that drifts from `report.html`.
