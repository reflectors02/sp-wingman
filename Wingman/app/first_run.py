"""One-time setup. Adopts a complete local controller or installs the included one."""
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

from paths import APP, HOME, CONTROLLER, CONTROLS, PAIRING
import convert

REQUIRED=set(('pilot.py panel.py panel.html flight_roster.py roster.py track.py '
              'hold.py linkhold.py formation.py follower.py profiles.json windows_keys.py '
              'bindings.py report.py replay_template.txt').split())
SOURCE=re.compile(r'wingman-v(30[0-9]*|291|29|28|272)(?:[-_]?(?:alpha|a|b|beta)([0-9]+))?')


def pick_source(parent):
    found=[]
    for folder in parent.glob('Wingman-v*'):
        match=SOURCE.fullmatch(folder.name.lower().replace('.',''))
        if not match or not folder.is_dir():
            continue
        number,revision=match.groups()
        rank={'272':1,'28':2,'29':3,'291':4}.get(number,5)
        # Honor the same precedence as account pairing. Refuse an incomplete
        # newer base instead of silently switching to an older flight model.
        found.append(((rank,int(number),revision is None,int(revision or 0)),folder))
    return max(found,key=lambda p:p[0])[1] if found else None


def runtime(name):
    if name in REQUIRED:
        return True
    if name.endswith('.py'):
        return (not name.endswith('_test.py') and not name.startswith(('test_','check_','setup_'))
                and name not in ('check.py','install.py','__init__.py'))
    return name.endswith(('.css','.js')) or name in ('replay.html','replay_template.html')


def populate(stage,source):
    if source:
        print('Copying your flight controller once from',source,flush=True)
        if not source.is_dir() or source.resolve()!=source.absolute():
            raise ValueError('Choose an existing controller directory, without redirects.')
        if (source/'pilot.py').is_file() and 'CONTROLLER_ROOT' in (source/'pilot.py').read_text(encoding='utf-8-sig'):
            raise ValueError('This folder is already integrated. Keep it directly inside Wingman as controller.')
        for f in source.iterdir():
            if f.is_file() and runtime(f.name):
                if f.is_symlink() or f.resolve().parent!=source:
                    raise ValueError('Cannot import a redirected file. '+str(f))
                shutil.copyfile(f,stage/f.name)
    else:
        print('Installing bundled standard controls (Left, Trail, Right).',flush=True)
        with ZipFile(APP/'standard.zip') as archive:
            for item in archive.namelist():
                if Path(item).name!=item or not runtime(item):
                    raise ValueError('Invalid standard controller archive.')
                (stage/item).write_bytes(archive.read(item))
    missing=REQUIRED-{f.name for f in stage.iterdir()}
    if missing:
        raise ValueError('Incomplete controller. Missing '+', '.join(sorted(missing))+
                         '. Drag a complete trusted controller folder onto CHECK.cmd.')
    convert.prepare(stage,stage)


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
    if source is None:
        source=pick_source(HOME.parent)
    else:
        source=source.absolute()
    if source is None and (HOME.parent.parent/'Wingman-3.0-Pairing').is_dir():
        raise ValueError('Move the Wingman folder containing CHECK.cmd directly beside your existing pairing and controller folders.')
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
