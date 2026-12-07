#!/usr/bin/env python3
"""Rebuild the Material Symbols Rounded SVG sprite inside app/index.html.

The sprite lives between <!-- icons:start … --> and <!-- icons:end -->. Each icon is <symbol id="i-NAME">.
Use it in markup as <svg class="ic"><use href="#i-search"/></svg> and in JS as ic('search').

Icons come from the npm package @material-symbols/svg-400 (rounded style, weight 400),
downloaded once into tools/.cache/ (needs npm).

Examples:
    python3 tools/build_sprite.py --list               # icons currently in the sprite
    python3 tools/build_sprite.py --add mood bolt      # add icons
    python3 tools/build_sprite.py --remove key         # remove an icon
    python3 tools/build_sprite.py                      # rebuild the current set

Names as on https://fonts.google.com/icons (snake_case). Filled variant: suffix -fill, e.g. mic-fill.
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
    print(f'Downloading {PKG} into {CACHE} …', file=sys.stderr)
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
    ap.add_argument('--add', nargs='*', default=[], metavar='NAME')
    ap.add_argument('--remove', nargs='*', default=[], metavar='NAME')
    ap.add_argument('--list', action='store_true')
    a = ap.parse_args()

    html = INDEX.read_text(encoding='utf-8')
    m = START.search(html)
    j = html.find(END)
    if not m or j < 0:
        sys.exit('Markers <!-- icons:start --> / <!-- icons:end --> not found in app/index.html')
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
            sys.exit(f'No icon "{n}" in {PKG} (rounded). Check the name on fonts.google.com/icons.')
        paths = re.findall(r'<path d="([^"]+)"', f.read_text())
        parts.append(f'<symbol id="i-{n}" viewBox="0 -960 960 960">' + ''.join(f'<path d="{p}"/>' for p in paths) + '</symbol>')
    sprite = '<svg xmlns="http://www.w3.org/2000/svg" style="display:none">' + ''.join(parts) + '</svg>'
    INDEX.write_text(html[:m.end()] + sprite + html[j:], encoding='utf-8')

    used = set(re.findall(r'#i-([a-z0-9_\-]+)', html)) | set(re.findall(r"ic\('([a-z0-9_\-]+)'", html))
    missing = sorted(u for u in used if u not in names)
    print(f'Done: {len(names)} icons in the sprite.')
    if missing:
        print('Warning: the code uses icons missing from the sprite:', ', '.join(missing))


if __name__ == '__main__':
    main()
