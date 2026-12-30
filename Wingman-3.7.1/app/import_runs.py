"""Copy archived Wingman reports without modifying the source or replacing files."""
import argparse
import filecmp
import os
from pathlib import Path
import re
import shutil
import stat
import tempfile


RELEASE = Path(__file__).resolve().parent.parent
DEFAULT = RELEASE.parent / 'Wingman-3.0-Pairing' / 'run_paired'
DEST = RELEASE / 'runs' / 'previous'
STAMP = r'(?:live|preview|simulation)-[0-9]{8}-[0-9]{6}(?:-[0-9]{6})?'
NAME = re.compile(rf'activation-{STAMP}\.txt|{STAMP}'
                  r'(?:\.(?:html|txt)|(?:-(?:hold|link-hold|inputs))?\.csv)', re.I)


def linked(info):
    return (stat.S_ISLNK(info.st_mode) or
            getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def folder(path):
    info = path.lstat()
    if linked(info) or not stat.S_ISDIR(info.st_mode):
        raise ValueError(f'Choose a regular folder. Cannot use {path}')


def copy_log(src, dst):
    info = src.lstat()
    if linked(info) or not stat.S_ISREG(info.st_mode) or not info.st_size:
        return 'skipped'
    try:
        old = dst.lstat()
    except FileNotFoundError:
        pass
    else:
        if not linked(old) and stat.S_ISREG(old.st_mode) and filecmp.cmp(src, dst, shallow=False):
            return 'unchanged'
        raise FileExistsError(f'Keeping the existing entry at {dst}')

    # Publish a fully closed copy atomically and fail if a competing import won.
    with src.open('rb') as data:
        temp = tempfile.NamedTemporaryFile(dir=dst.parent, suffix='.part', delete=False)
        part = Path(temp.name)
        try:
            with temp:
                shutil.copyfileobj(data, temp, 1024 * 1024)
                temp.flush()
                os.fsync(temp.fileno())
            after = os.fstat(data.fileno())
            if (part.stat().st_size != info.st_size or info.st_mtime_ns != after.st_mtime_ns
                    or info.st_size != after.st_size):
                raise OSError('Recording changed during import. Stop Wingman and try again.')
            os.utime(part, ns=(info.st_atime_ns, info.st_mtime_ns))
            if os.name == 'nt':
                os.rename(part, dst)  # Windows rejects an existing target.
            else:
                os.link(part, dst)
        finally:
            part.unlink(missing_ok=True)
    return 'copied'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=DEFAULT)
    source = parser.parse_args().folder.absolute()
    counts = dict(copied=0, unchanged=0, skipped=0, conflicts=0, errors=0)
    print('Source', source)
    print('Destination', DEST)
    try:
        folder(source.parent)
        folder(source)
        for path in (DEST.parent, DEST):
            path.mkdir(exist_ok=True)
            folder(path)
        for src in source.iterdir():
            try:
                result = copy_log(src, DEST / src.name) if NAME.fullmatch(src.name) else 'skipped'
            except OSError as exc:
                result = 'conflicts' if isinstance(exc, FileExistsError) else 'errors'
                print(src.name, exc)
            counts[result] += 1
    except (OSError, ValueError) as exc:
        print(exc)
        counts['errors'] += 1
    print(' | '.join(f'{n} {label}' for label, n in counts.items()))
    return int(bool(counts['conflicts'] or counts['errors']))


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        raise SystemExit('Import interrupted. Run again to continue.')
