#!/usr/bin/env python3
"""Пересобирает SVG-спрайт иконок Material Symbols Rounded внутри app/index.html.

Спрайт лежит в index.html между комментариями <!-- icons:start … --> и <!-- icons:end -->.
Каждая иконка — <symbol id="i-ИМЯ">. В разметке иконка вставляется так:
    <svg class="ic"><use href="#i-search"/></svg>
а в JS — функцией ic('search').

Иконки берутся из npm-пакета @material-symbols/svg-400 (стиль rounded, вес 400).
Пакет скачивается один раз в tools/.cache/ (нужен npm).

Примеры:
    python3 tools/build_sprite.py --list               # какие иконки сейчас в спрайте
    python3 tools/build_sprite.py --add mood bolt      # добавить иконки
    python3 tools/build_sprite.py --remove key         # убрать иконку
    python3 tools/build_sprite.py                      # пересобрать текущий набор

Имена — как на https://fonts.google.com/icons (snake_case). Заполненный вариант — с суффиксом
-fill, например mic-fill.
"""
import argparse
import re
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INDEX = ROOT / 'app' / 'index.html'
CACHE = ROOT / 'tools' / '.cache' / 'material-symbols'
PKG = '@material-symbols/svg-400'
START = re.compile(r'<!-- icons:start[^>]*-->\n')
END = '\n<!-- icons:end -->'


def symbols_dir() -> Path:
    rounded = CACHE / 'package' / 'rounded'
    if rounded.is_dir():
        return rounded
    CACHE.mkdir(parents=True, exist_ok=True)
    print(f'Скачиваю {PKG} в {CACHE} …', file=sys.stderr)
    r = subprocess.run(['npm', 'pack', PKG, '--pack-destination', str(CACHE)], capture_output=True, text=True)
    if r.returncode:
        sys.exit(r.stderr[-2000:])
    tgz = sorted(CACHE.glob('*.tgz'))[-1]
    with tarfile.open(tgz) as t:
        t.extractall(CACHE, filter='data')
    tgz.unlink()
    return rounded


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--add', nargs='*', default=[], metavar='ИМЯ')
    ap.add_argument('--remove', nargs='*', default=[], metavar='ИМЯ')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args()

    html = INDEX.read_text(encoding='utf-8')
    m = START.search(html)
    j = html.find(END)
    if not m or j < 0:
        sys.exit('В app/index.html не найдены маркеры <!-- icons:start --> / <!-- icons:end -->')
    names = re.findall(r'<symbol id="i-([^"]+)"', html[m.end():j])
    if a.list:
        print('\n'.join(names))
        return
    for n in a.add:
        if n not in names:
            names.append(n)
    names = [n for n in names if n not in a.remove]

    src = symbols_dir()
    parts = []
    for n in names:
        f = src / f'{n}.svg'
        if not f.exists():
            sys.exit(f'Нет иконки «{n}» в {PKG} (стиль rounded). Проверьте имя на fonts.google.com/icons.')
        paths = re.findall(r'<path d="([^"]+)"', f.read_text())
        parts.append(f'<symbol id="i-{n}" viewBox="0 -960 960 960">' + ''.join(f'<path d="{p}"/>' for p in paths) + '</symbol>')
    sprite = '<svg xmlns="http://www.w3.org/2000/svg" style="display:none">' + ''.join(parts) + '</svg>'
    INDEX.write_text(html[:m.end()] + sprite + html[j:], encoding='utf-8')

    used = set(re.findall(r'#i-([a-z0-9_\-]+)', html)) | set(re.findall(r"ic\('([a-z0-9_\-]+)'", html))
    missing = sorted(u for u in used if u not in names)
    print(f'Готово: {len(names)} иконок в спрайте.')
    if missing:
        print('Внимание: в коде используются иконки, которых нет в спрайте:', ', '.join(missing))


if __name__ == '__main__':
    main()
