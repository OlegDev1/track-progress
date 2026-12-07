#!/usr/bin/env python3
"""Smoke test of the app in a real Chromium/Chrome via Playwright. Covers the main flows only.

What it does:
  * serves app/ on localhost (the microphone works there without HTTPS);
  * uses Chrome's fake microphone (a beep instead of a voice);
  * mocks ElevenLabs: the batch HTTP endpoint, the single-use token and the realtime WebSocket
    (nothing goes to the network; the test answers itself);
  * walks the main flows in light and dark theme, saves screenshots to tools/.shots/;
  * exits with 1 if a check fails or the page logged console errors.

Setup:  pip install playwright && python3 -m playwright install chromium
Run:    python3 tools/e2e_test.py                      # Pixel 9 Pro XL, 414×921
        python3 tools/e2e_test.py --width 448 --height 997
        python3 tools/e2e_test.py --chrome /usr/bin/google-chrome   # your Chrome instead of Chromium
"""
import argparse
import functools
import json
import random
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / 'app'
SHOTS = ROOT / 'tools' / '.shots'
STT = 'https://api.elevenlabs.io/v1/speech-to-text'
TOKEN = 'https://api.elevenlabs.io/v1/single-use-token/realtime_scribe'
LIVE_WS = 'wss://api.elevenlabs.io/**'
LIVE_WORDS = 'сегодня день получше утром было тяжело'.split()
CORS = {'access-control-allow-origin': '*'}
TRANSCRIPT = 'Сегодня день получше. Утром было тяжело встать, но потом разошёлся.'

failures: list[str] = []


def check(cond: bool, what: str) -> None:
    print(('  ok   ' if cond else '  FAIL ') + what)
    if not cond:
        failures.append(what)


def serve() -> str:
    class Quiet(SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass
    srv = ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(APP)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return f'http://127.0.0.1:{srv.server_address[1]}/index.html'


def seed_notes() -> list[dict]:
    """Thirty days of notes with ratings slowly rising from ~2 to ~3.5 (texts are UI-language samples)."""
    texts = ['Проснулся тяжело, к обеду стало легче.', 'Вечером накрыло, ничего не хотелось.',
             'Сегодня ровно, голова яснее.', 'Тревога с утра, потом отпустило. Аппетит так себе.',
             'Хороший день: погулял, приготовил ужин.', 'Легче начинать дела, меньше залипаю в телефон.']
    rnd = random.Random(4)
    now, day, out = int(time.time() * 1000), 86_400_000, []
    for d in range(30, 0, -1):
        if rnd.random() < 0.18:
            continue
        for k in range(rnd.choice([1, 1, 2])):
            r = max(1, min(5, round(2.0 + (30 - d) * 0.055 + rnd.uniform(-1, 1))))
            out.append({'id': f'seed-{d}-{k}', 'createdAt': now - d * day + rnd.randint(-3, 5) * 3_600_000,
                        'duration': rnd.randint(20, 240), 'rating': r, 'text': rnd.choice(texts),
                        'status': 'done', 'error': '', 'audio': None, 'mime': ''})
    return out


SEED_JS = """async (notes) => {
  const d = await new Promise((res, rej) => { const r = indexedDB.open('mysli', 1);
    r.onupgradeneeded = () => r.result.createObjectStore('notes', { keyPath: 'id' });
    r.onsuccess = () => res(r.result); r.onerror = () => rej(r.error); });
  await new Promise((res, rej) => { const t = d.transaction('notes', 'readwrite');
    notes.forEach(n => t.objectStore('notes').put(n)); t.oncomplete = res; t.onerror = rej; });
  d.close(); }"""
NEWEST_JS = """(async () => { const d = await new Promise(r => { const q = indexedDB.open('mysli', 1); q.onsuccess = () => r(q.result); });
  const all = await new Promise(r => { const g = d.transaction('notes').objectStore('notes').getAll(); g.onsuccess = () => r(g.result); });
  d.close(); const n = all.sort((a, b) => b.createdAt - a.createdAt)[0]; return n && { ...n, audio: !!n.audio }; })()"""


def run(args) -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    url = serve()
    with sync_playwright() as p:
        launch = dict(args=['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'])
        if args.chrome:
            launch['executable_path'] = args.chrome
        browser = p.chromium.launch(**launch)
        for scheme in ('light', 'dark'):
            print(f'\n[{scheme}]')
            ctx = browser.new_context(viewport={'width': args.width, 'height': args.height}, device_scale_factor=2,
                                      color_scheme=scheme, permissions=['microphone'], locale='ru-RU')
            page = ctx.new_page()
            errors: list[str] = []
            page.on('pageerror', lambda e: errors.append(f'pageerror: {e}'))
            # the test triggers the 401 itself, so Chrome's resource-error line for it is expected
            page.on('console', lambda m: errors.append(f'console.error: {m.text}') if m.type == 'error' and 'status of 401' not in m.text else None)
            pending = []  # batch requests wait until the test answers them
            page.route(STT, lambda r: pending.append(r))
            page.route(TOKEN, lambda r: r.fulfill(status=200, content_type='application/json', headers=CORS, body='{"token":"sutkn_test"}'))
            live = {'url': '', 'chunks': 0, 'commits': 0}

            def on_ws(ws):  # fake Scribe v3 Live: a word per two audio chunks, full text on commit
                live['url'] = ws.url

                def on_msg(m):
                    j = json.loads(m)
                    live['chunks'] += 1
                    if j.get('commit'):
                        live['commits'] += 1
                        ws.send(json.dumps({'message_type': 'committed_transcript', 'text': ' '.join(LIVE_WORDS)}, ensure_ascii=False))
                    elif live['chunks'] % 2 == 0:
                        ws.send(json.dumps({'message_type': 'partial_transcript', 'text': ' '.join(LIVE_WORDS[:live['chunks'] // 2])}, ensure_ascii=False))
                ws.on_message(on_msg)
            page.route_web_socket(LIVE_WS, on_ws)

            def answer(status=200, body=None):
                for _ in range(50):  # the request may still be on its way (live commit is awaited first)
                    if pending:
                        break
                    page.wait_for_timeout(100)
                r = pending.pop(0)
                r.fulfill(status=status, content_type='application/json', headers=CORS,
                          body=json.dumps(body if body is not None else {'text': TRANSCRIPT, 'language_code': 'rus'}, ensure_ascii=False))

            start = time.strftime('%Y-%m-%d', time.localtime(time.time() - 13 * 86400))
            page.add_init_script("if(!localStorage.getItem('mysli_settings'))localStorage.setItem('mysli_settings',"
                                 f"JSON.stringify({{key:'test-key',start:'{start}',range:'28',live:true,terms:'Мурка, Пиксель'}}))")
            page.goto(url)
            page.wait_for_timeout(300)
            page.screenshot(path=str(SHOTS / f'{scheme}-0-empty.png'))
            check(page.locator('.empty').count() == 1, 'empty state is shown')

            page.evaluate(SEED_JS, seed_notes())
            page.reload()
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS / f'{scheme}-1-home.png'))
            check(page.locator('.note').count() > 20, 'feed renders the seeded notes')
            check(page.locator('#chart circle').count() > 10 and page.locator('#chart path.ln').count() >= 1, 'chart has daily dots and the 7-day line')
            check('День 14' in page.inner_text('#sub'), 'header shows day 14 counted from the start date')

            if scheme == 'dark':
                page.click('#settingsBtn')
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOTS / f'{scheme}-2-settings.png'))
                check(page.is_visible('#setDlg'), 'settings sheet opens')
                page.click('#setClose')
            else:
                # voice note: live text while recording → ✓ → rating → Scribe v3 replaces the draft
                page.click('#fab')
                page.wait_for_timeout(2500)
                check(page.get_attribute('#dock', 'data-mode') == 'rec', 'dock switches to recording mode')
                check(page.is_visible('#live') and 'сегодня' in page.inner_text('#live'), 'live text appears while recording')
                check('model_id=scribe_v3_live' in live['url'] and 'keyterms=' in live['url'], 'live socket uses scribe_v3_live with the word pool')
                page.screenshot(path=str(SHOTS / f'{scheme}-2-rec.png'))
                page.click('#fab')
                page.wait_for_timeout(500)
                check(page.get_attribute('#dock', 'data-mode') == 'rate', 'rating panel opens after ✓')
                check(len(pending) == 1, 'audio sent to batch Scribe v3')
                check(live['commits'] == 1 and 'Уточняю текст' in page.inner_text('.note >> nth=0') and 'тяжело' in page.inner_text('.note >> nth=0'),
                      'note shows the live draft with a refining indicator')
                page.screenshot(path=str(SHOTS / f'{scheme}-3-rate.png'))
                page.click('#rates button[data-r="4"]')
                page.wait_for_timeout(400)
                answer()
                page.wait_for_timeout(400)
                n = page.evaluate(NEWEST_JS)
                check(n['rating'] == 4 and n['status'] == 'done' and n['text'] == TRANSCRIPT and not n.get('draft'), 'note saved with rating 4 and the final text')
                check(n['audio'] is False, 'audio dropped after transcription (default setting)')

                # bad key → readable error under the live draft → retry
                page.click('#fab'); page.wait_for_timeout(1500); page.click('#fab'); page.wait_for_timeout(300)
                page.click('#rateSkip')
                answer(401, {'detail': {'message': 'invalid key'}})
                page.wait_for_timeout(400)
                check('API-ключ не подошёл' in page.inner_text('.note >> nth=0'), '401 is shown as a readable message')
                page.click('.note >> nth=0 >> .status')
                page.wait_for_timeout(200)
                page.click('.note >> nth=0 >> button[data-act="retry"]')
                page.wait_for_timeout(200)
                answer()
                page.wait_for_timeout(400)
                check(TRANSCRIPT in page.inner_text('.note >> nth=0'), 'retry produces the final text')

                # note actions (the note may already be expanded after the retry)
                if page.locator('.note >> nth=0 >> .acts').count() == 0:
                    page.click('.note >> nth=0 >> .text')
                    page.wait_for_timeout(200)
                page.screenshot(path=str(SHOTS / f'{scheme}-4-actions.png'))
                check(page.locator('.note >> nth=0 >> .acts button').count() >= 3, 'tapping a note shows its actions')

                # text note
                page.fill('#compose', 'Короткая заметка текстом')
                check(page.evaluate("document.querySelector('#main').classList.contains('has-text')"), 'FAB turns into send when text is typed')
                page.click('#fab'); page.wait_for_timeout(300); page.click('#rateSkip'); page.wait_for_timeout(300)
                check(page.evaluate(NEWEST_JS)['text'] == 'Короткая заметка текстом', 'text note saved')

                # cancel a recording, then undo
                count = page.locator('.note').count()
                page.click('#fab'); page.wait_for_timeout(2500); page.click('#recCancel'); page.wait_for_timeout(300)
                check('Вернуть' in page.inner_text('#snack'), 'undo offered after ✕')
                page.click('#snackBtn'); page.wait_for_timeout(500); page.click('#rateSkip'); page.wait_for_timeout(200)
                answer(); page.wait_for_timeout(400)
                check(page.locator('.note').count() == count + 1, 'cancelled recording restored')

                # delete, then undo
                count = page.locator('.note').count()
                page.click('.note >> nth=0 >> .text'); page.wait_for_timeout(200)
                page.click('.note >> nth=0 >> button[data-act="del"]'); page.wait_for_timeout(300)
                check(page.locator('.note').count() == count - 1, 'note deleted')
                page.click('#snackBtn'); page.wait_for_timeout(300)
                check(page.locator('.note').count() == count, 'deleted note restored')

                # search
                page.click('#searchBtn'); page.fill('#q', 'аппетит'); page.wait_for_timeout(300)
                check(page.locator('mark').count() > 0 and page.is_hidden('#trend'), 'search highlights matches and hides the chart')
                page.screenshot(path=str(SHOTS / f'{scheme}-5-search.png'))
                page.click('#searchBack'); page.wait_for_timeout(200)

                # chart range and text export
                page.click('#range button[data-range="all"]'); page.wait_for_timeout(200)
                check(page.get_attribute('#range button[data-range="all"]', 'aria-pressed') == 'true', 'chart range switch')
                text = page.evaluate("""new Promise(r => { navigator.clipboard.writeText = t => { r(t); return Promise.resolve(); };
                    document.querySelector('#cpTxt').click(); })""")
                check('Средняя оценка по неделям' in text and 'неделя 2' in text, 'text export starts with weekly averages')

            check(not pending, 'no unanswered ElevenLabs requests left')
            check(not errors, 'no console errors' + ('' if not errors else ': ' + '; '.join(errors[:3])))
            ctx.close()
        browser.close()


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Smoke test of Mysli in Chromium')
    ap.add_argument('--width', type=int, default=414)
    ap.add_argument('--height', type=int, default=921)
    ap.add_argument('--chrome', help='path to Chrome if Playwright Chromium is not installed')
    run(ap.parse_args())
    print(f'\nScreenshots: {SHOTS}')
    if failures:
        print(f'Failed checks: {len(failures)}')
        sys.exit(1)
    print('All checks passed.')
