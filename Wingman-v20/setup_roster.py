"""Compile against a local copy of the game's managed assemblies. No downloads."""
import os, sys, subprocess, tempfile, shutil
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

def build(game):
    refs, six = dependencies(game)
    csc = Path(os.environ.get('WINDIR','C:/Windows'))/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'csc.exe'
    if not csc.is_file(): raise ValueError('Windows .NET Framework compiler missing: '+str(csc))
    target = game/'BepInEx'/'plugins'/'WingmanRoster'/'WingmanRoster.dll'
    if target.exists(): raise ValueError('Roster plugin already present. No changes made. To replace it, quit the game and move the previous DLL outside BepInEx first.')
    print('Game folder:',game,'\nWill create:',target)
    if input('Close SimplePlanes 2. Build and install the read-only roster plugin? [y/N] ').strip().lower()!='y':
        print('Cancelled.'); return
    with tempfile.TemporaryDirectory() as tmp:
        dll = Path(tmp)/target.name
        cmd = [str(csc),'/nologo','/target:library','/out:'+str(dll)]
        if six: cmd.append('/define:BEP6')
        cmd.extend('/reference:'+str(x) for x in refs)
        cmd.append(str(ROOT/'WingmanRoster.cs'))
        subprocess.run(cmd,check=True)
        target.parent.mkdir(parents=True,exist_ok=True)
        with dll.open('rb') as src, target.open('xb') as dst:
            shutil.copyfileobj(src,dst)
    print('Installed. Launch the game, enter a private multiplayer flight and run START_V20.cmd.')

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
