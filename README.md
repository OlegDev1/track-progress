# Mysli (Мысли) — voice mood diary

A personal PWA for Android (target device: Pixel 9 Pro XL, Android 17, Chrome). Tap the mic and talk about how you are.
While you speak, Scribe v3 Live shows the words; after you stop, Scribe v3 transcribes the recording again for the final,
more accurate text. Each note keeps its date and time and gets a 1–5 mood rating. The home screen charts the mood over weeks.

**Live site:** https://olegdev1.github.io/track-progress/

- Everything is stored on the phone only (IndexedDB). The only thing that leaves it is audio sent to `api.elevenlabs.io`.
- No build step, no dependencies: the whole app is `app/index.html`.
- UI: Material 3 Expressive (Pixel look), light and dark theme follow the system.
- **Language rule: the UI is Russian; everything else (code, comments, docs, commits) is English.**

---

## Quick start

```bash
python3 -m http.server 8000 --directory app
# open http://localhost:8000 — the mic works on localhost without HTTPS
```

The ElevenLabs API key is entered in the app (settings icon, top right). Without a key, notes are still saved and get
transcribed once a key is added.

Smoke test (main flows only, see "Testing"):

```bash
pip install playwright && python3 -m playwright install chromium   # once
python3 tools/e2e_test.py                                          # 414×921
python3 tools/e2e_test.py --width 448 --height 997                 # other Pixel 9 Pro XL display size
```

---

## Repository layout

```
track-progress/
├── app/                        ← exactly what GitHub Pages serves
│   ├── index.html              ← the whole app: CSS, markup, icon sprite, JS
│   ├── sw.js                   ← service worker: offline app shell (network first, cache fallback)
│   ├── manifest.webmanifest    ← PWA manifest
│   ├── icon-192.png            ← app icon (rounded square)
│   ├── icon-512.png            ← app icon (rounded square)
│   └── icon-maskable-512.png   ← adaptive icon for Android
├── tools/                      ← developer tools, not deployed
│   ├── e2e_test.py             ← smoke test in Chromium (Playwright), screenshots to tools/.shots/
│   ├── build_sprite.py         ← add/remove Material Symbols in the sprite inside index.html
│   ├── make_icons.py           ← draws the app icons (Pillow)
│   └── palette/                ← Material 3 color token generator (Node)
│       ├── palette.mjs
│       └── package.json
├── .github/workflows/pages.yml ← deploys app/ to GitHub Pages on push to main
├── README.md                   ← this file: how it works
├── HANDOFF.md                  ← current state, decisions, known issues, next steps
├── AGENTS.md / CLAUDE.md       ← short rules for AI agents
└── .gitignore
```

`app/index.html` is deliberately one file for now. Splitting it (e.g. `app.css`, `app.js`) is fine later if it helps —
remember to add new files to `FILES` in `sw.js`.

---

## How `app/index.html` is organized

Top to bottom:

| Part | Contents |
|---|---|
| `<style>` → `:root` | Color tokens (see "Design system"), base styles, buttons (`.btn`, `.ib`) |
| `/* top app bar */` | Title, search, date and the "День N, неделя M" chip |
| `/* mood summary card + chart */` | 7-day average, SVG chart, range segmented button (`.seg`) |
| `/* notes feed */` | Day headers and grouped notes (`.day` → `.note`), actions, wavy progress (`.wavy`), empty state |
| `/* bottom dock … */` | Live transcript card (`.live`), floating toolbar (`.toolbar`) + FAB, rating panel (`.p-rate`), snackbar |
| `/* settings bottom sheet */` | `<dialog>`, list items `.li`, fields `.tf`, switches `.switch`, word pool chips `.term` |
| `<!-- icons:start … icons:end -->` | Material Symbols SVG sprite. **Do not edit by hand** — use `tools/build_sprite.py` |
| Markup | `header.appbar`, `#keyCard`, `#trend`, `main#list`, `#dock`, `#snack`, `dialog#setDlg` |
| `<script>` | Logic in sections marked `/* ---------- name ---------- */` (below), all inside one `{ … }` block |

| Script section | Responsibility |
|---|---|
| `settings (localStorage)` | `settings` object + `saveSettings()`; keys are prefixed `mysli_` |
| `IndexedDB` | `dbAll / dbPut / dbDel / dbClear`, in-memory `notes`, `save(n)` = DB write + re-render |
| `helpers` | ru-RU date/number formatting, `dayNum()` (day N from the start date), `highlight()`, `WAVY` |
| `snackbar` | `snack(text, action, fn, ms)` — messages and "Вернуть" (undo) |
| `bottom dock` | Dock modes `setMode('compose' / 'rec' / 'rate')`, text notes `sendText()`, `afterNew()` |
| `recording` | `MediaRecorder` + `AnalyserNode` → wave on `<canvas id="wave">`; AudioWorklet PCM tap for Live; `startRec / stopRec / onRecStop / keep` |
| `live transcript` | `Live` class: single-use token → WebSocket → 16 kHz PCM chunks → partial/committed text in `#live` |
| `batch transcription` | `transcribe(n)` — POST to Scribe v3, note statuses, `park()`, `retryPending()`; word pool → `termList()` |
| `rating` | `openRate(id, fresh)`, `setRating(r)` — the "Как вы сейчас?" panel |
| `chart` | `renderTrend()` — summary + SVG: daily dots and a smoothed 7-day moving average |
| `notes feed` | `noteHTML()`, `renderList()`, audio player, click handler on `data-act` |
| `search`, `settings sheet`, `data` | Search; settings incl. word pool chips; .txt export, copy, JSON backup/restore, wipe |
| `PWA`, `start` | Install prompt, `sw.js` registration (HTTPS only), initial load and `render()` |

### Rendering

State is the `notes` array plus a few variables (`openId`, `editing`, `playingId`, `mode`, `rateId`). Any change →
`save(n)` or `renderSoon()` → next frame `render()` → `renderTrend()` + `renderList()`. HTML is built from strings;
anything user-provided goes through `esc()`. One click handler on `#list` dispatches on `data-act`
(`rate`, `play`, `retry`, `edit`, `edit-save`, `edit-cancel`, `copy`, `del`). The audio player is a single `<audio>`
re-attached into the open note's `.slot` after each render.

### Data

IndexedDB `mysli`, version 1, object store `notes`, key `id`. A note:

```js
{
  id: 'uuid',
  createdAt: 1765000000000,   // ms, recording start
  duration: 83,               // seconds, 0 for text notes
  rating: 4,                  // 1–5 or null
  text: '…',                  // transcript or typed text
  status: 'done',             // 'pending' → 'working' → 'done' | 'error'
  error: '',                  // reason shown to the user
  draft: true,                // optional: text is the Live draft, Scribe v3 has not replaced it yet
  audio: Blob | null,         // kept until the final transcript (or always if "Хранить аудио" is on)
  mime: 'audio/webm;codecs=opus',
  lang: 'rus'                 // optional, from ElevenLabs
}
```

localStorage: `mysli_settings` = `{ key, lang, terms, clean, keepAudio, start, range, live }` (`terms` is the word pool as a
comma-separated string); `mysli_draft` = unfinished typed note.

**Do not change the stored format without a migration** — the user's phone has real data. JSON backup:
`{ app: 'mysli', version: 1, exportedAt, notes: [...] }` without audio and without `draft`.

### Voice note lifecycle

1. FAB → `startRec()`: mic, `MediaRecorder` (webm/opus, else mp4), wave, timer, wake lock, dock in `rec` mode.
   If "Текст во время записи" is on and there is a key and network, `setupAudio()` also starts `Live`.
2. ✓ → `onRecStop()` → `keep()`: the note is saved immediately (`pending`, with audio), the rating panel opens.
   With Live: the note shows the live text as a draft (`working`, "Уточняю текст"), `Live.finish()` sends the final commit.
   ✕ → the recording is discarded, with 6 s to undo from the snackbar.
3. `transcribe()` → Scribe v3. Success: final text replaces the draft, `draft` removed, audio dropped unless kept.
   Failure: with a draft → note stays `done` with the draft text and the reason ("Текст не уточнён: …", action
   "Уточнить текст"); without → `pending`/`error`. Unfinished notes and drafts retry on start and on `online`.

ElevenLabs requests:

- Batch: `POST https://api.elevenlabs.io/v1/speech-to-text`, header `xi-api-key`, multipart: `model_id=scribe_v3`,
  `language_code` (unless auto), `tag_audio_events=false`, `timestamps_granularity=none`, `numbers_format=digits`,
  `no_verbatim=true` (setting "Убирать «э-э»"), `keyterms` (word pool, one field per term, ≤1000).
- Live: `POST /v1/single-use-token/realtime_scribe` (with the key) → `wss://api.elevenlabs.io/v1/speech-to-text/realtime`
  with `model_id=scribe_v3_live`, `token`, `audio_format=pcm_16000`, `commit_strategy=vad`, `language_code`,
  `no_verbatim`, `keyterms` (first 50 of the pool). Messages: `input_audio_chunk` out; `partial_transcript`,
  `committed_transcript`, errors in.
- Cost: both models are billed per audio hour; with Live on, each note is transcribed twice. A non-empty word pool
  adds a keyterm surcharge.

### Chart

Days of the range (4 weeks / 3 months / all time, min 28 days) → daily average (dots in mood colors) → 7-day moving
average (line, Catmull-Rom → Bézier, gaps after 7 empty days). The window also uses days before the range, so the line
does not start empty. With a start date set, a dashed "день 1" marker. Tapping a day scrolls the feed to it.

---

## Design system

- **Colors.** Material 3 TonalSpot scheme from seed `#4F63AE`, generated by `tools/palette` (Google's
  `material-color-utilities`). Tokens in `:root`: `--md-*` = Material roles (`--md-sc-*` = surface containers);
  `--page` / `--item` / `--bar` = page, card and floating-panel backgrounds. Light/dark via `light-dark()`.
- **Mood scale 1–5** — own colors, cold blue → warm amber: `--rN` (dot, solid fill), `--on-rN`, `--rNc` / `--on-rNc`
  (container), `--rNi` (face icon on a container). Face icons `sentiment_*` (array `FACE`).
- **Icons** — Material Symbols Rounded 400 from the sprite: `<svg class="ic"><use href="#i-name"/></svg>`, in JS `ic('name')`.
  New icon: `python3 tools/build_sprite.py --add name` (it warns about icons used in code but missing from the sprite).
- **Font** — system Roboto (Google Sans Flex has no Cyrillic). No web fonts, no CDNs: the app works offline.
- **Shapes** — cards/groups 24–28 px, inner corners in groups 4 px (Android 16+ lists), FAB 20 px (circle while
  recording), pill buttons; easing `--ease` / `--spring`.
- **Components:** `.btn` (`.filled` / `.tonal` / `.text` / `.danger`), `.ib` (48 px icon button), `.ibt` (small tonal icon
  button), `.fab`, `.toolbar`, `.live`, `.chip`, `.course`, `.seg`, `.li` / `.grp`, `.tf`, `.switch`, `.term`, `.snack`, `.wavy`, `.av`.
- Every button has a state layer (`button::after`) for hover/press, like Material.

New seed color: `cd tools/palette && npm install && npm run palette -- '#COLOR'`, replace the lines in `:root`.
App icon: edit and run `tools/make_icons.py`.

---

## PWA and offline

`sw.js` caches the app shell (`FILES`) and answers network-first, cache when offline; other origins (ElevenLabs) are not
touched. **Added a file to `app/`? Add it to `FILES` and bump `CACHE`** (`mysli-v4` → `mysli-v5`). The service worker is
registered only over HTTPS.

---

## Deploy

`.github/workflows/pages.yml` publishes `app/` to GitHub Pages on every push to `main` (or manually: Actions → Deploy to
GitHub Pages → Run workflow). Two jobs (upload, deploy) so a transient Pages failure can be fixed with
"Re-run failed jobs". Pages source is already set to GitHub Actions.

On the phone, the new version arrives on the next app launch (sometimes close and reopen once more).

---

## Testing

The user tests on the phone himself. `tools/e2e_test.py` is a smoke test of the main flows only (record with live text →
rating → final text, API error + retry, text note, undo for cancel/delete, search, chart range, export). Do not add tests
for every small change; extend it only when a main flow changes. ElevenLabs is mocked — real API calls are not tested.
