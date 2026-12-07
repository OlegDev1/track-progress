# Rules for AI agents

Read [README.md](README.md) (how the project works) and [HANDOFF.md](HANDOFF.md) (state, decisions, known issues) first.

- **Language: UI text is Russian. Everything else — code, comments, docs, commit messages — is English.**
  The user writes in Russian; reply to them in Russian.
- The app is `app/index.html`, no build step and no dependencies. Splitting into a few files later is OK;
  don't add frameworks, bundlers, CDNs or web fonts.
- Style: Material 3 Expressive for Pixel (Android 17). Colors only via `:root` tokens; icons only via the sprite
  (`python3 tools/build_sprite.py --add name`), never edit between `icons:start` and `icons:end` by hand.
- Transcription: Scribe v3 Live while recording + a final Scribe v3 pass, with the user's word pool as keyterms. Keep both.
- Don't change the IndexedDB note format (`mysli` v1, store `notes`) or the backup format without a migration.
- Public repository: no personal or medical details anywhere.
- New file in `app/` → add it to `FILES` in `app/sw.js`; bump `CACHE` on each release.
- Push to `main` publishes the site.

## Token budget

- Spend fewer tokens on re-checking things and on continuous testing. The user tests on the phone himself.
- Don't write tests for every small thing. Only cover main flows, and only when needed: extend `tools/e2e_test.py`
  when a main flow changes; skip the run for small UI or copy tweaks.
- Don't re-read files you just wrote or re-verify what a tool already confirmed.
