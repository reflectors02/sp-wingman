"""Exercise setup using fake compiler output in disposable game folders."""
import io,os,subprocess,tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import setup_roster as setup

def run():
    with tempfile.TemporaryDirectory() as tmp,redirect_stdout(io.StringIO()):
        root=Path(tmp)
        game=root/'SimplePlanes 2'
        managed=game/'SimplePlanes 2_Data'/'Managed'
        core=game/'BepInEx'/'core'
        plugins=game/'BepInEx'/'plugins'
        target=plugins/'WingmanRoster'/'WingmanRoster.dll'
        backups=game/'WingmanRoster-backups'
        csc=root/'Microsoft.NET'/'Framework64'/'v4.0.30319'/'csc.exe'
        for path in (csc,game/'SimplePlanes 2.exe',core/'BepInEx.dll',
                     managed/'UnityEngine.dll',managed/'UnityEngine.CoreModule.dll',
                     plugins/'WingmanProbe'/'WingmanProbe.dll'):
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch()
        compiler_calls=[]
        def compile_fake(cmd,check):
            assert cmd[0]==str(csc) and check
            assert cmd[-1]==str(setup.ROOT/'WingmanRoster.cs')
            compiler_calls.append(cmd)
            out=Path(next(arg[5:] for arg in cmd if arg.startswith('/out:')))
            assert out.name==target.name and game not in out.parents
            out.write_bytes(b'MZ fake build '+str(len(compiler_calls)).encode())
        def invoke(key='Y',compiler=compile_fake,fail=None):
            with patch.dict(os.environ,WINDIR=str(root)),patch('builtins.input',return_value=key), \
                 patch.object(setup.subprocess,'run',side_effect=compiler):
                try:setup.build(game)
                except Exception as exc:
                    if fail is None or not isinstance(exc,fail):raise
                else:assert fail is None,'Expected setup failure'
        invoke('')
        assert not target.exists() and not compiler_calls
        invoke()
        first=target.read_bytes()
        assert not backups.exists() and '/define:BEP6' not in compiler_calls[-1]
        invoke('n')
        invoke(compiler=subprocess.CalledProcessError(1,'fake csc'),fail=subprocess.CalledProcessError)
        assert target.read_bytes()==first and not backups.exists()
        (core/'BepInEx.dll').unlink()
        (core/'BepInEx.Core.dll').touch()
        (core/'BepInEx.Unity.Mono.dll').touch()
        invoke()
        second=target.read_bytes()
        assert '/define:BEP6' in compiler_calls[-1] and second!=first
        assert [p.read_bytes() for p in backups.glob('*.bak')]==[first]
        assert backups.parent==game and not list(plugins.rglob('*.bak'))
        csc.unlink()
        invoke('R')
        assert target.read_bytes()==first and len(compiler_calls)==2
        assert second in [p.read_bytes() for p in backups.glob('*.bak')]
        csc.touch()
        with patch.object(setup.os,'replace',side_effect=PermissionError('locked')):
            invoke(fail=PermissionError)
        assert target.read_bytes()==first and not list(target.parent.glob('*.tmp'))
        duplicate=plugins/target.name
        duplicate.write_bytes(first)
        invoke(fail=ValueError)
        assert target.read_bytes()==first and (plugins/'WingmanProbe'/'WingmanProbe.dll').read_bytes()==b''
    print('Passed simulated roster setup, V5/V6 upgrade, cancel, rollback, duplicate, compile and replacement failures.')

if __name__=='__main__':run()
