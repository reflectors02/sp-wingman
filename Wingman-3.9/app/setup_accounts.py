"""Install or remove only the Wingman Account Roster plugin. No downloads."""
import os, sys, subprocess, tempfile
from datetime import datetime
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLUGIN = 'WingmanAccountRoster'
DLL = PLUGIN + '.dll'
GUID = b'flightlab.wingman.accountroster'

def dependencies(game):
    managed = game/'SimplePlanes 2_Data'/'Managed'
    core = game/'BepInEx'/'core'
    if not (game/'SimplePlanes 2.exe').is_file() or not managed.is_dir():
        raise ValueError('Select the SimplePlanes 2 folder containing SimplePlanes 2.exe and SimplePlanes 2_Data.')
    v5 = core/'BepInEx.dll'
    v6 = core/'BepInEx.Unity.Mono.dll'
    if v5.exists() and v6.exists():
        raise ValueError('Mixed loader versions. Use one working BepInEx Mono install.')
    if not (v5.exists() or v6.exists()):
        raise ValueError('Install BepInEx 5 Windows x64 in the game folder first. Run the game once and quit.')
    refs = [v5] if v5.exists() else [core/'BepInEx.Core.dll',v6]
    refs += [managed/'UnityEngine.dll',managed/'UnityEngine.CoreModule.dll']
    if (managed/'netstandard.dll').exists(): refs.append(managed/'netstandard.dll')
    for file in refs:
        if not file.is_file(): raise ValueError('Missing game or loader dependency: '+str(file))
    return refs, v6.exists()

def compile_plugin(refs, six):
    csc = Path(os.environ.get('WINDIR','C:/Windows'))/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'csc.exe'
    if not csc.is_file(): raise ValueError('Windows .NET Framework compiler missing: '+str(csc))
    with tempfile.TemporaryDirectory() as tmp:
        dll = Path(tmp)/DLL
        cmd = [str(csc),'/nologo','/target:library','/out:'+str(dll),'/codepage:65001']
        if six: cmd.append('/define:BEP6')
        cmd.extend('/reference:'+str(x) for x in refs)
        cmd.extend((str(ROOT/(PLUGIN+'.cs')), str(ROOT/'WingmanSignals.cs')))
        subprocess.run(cmd,check=True)
        return dll.read_bytes()

@contextmanager
def stage(folder, data):
    folder.mkdir(parents=True,exist_ok=True)
    # Stage on the destination volume, without a DLL extension. Windows needs
    # the temporary file closed before the final atomic rename.
    fp = tempfile.NamedTemporaryFile(dir=folder,suffix='.tmp',delete=False)
    staged = Path(fp.name)
    try:
        with fp:
            fp.write(data)
        if staged.read_bytes()!=data:
            raise OSError('Could not verify the new file. The installed plugin was left untouched.')
        yield staged
    finally:
        staged.unlink(missing_ok=True)

def recognized(data):
    # The public plugin ID is a string in the BepInPlugin assembly attribute.
    # This check prevents accidental replacement of an unrelated file.
    return data.startswith(b'MZ') and GUID in data and PLUGIN.encode('ascii') in data


def checked_path(game, path):
    if path.resolve() != path or path.is_symlink() or game not in path.parents:
        raise ValueError('Unexpected link or redirected plugin path. Left unchanged. '+str(path))
    return path


def current(game, target):
    checked_path(game, target)
    if not target.exists():
        return None
    data = target.read_bytes()
    if not recognized(data):
        raise ValueError('Unrecognized file. Left unchanged. '+str(target))
    return data


def check_closed():
    program = Path(os.environ.get('WINDIR','C:/Windows'))/'System32'/'tasklist.exe'
    if not program.is_file():
        return
    try:
        result = subprocess.run([str(program), '/FO', 'CSV', '/NH', '/FI',
                                 'IMAGENAME eq SimplePlanes 2.exe'],
                                capture_output=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return
    if b'"simpleplanes 2.exe"' in result.stdout.lower():
        raise ValueError('Close SimplePlanes 2 and run SETUP_ACCOUNTS.cmd again.')


def build(game):
    game = game.resolve()
    if not (game/'SimplePlanes 2.exe').is_file():
        raise ValueError('Select the game folder containing SimplePlanes 2.exe.')
    plugins = game/'BepInEx'/'plugins'
    target = plugins/PLUGIN/DLL
    before = current(game, target)
    print('Wingman Account Roster setup. Your existing Wingman Roster stays in place.')
    print('Close SimplePlanes 2 before continuing.')
    print('Y  Build and install', target)
    if before is not None:
        print('R  Remove Account Roster and keep a backup outside BepInEx')
    choice = input('Choose Y, R or Enter to cancel > ' if before is not None
                   else 'Install? [y/N] ').strip().lower()
    if choice != 'y' and not (choice == 'r' and before is not None):
        print('Cancelled.')
        return
    check_closed()
    if choice == 'y':
        for other in plugins.rglob(DLL):
            if other != target:
                raise ValueError('Found another Account Roster plugin. Left unchanged. '+str(other))
        compiled = compile_plugin(*dependencies(game))
        if not recognized(compiled):
            raise ValueError('Account Roster build verification failed. Left unchanged.')
        if compiled == before:
            print('This build is already installed.')
            return
    if before is not None:
        backups = checked_path(game, game/(PLUGIN+'-backups'))
        stamp = datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        with stage(backups, before) as copy:
            backup = backups/(PLUGIN+'-'+stamp+'-'+copy.stem+'.dll.bak')
            copy.rename(backup)
        print('Backup saved at', backup)
    if choice == 'r':
        if current(game, target) != before:
            raise ValueError('Plugin changed during setup. Try again.')
        target.unlink()
        print('Account Roster removed.')
        return
    with stage(target.parent, compiled) as staged:
        if current(game, target) != before:
            raise ValueError('Plugin changed during setup. Try again.')
        os.replace(staged, target)
    print('Installed. Launch SimplePlanes 2 and run RADIO_TEST.cmd.')
    print('To remove it, close the game and choose R in SETUP_ACCOUNTS.cmd.')


if __name__ == '__main__':
    try:
        if os.name != 'nt':
            raise ValueError('This setup requires Windows.')
        default = Path(r'C:\Program Files (x86)\Steam\steamapps\common\SimplePlanes 2')
        path = sys.argv[1] if len(sys.argv) > 1 else ''
        if not path and (default/'SimplePlanes 2.exe').is_file():
            print('Game folder', default)
            path = input('Enter to accept or paste a different game folder > ').strip() or str(default)
        if not path:
            path = input('Paste the SimplePlanes 2 game folder or drag it here > ').strip()
        if not path:
            sys.exit('Cancelled.')
        game = Path(path.strip().strip('"')).resolve()
        if game.is_file():
            game = game.parent
        build(game)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit('Setup stopped. '+str(exc))
