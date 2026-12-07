# HANDOFF

Date: 7 December 2026. How the project works is in [README.md](README.md); this file is the current state,
the decisions behind it, known issues and where to start.

## User and purpose

One person, personal use. A voice diary to watch how they feel over weeks (e.g. from the start of some new routine —
hence "Считать дни от даты" and the "день 1" marker on the chart). Device: **Google Pixel 9 Pro XL, Android 17**,
Chrome, installed as a PWA. Details are spoken into the notes, so the app has no special fields — just text and a
1–5 rating. ElevenLabs: free plan for now (may top up).

**Language:** the UI is Russian; code, comments, docs and commits are English. The user writes to the agent in Russian.
**The repository is public:** no personal or medical details in code, tests, commits or docs.

## What exists now

- Bottom dock as the user asked: while recording — running voice bars, a timer, ✕ (discard, undoable) and ✓ (save);
  then "Как вы сейчас?" with five face buttons.
- **Live text + final pass:** Scribe v3 Live shows words above the dock while speaking; after ✓ the note keeps the
  live text as a draft and Scribe v3 replaces it with the final text. Setting "Текст во время записи" (on by default).
- **Word pool ("Мой словарь")** in settings: chips with add/remove, sent as `keyterms` to both models
  (first 50 to Live, up to 1000 to v3). Stored as the existing comma-separated `settings.terms`.
- Material 3 Expressive UI (Pixel / Android 16+ look), light and dark.
- Chart: daily dots + 7-day moving average, ranges 4 weeks / 3 months / all; summary vs the previous week.
- Text export starts with weekly averages from the start date.
- Search with highlight, draft of a typed note survives reloads, undo for delete and cancel, readable API errors,
  retry, haptics, empty state, app icon.
- Repo: `app/` (site) + `tools/` (smoke test, sprite, icons, palette) + GitHub Actions deploy (works, Pages enabled).

## Decisions (do not revisit without the user)

- **Material 3 Expressive.** An earlier custom minimal design was rejected as "old-fashioned". Reference: Pixel system apps.
- **Live + final v3 pass** is what the user wants (accuracy of v3, feedback of Live, own word pool). Live was once removed
  and then explicitly requested back — keep it.
- **Single file** `app/index.html` for now; splitting later is allowed if it helps.
- **System Roboto**; Google Sans Flex has no Cyrillic. No web fonts/CDNs (offline, size).
- **No wallpaper-based dynamic color** — a web page cannot read it. Fixed palette from `#4F63AE`.
- **Mood scale is not harmonized** with the palette (harmonizing made 1 and 2 the same color).
- **Audio is deleted** after the final transcript by default ("Хранить аудио" off).

## Verified / not verified

- `tools/e2e_test.py` passes at 414×921 and 448×997 (headless Chrome, light + dark) with a fake mic and mocked
  ElevenLabs (HTTP + WebSocket).
- **Not verified on the real phone and not against the real ElevenLabs API.** The batch request is unchanged from the
  user's original working version; the Live protocol follows the ElevenLabs docs but has never hit the real service.
- Pixel 9 Pro XL CSS viewport is reported as 414×921 (DPR 3.25) or 448×997 (DPR 3.0); it also depends on the
  "Display size" setting, so both are tested.

## Known issues / ideas (the user plans to fix things next session — ask what they noticed first)

1. **Live on the real API is unproven**: CORS on the token endpoint, `keyterms` as repeated query params,
   `commit_strategy=vad` + a final `commit:true`. If Live fails, the UI says so and v3 still runs — check DevTools.
2. **`timestamps_granularity=none`**: the docs list only `word`/`character` for single-channel. If v3 returns 422, drop it.
3. **Long recording when leaving the app**: wake lock keeps the screen on, but if Chrome discards the tab the recording
   in memory is lost. Idea: persist `MediaRecorder` chunks to IndexedDB while recording and recover on start.
4. Android **back gesture** does not close the rating panel, search or settings (no `history` integration).
5. The rating panel covers the bottom of the feed without a scrim; after a new note the page scrolls to the top.
6. Chart on "Всё время" gets thin tap targets; no touch tooltip (only `<title>`).
7. The whole feed renders at once — fine for hundreds of notes, consider paging for thousands.
8. No reminders (a serverless PWA has no reliable scheduled notifications).
9. Earlier installs from another path on `olegdev1.github.io` share the same IndexedDB (same origin), but the home-screen
   icon must be reinstalled from the new URL.

## Deploy state

- `.github/workflows/pages.yml` publishes `app/` on push to `main`; Pages source is GitHub Actions; deploys succeed.
- From a cloud agent session the Pages settings API is blocked by the proxy, the Actions API works (runs, logs, re-runs).
- Site: https://olegdev1.github.io/track-progress/

## Checklist for the next change

1. `python3 -m http.server 8000 --directory app`, check in DevTools device mode (width 414 or 448).
2. Icons only via `python3 tools/build_sprite.py --add name`.
3. New files in `app/` → `FILES` in `sw.js`; bump `CACHE` on each release.
4. For changes to main flows: `python3 tools/e2e_test.py` (both sizes). Small UI tweaks don't need it — the user tests.
5. Don't change the IndexedDB note format without a migration.
6. Push to `main` = publish.
