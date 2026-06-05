#!/usr/bin/env python3
"""Rekursives Hinzufügen eines Frontmatters zu Obsidian-Markdown-Dateien.

Verwendet entweder ein führendes YYYYMMDD im Dateinamen oder das
Dateisystem-Erstellungsdatum für das Feld `created`.
"""
import argparse
import sys
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Optional


DATE_RE = re.compile(r"^(?P<date>\d{8})")


def has_frontmatter(path: Path) -> bool:
    try:
        with path.open("r", encoding="utf-8") as f:
            # Suche nach dem ersten nicht-leeren Eintrag
            for _ in range(100):
                line = f.readline()
                if line == "":
                    return False
                if line.strip() == "":
                    continue
                return line.strip() == "---"
    except Exception:
        return False


def date_from_filename(path: Path) -> Optional[datetime]:
    m = DATE_RE.match(path.name)
    if not m:
        return None
    s = m.group("date")
    try:
        return datetime.strptime(s, "%Y%m%d")
    except ValueError:
        return None


def date_from_fs(path: Path) -> datetime:
    # Verwende getctime; falls nicht verfügbar oder 0, verwende mtime
    try:
        ts = path.stat().st_ctime
    except Exception:
        ts = path.stat().st_mtime
    return datetime.fromtimestamp(ts)


def build_frontmatter(created_date: datetime) -> str:
    created = created_date.date().isoformat()
    fm = ["---", "tags:", "  - ", f"created: {created}", "reviewed:", "---", ""]
    return "\n".join(fm)


def process_file(path: Path, dry_run: bool = False) -> bool:
    if has_frontmatter(path):
        return False

    created_dt = date_from_filename(path) or date_from_fs(path)
    front = build_frontmatter(created_dt)

    try:
        text = path.read_text(encoding="utf-8")
    except Exception:
        text = path.read_text(encoding="utf-8", errors="replace")

    new_text = front + text

    if dry_run:
        print(f"[DRY-RUN] Would update: {path}")
        return True

    path.write_text(new_text, encoding="utf-8")
    print(f"Updated: {path}")
    return True


def should_process(path: Path) -> bool:
    if not path.is_file():
        return False
    return path.suffix.lower() in (".md", ".markdown")


def should_exclude(dirpath: Path, root: Path, excludes: set) -> bool:
    """Prüft, ob `dirpath` anhand von `excludes` übersprungen werden soll.

    `excludes` kann Verzeichnisnamen, relative Pfade (vom `root`) oder absolute Pfade enthalten.
    """
    try:
        # Normiere
        p = dirpath.resolve()
    except Exception:
        p = dirpath

    # Absolute compare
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

    # Relative path from root
    try:
        rel = os.path.normpath(os.path.relpath(str(p), str(root)))
    except Exception:
        rel = str(p)

    for ex in excludes:
        if ex == dirpath.name:
            return True
        if ex == rel:
            return True
        # allow matches like 'sub/dir' vs './sub/dir'
        if ex == f"./{rel}" or ex == f"/{rel}":
            return True

    return False


def main() -> None:
    ap = argparse.ArgumentParser(description="Fügt Frontmatter zu Obsidian-Markdown-Dateien hinzu.", add_help=False)
    # Wenn das Skript ohne weitere Argumente aufgerufen wird, zeige Hilfe
    if len(sys.argv) == 1:
        ap.print_help()
        return
    ap.add_argument("root", nargs="?", default=".", help="Wurzelverzeichnis zum Durchsuchen")
    ap.add_argument("--dry-run", action="store_true", help="Nur anzeigen, welche Dateien geändert würden")
    ap.add_argument("--exclude", "-e", action="append", help="Verzeichnisse ausschließen (Name, relativer Pfad vom Root oder absolut). Kann mehrfach verwendet oder kommagetrennt sein.")
    # Neue Flags für erweiterte Beispiele: --hellp, -? und -h
    ap.add_argument("--hellp", "-?", "-h", action="store_true", dest="help_examples", help="Zeige erweiterte Hilfe mit Beispielen und beende")
    # Behalte eine kurze Standard-Hilfe über --help
    ap.add_argument("--help", action="store_true", help="Zeige diese kurze Hilfe und beende")
    args = ap.parse_args()

    if getattr(args, "help", False):
        ap.print_help()
        return

    if getattr(args, "help_examples", False):
        print("Erweiterte Hilfe für add_frontmatter.py:\n")
        print("Usage:\n  python3 add_frontmatter.py /pfad/zum/vault [--dry-run] [-e exclude1,exclude2]")
        print("\nBeispiele:")
        print("  python3 add_frontmatter.py ~/Git/notes --dry-run")
        print("  python3 add_frontmatter.py ~/Git/notes -e .trash -e backups,templates/sub")
        print("  python3 add_frontmatter.py ~/Git/notes -e /Users/me/Git/notes/old")
        return

    root = Path(args.root)

    # Verarbeite excludes
    excludes = set()
    if args.exclude:
        for item in args.exclude:
            # Erlaube kommagetrennte Liste in einem Argument
            parts = [p.strip() for p in str(item).split(",") if p.strip()]
            for p in parts:
                excludes.add(p)

    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        # Filtern der zu durchsuchenden Unterverzeichnisse, um Ausschlüsse zu respektieren
        # Wir ändern dirnames in-place, damit os.walk diese Verzeichnisse überspringt
        dir_full = Path(dirpath)
        filtered = []
        for d in dirnames:
            p = dir_full / d
            if should_exclude(p, root, excludes):
                print(f"Skipping directory: {p}")
            else:
                filtered.append(d)
        dirnames[:] = filtered

        for fn in filenames:
            p = Path(dirpath) / fn
            if should_process(p):
                try:
                    changed = process_file(p, dry_run=args.dry_run)
                    if changed:
                        count += 1
                except Exception as e:
                    print(f"Error processing {p}: {e}")

    print(f"Done. Files changed: {count}")


if __name__ == "__main__":
    main()
