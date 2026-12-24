"""Seed the Webtop single-screen layout without moving custom desktop files."""
from pathlib import Path
import re
import sys

layout, desktop = map(Path, sys.argv[1:])
text = layout.read_text()
if text.count('  icons:\n') != 1:
    sys.exit(0)
before, icons = text.split('  icons:\n')
# XFCE rewrites the initial inline positions as block mappings on logout.
icons = re.sub(r'^(    "[^"\n]+":)\n      row: (\d+)\n      col: (\d+)$',
               r'\1 {row: \2, col: \3}', icons, flags=re.M)
positions = {desktop.parent: (0, 0), desktop / 'Shared': (4, 0)}
for col, apps in enumerate((['google-chrome', 'code', 'xfce4-terminal'],
                            ['claude', 'chatgpt', 'antigravity'])):
    for row, app in enumerate(apps, start=1-col):
        positions[desktop / (app+'.desktop')] = (row, col)
entries = []
for line in icons.splitlines(keepends=True):
    match = re.fullmatch(r'    "([^"]+)": \{row: (\d+), col: (\d+)\}\s*', line)
    if match and Path(match[1]) in positions:
        continue
    if match and (int(match[2]), int(match[3])) in positions.values():
        sys.exit(0)
    if line.strip() and not match:
        sys.exit(0)
    entries.append(line)
for path, (row, col) in positions.items():
    if path.exists():
        entries.append(f'    "{path}": {{row: {row}, col: {col}}}\n')
if layout.stat().st_nlink == 1:
    layout.write_text(before + '  icons:\n' + ''.join(entries))
