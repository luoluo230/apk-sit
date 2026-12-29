"""Restore an archive into a new directory without replacing a live data store."""
import argparse
from pathlib import Path
import sqlite3
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from config import DATA_DIR
from scripts.data_archive import restore_archive


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--destination", type=Path, default=Path(DATA_DIR))
    args = parser.parse_args(argv)
    try:
        count = restore_archive(args.archive, args.destination)
    except (OSError, ValueError, sqlite3.DatabaseError, zipfile.BadZipFile) as exc:
        print(f"恢复失败，请使用新的 --destination 目录。{exc}", file=sys.stderr)
        return 1
    print(f"已恢复 {count} 个文件至 {args.destination.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
