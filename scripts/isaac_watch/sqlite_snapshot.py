"""Create a checked SQLite snapshot on a filesystem accessible to the operator."""
import argparse
import os
from pathlib import Path
import sqlite3
import tempfile
from contextlib import closing


def snapshot(source, destination):
    source = Path(source).resolve(strict=True)
    destination = Path(destination)
    fd, temporary = tempfile.mkstemp(dir=destination.parent)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri() + '?mode=ro', uri=True)) as src:
            with closing(sqlite3.connect(temporary)) as dst:
                src.backup(dst)
                if dst.execute('PRAGMA integrity_check').fetchall() != [('ok',)]:
                    raise RuntimeError('SQLite integrity check failed')
        with open(temporary, 'rb') as handle:
            os.fsync(handle.fileno())
        os.link(temporary, destination)  # Atomic publish, refusing overwrite.
    finally:
        os.unlink(temporary)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('destination')
    args = parser.parse_args()
    snapshot(args.source, args.destination)
