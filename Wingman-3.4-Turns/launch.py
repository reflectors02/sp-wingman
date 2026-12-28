"""Wingman 3.4 coordinated Sport turns and phone support, layered on the user's existing 3.0 pairing folder."""
import argparse
import inspect
import os
from pathlib import Path
import sys
import tempfile
import gateway
import tight

HERE=Path(__file__).resolve().parent

def pairing_dir(explicit=None):
    required=('run_pairing.py','pairing.html','account_roster.py')
    def works(folder):
        return all((folder/n).is_file() for n in required)
    if explicit:
        folder=Path(explicit).resolve()
        if works(folder):
            return folder
        raise ValueError('Choose the Wingman-3.0-Pairing folder that contains run_pairing.py.')
    for parent in dict.fromkeys([HERE.parent,HERE.parent.parent,Path.home()/'Desktop'/'Wingman-3080']):
        if works(parent):
            return parent
        for name in ['Wingman-3.0-Pairing','Wingman-3.0-Pairing/Wingman-3.0-Pairing']:
            if works(parent/name):
                return parent/name
    raise ValueError('Place Wingman-3.4-Turns beside Wingman-3.0-Pairing. You can also drag the pairing folder onto PREVIEW.cmd or LIVE.cmd.')

def load(pairing,base,stage):
    sys.path.insert(0,str(pairing))
    import run_pairing
    if Path(run_pairing.__file__).resolve().parent!=pairing:
        raise ValueError('The selected pairing folder was not loaded.')
    base=run_pairing.discover(base)
    print('Using controller',base,flush=True)
    pilot,panel,accounts=run_pairing.load(base,stage)
    tight.install(pilot)
    inspect.signature(panel.Panel.open).bind(None,None,launch=False)
    html=(stage/'panel.html').read_text(encoding='utf8')
    badge="""<script>(()=>{const tag=document.querySelector('.brand span');
    if(tag)tag.textContent='v3.4';
    document.title='Wingman 3.4 · Coordinated Turns'})()</script>"""
    html=html.replace('</body>',badge+'\n</body>')
    original=panel.Panel
    gateway.integrate(panel,html)
    if getattr(pilot,'Panel',None) is original:
        pilot.Panel=panel.Panel
    return pilot,panel,accounts

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--pairing',type=Path)
    parser.add_argument('--base',type=Path)
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--check',action='store_true')
    args=parser.parse_args()
    if args.pairing and (args.pairing/'pilot.py').is_file() and not args.base:
        args.base,args.pairing=args.pairing,None
    pairing=pairing_dir(args.pairing)
    print('Wingman 3.4   /   Coordinated Turns')
    print('Using Steam pairing',pairing)
    with tempfile.TemporaryDirectory(prefix='wm_tight_') as tmp:
        pilot,panel,_=load(pairing,args.base,Path(tmp))
        if args.check:
            print('Sport planner, pairing and remote panel load checks passed. No flight input sent.')
            return
        if os.name!='nt':
            raise ValueError('Run this launcher on the Windows game PC.')
        print('Coordinated Turns is active in Sport. F4 toggles Classic / Sport.')
        print('Phone access starts off. Choose Connect phone on the PC panel to enable it.')
        print('LIVE. F8 pauses and F9 ends the session.' if args.live else 'PREVIEW. No game keys sent.',flush=True)
        sys.argv=['pilot.py','--roster']+(['--live'] if args.live else [])
        pilot.main()

if __name__=='__main__':
    try:
        main()
    except (AttributeError,ValueError,TypeError,ImportError,OSError,SyntaxError) as exc:
        raise SystemExit('Wingman 3.4 stopped. '+str(exc))
