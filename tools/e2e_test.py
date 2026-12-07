#!/usr/bin/env python3
"""Смоук-тест приложения в настоящем Chromium/Chrome через Playwright.

Что делает:
  * поднимает локальный http-сервер для папки app/ (на localhost микрофон разрешён без HTTPS);
  * включает фейковый микрофон Chrome (гудок вместо голоса);
  * подменяет ElevenLabs: запросы к api.elevenlabs.io не уходят в сеть, ответы отдаёт тест;
  * проходит основные сценарии в светлой и тёмной теме и сохраняет скриншоты в tools/.shots/;
  * падает (код выхода 1), если сценарий сломан или в консоли страницы были ошибки.

Установка:  pip install playwright && python3 -m playwright install chromium
Запуск:     python3 tools/e2e_test.py                  # экран Pixel 9 Pro XL, 414×921
            python3 tools/e2e_test.py --width 448 --height 997
            python3 tools/e2e_test.py --chrome /usr/bin/google-chrome   # свой Chrome вместо Chromium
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
    """Тридцать дней записей с оценками, медленно растущими от ~2 к ~3,5."""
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
            # 401 от подменённого ElevenLabs тест вызывает сам — эту строку браузера не считаем ошибкой
            page.on('console', lambda m: errors.append(f'console.error: {m.text}') if m.type == 'error' and 'status of 401' not in m.text else None)
            pending = []  # запросы к ElevenLabs ждут, пока тест не ответит сам
            page.route(STT, lambda r: pending.append(r))

            def answer(status=200, body=None):
                r = pending.pop(0)
                r.fulfill(status=status, content_type='application/json', headers=CORS,
                          body=json.dumps(body if body is not None else {'text': TRANSCRIPT, 'language_code': 'rus'}, ensure_ascii=False))

            start = time.strftime('%Y-%m-%d', time.localtime(time.time() - 13 * 86400))
            page.add_init_script("if(!localStorage.getItem('mysli_settings'))localStorage.setItem('mysli_settings',"
                                 f"JSON.stringify({{key:'test-key',start:'{start}',range:'28'}}))")
            page.goto(url)
            page.wait_for_timeout(300)
            page.screenshot(path=str(SHOTS / f'{scheme}-0-empty.png'))
            check(page.locator('.empty').count() == 1, 'пустое состояние показано')

            page.evaluate(SEED_JS, seed_notes())
            page.reload()
            page.wait_for_timeout(500)
            page.screenshot(path=str(SHOTS / f'{scheme}-1-home.png'))
            check(page.locator('.note').count() > 20, 'лента с тестовыми записями отрисована')
            check(page.locator('#chart circle').count() > 10 and page.locator('#chart path.ln').count() >= 1, 'график: точки и линия среднего')
            check('День 14' in page.inner_text('#sub'), 'шапка показывает «День 14» от даты старта')

            if scheme == 'dark':
                page.click('#settingsBtn')
                page.wait_for_timeout(300)
                page.screenshot(path=str(SHOTS / f'{scheme}-2-settings.png'))
                check(page.is_visible('#setDlg'), 'настройки открываются')
                page.click('#setClose')
            else:
                # запись голосом → оценка → расшифровка
                page.click('#fab')
                page.wait_for_timeout(2500)
                check(page.get_attribute('#dock', 'data-mode') == 'rec', 'запись: панель в режиме записи')
                page.screenshot(path=str(SHOTS / f'{scheme}-2-rec.png'))
                page.click('#fab')
                page.wait_for_timeout(500)
                check(page.get_attribute('#dock', 'data-mode') == 'rate', 'после ✓ открылась оценка')
                check(len(pending) == 1, 'аудио отправлено в ElevenLabs')
                check('Расшифровываю' in page.inner_text('.note >> nth=0'), 'у записи индикатор «Расшифровываю»')
                page.screenshot(path=str(SHOTS / f'{scheme}-3-rate.png'))
                page.click('#rates button[data-r="4"]')
                page.wait_for_timeout(400)
                answer()
                page.wait_for_timeout(400)
                n = page.evaluate(NEWEST_JS)
                check(n['rating'] == 4 and n['status'] == 'done' and n['text'] == TRANSCRIPT, 'запись сохранена с оценкой 4 и текстом')
                check(n['audio'] is False, 'аудио удалено после расшифровки (настройка по умолчанию)')

                # ошибка ключа → понятное сообщение → «Расшифровать» ещё раз
                page.click('#fab'); page.wait_for_timeout(1500); page.click('#fab'); page.wait_for_timeout(300)
                page.click('#rateSkip')
                answer(401, {'detail': {'message': 'invalid key'}})
                page.wait_for_timeout(400)
                check('API-ключ не подошёл' in page.inner_text('.note >> nth=0'), 'ошибка 401 показана понятным текстом')
                page.click('.note >> nth=0 >> .status')
                page.wait_for_timeout(200)
                page.click('.note >> nth=0 >> button[data-act="retry"]')
                page.wait_for_timeout(200)
                answer()
                page.wait_for_timeout(400)
                check(TRANSCRIPT in page.inner_text('.note >> nth=0'), 'повторная расшифровка сработала')

                # открытая запись с действиями (после «Расшифровать» она уже может быть раскрыта)
                if page.locator('.note >> nth=0 >> .acts').count() == 0:
                    page.click('.note >> nth=0 >> .text')
                    page.wait_for_timeout(200)
                page.screenshot(path=str(SHOTS / f'{scheme}-4-actions.png'))
                check(page.locator('.note >> nth=0 >> .acts button').count() >= 3, 'по нажатию на запись появились действия')

                # текстовая заметка
                page.fill('#compose', 'Короткая заметка текстом')
                check(page.evaluate("document.querySelector('#main').classList.contains('has-text')"), 'с текстом кнопка становится «отправить»')
                page.click('#fab'); page.wait_for_timeout(300); page.click('#rateSkip'); page.wait_for_timeout(300)
                check(page.evaluate(NEWEST_JS)['text'] == 'Короткая заметка текстом', 'текстовая заметка сохранена')

                # отмена записи и «Вернуть»
                count = page.locator('.note').count()
                page.click('#fab'); page.wait_for_timeout(2500); page.click('#recCancel'); page.wait_for_timeout(300)
                check('Вернуть' in page.inner_text('#snack'), 'после ✕ предложено «Вернуть»')
                page.click('#snackBtn'); page.wait_for_timeout(500); page.click('#rateSkip'); page.wait_for_timeout(200)
                answer(); page.wait_for_timeout(400)
                check(page.locator('.note').count() == count + 1, 'отменённая запись вернулась')

                # удаление и «Вернуть»
                count = page.locator('.note').count()
                page.click('.note >> nth=0 >> .text'); page.wait_for_timeout(200)
                page.click('.note >> nth=0 >> button[data-act="del"]'); page.wait_for_timeout(300)
                check(page.locator('.note').count() == count - 1, 'запись удалена')
                page.click('#snackBtn'); page.wait_for_timeout(300)
                check(page.locator('.note').count() == count, 'удалённая запись вернулась')

                # поиск
                page.click('#searchBtn'); page.fill('#q', 'аппетит'); page.wait_for_timeout(300)
                check(page.locator('mark').count() > 0 and page.is_hidden('#trend'), 'поиск подсвечивает совпадения и прячет график')
                page.screenshot(path=str(SHOTS / f'{scheme}-5-search.png'))
                page.click('#searchBack'); page.wait_for_timeout(200)

                # период графика и выгрузка текстом
                page.click('#range button[data-range="all"]'); page.wait_for_timeout(200)
                check(page.get_attribute('#range button[data-range="all"]', 'aria-pressed') == 'true', 'переключение периода графика')
                text = page.evaluate("""new Promise(r => { navigator.clipboard.writeText = t => { r(t); return Promise.resolve(); };
                    document.querySelector('#cpTxt').click(); })""")
                check('Средняя оценка по неделям' in text and 'неделя 2' in text, 'выгрузка текстом со сводкой по неделям')

            check(not pending, 'не осталось неотвеченных запросов к ElevenLabs')
            check(not errors, 'нет ошибок в консоли' + ('' if not errors else ': ' + '; '.join(errors[:3])))
            ctx.close()
        browser.close()


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description='Смоук-тест «Мыслей» в Chromium')
    ap.add_argument('--width', type=int, default=414)
    ap.add_argument('--height', type=int, default=921)
    ap.add_argument('--chrome', help='путь к Chrome, если не установлен Chromium от Playwright')
    run(ap.parse_args())
    print(f'\nСкриншоты: {SHOTS}')
    if failures:
        print(f'Провалено проверок: {len(failures)}')
        sys.exit(1)
    print('Все проверки прошли.')
