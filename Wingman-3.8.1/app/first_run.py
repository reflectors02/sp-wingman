"""Restore a missing 3.8.1 controller without adopting or modifying older releases."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from paths import APP, HOME, CONTROLLER, CONTROLS, PAIRING

REQUIRED = set((
    'altitude.py bindings.py braking.py centering.py confirm.py continuity.py '
    'flight_roster.py follower.py formation.py hold.py linkhold.py ownership.py '
    'panel.html panel.py pilot.py profiles.json recovery.py replay_template.txt '
    'report.py roster.py sport.py sport_pitch.py track.py windows_keys.py'
).split())


def populate(stage, source):
    # Older packs don't understand a 3D selection. The normal release contains
    # the installed controller. The archive is a self-contained fallback for
    # a fresh checkout where the local controller directory is ignored.
    if source is None:
        print('Installing the bundled Wingman 3.8.1 controller and 3D panel.', flush=True)
        with ZipFile(APP/'standard.zip') as archive:
            names = archive.namelist()
            if set(names) != REQUIRED or len(names) != len(REQUIRED):
                raise ValueError('Incomplete 3.8.1 archive. Extract a fresh copy of Wingman 3.8.1.')
            for name in names:
                (stage/name).write_bytes(archive.read(name))
        return
    print('Checking the supplied Wingman 3.8.1 controller in', source, flush=True)
    if not source.is_dir() or source.resolve()!=source.absolute():
        raise ValueError('Choose an existing controller directory without redirects.')
    if not all((source/name).is_file() for name in REQUIRED):
        raise ValueError('Incomplete controller. Run CHECK.cmd without an argument to use the bundled 3.8.1 files.')
    for name in REQUIRED:
        f=source/name
        if f.is_symlink() or f.resolve().parent!=source:
            raise ValueError('Cannot import a redirected file. '+str(f))
        shutil.copyfile(f, stage/name)
    if 'def from_request(' not in (stage/'formation.py').read_text(encoding='utf-8-sig'):
        raise ValueError('The supplied controller lacks 3D positions. Run CHECK.cmd alone to use the 3.8.1 files.')


def copy_preference():
    # Only the original initialization imports the previous account. Forget
    # stays forgotten, even if a legacy folder is still present after install.
    PAIRING.mkdir(exist_ok=True)
    dst=PAIRING/'mac-account.txt'
    if dst.exists() or (PAIRING/'.initialized').exists():
        return
    old=HOME.parent/'Wingman-3.0-Pairing'
    src=next((p/'mac-account.txt' for p in (old,old/old.name)
              if (p/'mac-account.txt').is_file()),None)
    if src and not src.is_symlink():
        raw=src.read_bytes().strip()
        if re.fullmatch(b'[0-9a-f]{32}',raw):
            with dst.open('xb') as fp:
                fp.write(raw+b'\n')
            print('Copied your saved Mac pairing.')
        else:
            print('The previous Mac preference is unreadable. Use Remember Mac once.')


def install(source=None):
    if source is not None:
        source=source.absolute()
    stage=Path(tempfile.mkdtemp(prefix='.setup-',dir=HOME))
    try:
        populate(stage,source)
        result=subprocess.run([sys.executable,'-E','-s','-B',str(APP/'verify.py'),str(stage)])
        if result.returncode:
            raise ValueError('Offline checks failed. The new controller was not activated. Your original files are unchanged.')
        CONTROLS.mkdir(exist_ok=True)
        if not (CONTROLS/'profiles.json').exists():
            with (CONTROLS/'profiles.json').open('xb') as dst:
                dst.write((stage/'profiles.json').read_bytes())
        copy_preference()
        if CONTROLLER.exists():
            raise ValueError('Another controller appeared during setup. Nothing was replaced.')
        stage.rename(CONTROLLER)
        (PAIRING/'.initialized').touch(exist_ok=True)
        print('Controller installed. Future launches use only the copy in Wingman.')
    finally:
        if stage.is_dir():
            shutil.rmtree(stage)
