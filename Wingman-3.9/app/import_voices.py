"""Import existing generator output. No synthesis, reference audio or settings."""
import argparse
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
import time

from paths import HOME
from radio_clips import BAD_CLIP, EVENTS, TAKES, read_clip


def locate(folder):
    for root in (folder / 'voices' / 'Takes', folder / 'Output' / 'Takes', folder / 'Takes', folder):
        if any((root / take).is_dir() for take in TAKES):
            return root
    raise ValueError('Select Output\\Takes with A, B and C subfolders. A single exported ZIP has only one take per event.')


def install(folder, home=HOME):
    source = locate(folder.resolve())
    voices = home / 'voices'
    voices.mkdir(exist_ok=True)
    target = voices / 'Takes'
    if target.is_symlink() or (target.exists() and not target.is_dir()):
        raise ValueError('Expected a local voices\\Takes folder.')
    if source == target.resolve():
        raise ValueError('This is already the installed Takes folder.')
    # Validate the whole import before touching a working pack. Only copy
    # known filenames. Merge separate formation and combat imports in either order.
    with TemporaryDirectory(dir=voices, prefix='.import-') as td:
        stage = Path(td) / 'Takes'
        imported = 0
        for take in TAKES:
            (stage / take).mkdir(parents=True)
            for event in EVENTS:
                name = Path(take) / (event + '.wav')
                incoming = source / name
                if incoming.is_file():
                    imported += 1
                    chosen = incoming
                else:
                    chosen = target / name
                    if not chosen.is_file():
                        continue
                try:
                    if chosen.is_symlink() or chosen.parent.is_symlink():
                        raise ValueError('Choose regular WAV files.')
                    read_clip(chosen)
                    shutil.copyfile(chosen, stage / name)
                    read_clip(stage / name)
                except BAD_CLIP as error:
                    raise ValueError(f'Cannot import {name}. {error}') from error
        if not imported:
            raise ValueError('No recognized Wingman recordings. No changes made.')
        backup = None
        if target.exists():
            backup = voices / f'previous-{time.time_ns()}'
            target.rename(backup)
        try:
            stage.rename(target)
        except OSError:
            if backup is not None:
                backup.rename(target)
            raise
    return backup


def pick_folder():
    try:
        from tkinter.filedialog import askdirectory
        from tkinter import TclError
    except ImportError:
        pass
    else:
        try:
            return askdirectory(title='Select Output or Takes with the A, B, C folders', mustexist=True)
        except TclError:
            pass
    return input('Path to the generator Output or Takes folder: ').strip().strip('"')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', nargs='?')
    folder = parser.parse_args().folder or pick_folder()
    if not folder:
        print('Cancelled. No recordings changed.')
        return
    backup = install(Path(folder))
    if backup:
        print('Previous pack saved in', backup)
    root = HOME / 'voices' / 'Takes'
    total = sum((root / t / (e + '.wav')).is_file() for e in EVENTS for t in TAKES)
    print(total, 'of', len(EVENTS) * len(TAKES), 'recordings now installed in', root)
    print('Open PREVIEW.cmd, choose Radio, preview a call, then enable the radio and Save.')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError) as exc:
        sys.exit(f'Voice import stopped. {exc}')
