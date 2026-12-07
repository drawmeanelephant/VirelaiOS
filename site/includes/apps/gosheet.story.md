The spreadsheet — a virtualized grid behind a
`TableController`, an edit line with the sheet-convention replace
semantics, live formula recalc that refuses a cycle by name
(`#CYCLE`), a menu bar, fills, undo and column formats.
`ctrl+o`/`ctrl+s` are the native document verbs: a crash-safe
`.sheet` workbook (ADR 0063) round-trips raw formula and literal
bytes, column formats, view and used range, while corrupt or
future containers refuse whole by name. CSV stays an explicit
projection — `ctrl+i` imports it and `ctrl+e` exports displayed
values through the shared FilePicker — and `ctrl+c`/`ctrl+v`
move marked ranges as RFC 4180 CSV on the `text/csv` clipboard
lane, refusing honestly over the kernel's bound. `go-sheet.spec`
drives the grid by injected keystrokes; the tile is
[ICONSHT](https://github.com/drawmeanelephant/VirelaiOS/blob/main/image/art/icons/iconsht.qoi).
