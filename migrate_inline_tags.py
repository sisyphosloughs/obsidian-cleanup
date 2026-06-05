#!/usr/bin/env python3
"""Verschiebt Inline-Tags vom Fuß einer Obsidian-Markdown-Datei in den Frontmatter-Block.

Inline-Tags (`#linux #shell`) werden in den letzten drei Zeilen des Bodytexts
gesucht, aus dem Body entfernt und in der `tags:`-Sektion des Frontmatters ergänzt.
"""
import argparse
import sys
import os
import re
from pathlib import Path


INLINE_TAG_RE = re.compile(r'^#[a-zA-Z0-9][a-zA-Z0-9_/\-]*$')


def is_tag_token(token: str) -> bool:
    return bool(INLINE_TAG_RE.match(token))


def is_tag_line(line: str) -> bool:
    tokens = line.split()
    return bool(tokens) and all(is_tag_token(t) for t in tokens)


def tags_from_line(line: str) -> list:
    return [t[1:] for t in line.split()]


def split_frontmatter(text: str):
    """Teilt Text in (frontmatter, body). Gibt (None, text) zurück wenn kein Frontmatter."""
    if not text.startswith('---'):
        return None, text
    rest = text[3:]
    if rest and rest[0] not in ('\n', '\r'):
        return None, text
    idx = rest.find('\n---')
    if idx == -1:
        return None, text
    fm = text[:3 + idx + 4]
    body = text[3 + idx + 4:]
    if body.startswith('\n'):
        body = body[1:]
    return fm, body


def extract_inline_tags(body: str):
    """Sucht Tag-Zeilen in den letzten 3 Zeilen des Body.

    Gibt (tags_liste, neuer_body) zurück.
    """
    lines = body.split('\n')
    tags = []
    to_remove = set()

    check_from = max(0, len(lines) - 3)
    for i in range(check_from, len(lines)):
        if is_tag_line(lines[i]):
            tags.extend(tags_from_line(lines[i]))
            to_remove.add(i)

    if not tags:
        return [], body

    new_lines = [l for i, l in enumerate(lines) if i not in to_remove]
    while new_lines and not new_lines[-1].strip():
        new_lines.pop()
    new_body = '\n'.join(new_lines) + '\n'
    return tags, new_body


def update_frontmatter_tags(fm: str, new_tags: list) -> str:
    """Fügt new_tags (vorangestellt) in den tags:-Block des Frontmatters ein."""
    lines = fm.split('\n')

    tags_start = None
    for i, line in enumerate(lines):
        if re.match(r'^tags:\s*$', line):
            tags_start = i
            break

    if tags_start is None:
        # Kein tags:-Block vorhanden → nach der öffnenden --- einfügen
        new_block = ['tags:'] + [f'  - {t}' for t in new_tags]
        lines = [lines[0]] + new_block + lines[1:]
        return '\n'.join(lines)

    # Bestehende Tag-Zeilen einlesen
    tag_line_end = tags_start + 1
    existing_tags = []
    while tag_line_end < len(lines):
        m = re.match(r'^  - (.*)$', lines[tag_line_end])
        if m:
            val = m.group(1).strip()
            if val:
                existing_tags.append(val)
            tag_line_end += 1
        else:
            break

    # Merge: neue Tags voran, dann bestehende; Duplikate entfernen
    seen: set = set()
    merged = []
    for t in new_tags + existing_tags:
        key = t.lower()
        if key not in seen:
            seen.add(key)
            merged.append(t)

    new_tag_lines = [f'  - {t}' for t in merged]
    lines = lines[:tags_start + 1] + new_tag_lines + lines[tag_line_end:]
    return '\n'.join(lines)


def process_file(path: Path, dry_run: bool = False) -> bool:
    try:
        text = path.read_text(encoding='utf-8')
    except Exception:
        text = path.read_text(encoding='utf-8', errors='replace')

    fm, body = split_frontmatter(text)
    if fm is None:
        return False

    tags, new_body = extract_inline_tags(body)
    if not tags:
        return False

    new_fm = update_frontmatter_tags(fm, tags)
    new_text = new_fm + '\n' + new_body

    if dry_run:
        print(f'[DRY-RUN] Would update: {path}  (tags: {", ".join(tags)})')
        return True

    path.write_text(new_text, encoding='utf-8')
    print(f'Updated: {path}  (tags: {", ".join(tags)})')
    return True


def should_process(path: Path) -> bool:
    if not path.is_file():
        return False
    return path.suffix.lower() in ('.md', '.markdown')


def should_exclude(dirpath: Path, root: Path, excludes: set) -> bool:
    try:
        p = dirpath.resolve()
    except Exception:
        p = dirpath

    for ex in excludes:
        if not ex:
            continue
        try:
            ex_path = Path(ex)
            if ex_path.is_absolute():
                try:
                    if ex_path.resolve() == p:
                        return True
                except Exception:
                    pass
        except Exception:
            pass

    try:
        rel = os.path.normpath(os.path.relpath(str(p), str(root)))
    except Exception:
        rel = str(p)

    for ex in excludes:
        if ex == dirpath.name:
            return True
        if ex == rel:
            return True
        if ex == f'./{rel}' or ex == f'/{rel}':
            return True

    return False


def main() -> None:
    ap = argparse.ArgumentParser(
        description='Verschiebt Inline-Tags vom Fuß einer Obsidian-Datei in den Frontmatter.',
        add_help=False,
    )
    if len(sys.argv) == 1:
        ap.print_help()
        return
    ap.add_argument('root', nargs='?', default='.', help='Wurzelverzeichnis oder einzelne Datei')
    ap.add_argument('--dry-run', action='store_true', help='Nur anzeigen, welche Dateien geändert würden')
    ap.add_argument('--exclude', '-e', action='append',
                    help='Verzeichnisse ausschließen (Name, rel. Pfad oder absolut). Kommagetrennt möglich.')
    ap.add_argument('--hellp', '-?', '-h', action='store_true', dest='help_examples',
                    help='Zeige erweiterte Hilfe mit Beispielen und beende')
    ap.add_argument('--help', action='store_true', help='Zeige diese kurze Hilfe und beende')
    args = ap.parse_args()

    if getattr(args, 'help', False):
        ap.print_help()
        return

    if getattr(args, 'help_examples', False):
        print('Erweiterte Hilfe für migrate_inline_tags.py:\n')
        print('Usage:\n  python3 migrate_inline_tags.py /pfad/zum/vault [--dry-run] [-e exclude1,exclude2]')
        print('\nBeispiele:')
        print('  python3 migrate_inline_tags.py ~/Git/notes --dry-run')
        print('  python3 migrate_inline_tags.py ~/Git/notes -e .trash -e backups,templates/sub')
        print('  python3 migrate_inline_tags.py ~/Git/notes -e /Users/me/Git/notes/old')
        print('  python3 migrate_inline_tags.py note.md --dry-run')
        return

    root = Path(args.root)

    excludes: set = set()
    if args.exclude:
        for item in args.exclude:
            parts = [p.strip() for p in str(item).split(',') if p.strip()]
            for p in parts:
                excludes.add(p)

    count = 0

    # Einzelne Datei
    if root.is_file():
        if should_process(root):
            try:
                if process_file(root, dry_run=args.dry_run):
                    count += 1
            except Exception as e:
                print(f'Error processing {root}: {e}')
        print(f'Done. Files changed: {count}')
        return

    # Rekursiv über Verzeichnis
    for dirpath, dirnames, filenames in os.walk(root):
        dir_full = Path(dirpath)
        filtered = []
        for d in dirnames:
            p = dir_full / d
            if should_exclude(p, root, excludes):
                print(f'Skipping directory: {p}')
            else:
                filtered.append(d)
        dirnames[:] = filtered

        for fn in filenames:
            p = Path(dirpath) / fn
            if should_process(p):
                try:
                    if process_file(p, dry_run=args.dry_run):
                        count += 1
                except Exception as e:
                    print(f'Error processing {p}: {e}')

    print(f'Done. Files changed: {count}')


if __name__ == '__main__':
    main()
