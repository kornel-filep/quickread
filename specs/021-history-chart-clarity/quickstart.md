# Quickstart: History chart clarity

1. `make check` (pytest covers ledger op/bar and the history response; Vitest covers the page).
2. After deploy, open https://quickread-qa.kfilep.me → History → 30d:
   - "topic chats exact": axis about 0.6–1, "zoomed" shown, runs in even columns, circles (manual).
   - Offline charts: squares (main); production: diamonds; live judge has a dashed bar at 0.8.
   - Turn Manual off: live eval charts go away. Highlight a fourth model: the oldest pick turns grey.
   - Narrow the window to a phone width: one chart per row; a 1600 px window: four or more.
3. Bars on eval charts appear after the first main deploy (offline) and the first QA run (live) that write them.
