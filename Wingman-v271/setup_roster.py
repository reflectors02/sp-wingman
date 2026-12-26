"""Build or roll back Wingman Roster against the local game. No downloads."""
import os, sys, subprocess, tempfile
from datetime import datetime
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent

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
        dll = Path(tmp)/'WingmanRoster.dll'
        cmd = [str(csc),'/nologo','/target:library','/out:'+str(dll)]
        if six: cmd.append('/define:BEP6')
        cmd.extend('/reference:'+str(x) for x in refs)
        cmd.append(str(ROOT/'WingmanRoster.cs'))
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

def install(target, backups, before, data):
    if not data.startswith(b'MZ'):
        raise ValueError('Invalid roster DLL. The installed plugin was left untouched.')
    if before == data:
        print('That roster build is already installed.')
        return
    with stage(target.parent,data) as staged:
        if before is not None:
            with stage(backups,before) as copy:
                stamp=datetime.now().strftime('WingmanRoster-%Y%m%d-%H%M%S-%f')
                backup=backups/(stamp+'-'+copy.stem+'.dll.bak')
                copy.rename(backup)
            print('Saved the previous DLL at',backup)
        if (target.read_bytes() if target.exists() else None)!=before:
            raise ValueError('The installed plugin changed during setup. Run setup again.')
        os.replace(staged,target)

def build(game):
    refs, six = dependencies(game)
    plugins = game/'BepInEx'/'plugins'
    target = plugins/'WingmanRoster'/'WingmanRoster.dll'
    for other in plugins.rglob('WingmanRoster.dll'):
        if other!=target:
            raise ValueError('Move the extra roster DLL outside BepInEx before continuing. Found '+str(other))
    backups = game/'WingmanRoster-backups'
    before = target.read_bytes() if target.exists() else None
    previous = next((p for p in sorted(backups.glob('WingmanRoster-*.dll.bak'),reverse=True)
                     if p.is_file() and p.read_bytes()!=before),None)
    print('Game folder',game)
    print('Close SimplePlanes 2 and stop Wingman before continuing.')
    print('Y  Build and install Wingman Roster 2.4 at',target)
    if before is not None:
        print('   Setup will back up the current DLL before replacing it in place.')
    if previous: print('R  Restore the earlier roster from',previous)
    choice=input('Choose Y, R or Enter to cancel > ' if previous else 'Install? [y/N] ').strip().lower()
    if choice=='r' and previous:
        install(target,backups,before,previous.read_bytes())
        print('Restored the previous roster. Relaunch the game with its matching Wingman version.')
    elif choice=='y':
        install(target,backups,before,compile_plugin(refs,six))
        print('Installed. Launch the game, join a multiplayer flight and run LIVE_V271.cmd or START_V271.cmd for preview.')
        if before is not None: print('To roll back, close the game, rerun SETUP_ROSTER.cmd and choose R.')
    else:
        print('Cancelled.')

if __name__=='__main__':
    try:
        if os.name!='nt': raise ValueError('This builder requires Windows.')
        default=Path(r'C:\Program Files (x86)\Steam\steamapps\common\SimplePlanes 2')
        if len(sys.argv)>1:path=sys.argv[1]
        elif (default/'SimplePlanes 2.exe').is_file():
            print('Game folder',default)
            path=input('Press Enter to use this folder or paste a different folder > ').strip() or str(default)
        else:path=input('Paste the SimplePlanes 2 game folder or drag it here, then Enter > ')
        game=Path(path.strip().strip('"')).resolve()
        if game.is_file(): game=game.parent
        build(game)
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        sys.exit('Setup stopped. '+str(exc))
