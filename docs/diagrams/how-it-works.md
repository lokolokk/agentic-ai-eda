# How it works: the text behind the picture

Change the words here first, then redraw `how-it-works.html` and `how-it-works.png`. The full 12-step pipeline is in [architecture.md](../architecture.md).

| # | Who | Title | Story |
|---|---|---|---|
| START | You | Upload and ask | You ask: "Which weather is windiest?" The file is messy. |
| 1 | Code | Profile | Code counts the rows, gaps and odd values in the file. |
| 2 | AI | Plan fixes | The AI spots 20 wind speeds below zero. That is impossible. |
| 3 | You | Approve | You say: yes, empty those 20. Nothing changes before that. |
| 4 | Code | Clean | Code empties them and checks that no other cell changed. |
| 5 | AI | Write findings | The AI writes: "Snow is the windiest, at 4.31." |
| 6 | Code | Check numbers | Code works out 4.31 again. If it differs, the sentence is cut. |
| 7 | Code | Build report | Code puts the checked answer and charts on one page. |
| RESULT | You | Get the answer | Snow, not rain. Plus clean data and a chat for more questions. |

- **Order:** START, 1 to 7, RESULT. One path, no branches.
- **Columns:** AI (suggests; Qwen API), You (decide; Streamlit app), Code (computes and checks; Python, DuckDB).
- **Arrow labels:** only on the two arrows into the AI: "a summary, not your rows" and "new totals, not your rows".
- **Words:** the title names the step for technical readers, the story follows one example for everyone (chosen by the user, 2026-12-27).
- **Say beside the picture:** it follows one fix; the real run made eight.
- **Focus:** step 3, the one place the run stops and waits for a person.
- **Colors and fonts:** the app's own tag colors ([design.md](../design.md)). Each color sits under its column's name, so color is never the only sign.
- **Drawn with:** [diagram-design](https://github.com/cathrynlavery/diagram-design) (MIT), commit `987b526`, swimlane layout.
