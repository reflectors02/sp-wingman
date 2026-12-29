"""Run one fixed, local controller. No version searches or source rewrites."""
import argparse
import inspect
import os
from pathlib import Path
import sys
import gateway
import tight
from paths import APP, HOME, CONTROLLER, RUNS, PAIRING


def upgrade_labels(pilot):
    """Use the current app label when an existing controller writes a new report."""
    # 3.5 embedded the release in the console, text reports and replay template.
    # Adapt only the output of this process. Leave controller and past flights intact.
    def label(text):
        return text.replace('Wingman 3.5 ', 'Wingman 3.6 ').replace('WINGMAN / 3.5<','WINGMAN / 3.6<')

    class ReportPath(type(Path())):
        def write_text(self,data,*args,**kwargs):
            return super().write_text(label(data),*args,**kwargs)

    class Session(pilot.Session):
        def save(self,folder,**kwargs):
            return super().save(ReportPath(folder),**kwargs)

    def output(*items,**kwargs):
        print(*(label(x) if isinstance(x,str) and x.startswith('Wingman 3.5 ') else x
                for x in items),**kwargs)

    pilot.Session=Session
    pilot.print=output


def load(root):
    root=root.resolve()
    if root.parent!=HOME or root==APP:
        raise ValueError('Expected a controller inside the Wingman folder.')
    sys.path.insert(1,str(root))
    import pilot,panel,account_roster
    from flight_roster import FlightRoster
    if any(Path(m.__file__).resolve().parent!=root for m in (pilot,panel)):
        raise ValueError('Unexpected controller location. Run CHECK.cmd from Wingman.')
    if not all(hasattr(FlightRoster,n) for n in ('unpack','feed','verifies','clear_leader','snapshot','choose')):
        raise ValueError('This controller cannot read the account roster.')
    inspect.signature(FlightRoster).bind(None)
    inspect.signature(FlightRoster.feed).bind(None,True,b'',None,0.)
    inspect.signature(pilot.Session.lost_leader).bind(None,'',0.)
    inspect.signature(panel.Panel.open).bind(None,None,launch=False)
    if pilot.CONTROLLER_ROOT!=root:
        raise ValueError('The controller is using the wrong path.')
    if 'Wingman 3.5 ' in (root/'pilot.py').read_text(encoding='utf-8-sig'):
        upgrade_labels(pilot)
    tight.install(pilot)
    html=(root/'panel.html').read_text(encoding='utf8')
    badge="""<script>(()=>{const tag=document.querySelector('.brand span');
    if(tag)tag.textContent='v3.6';
    document.title='Wingman 3.6 · Formation'})()</script>"""
    html=html.replace('</body>',badge+'\n</body>')
    original=panel.Panel
    gateway.integrate(panel,html)
    if getattr(pilot,'Panel',None) is original:
        pilot.Panel=panel.Panel
    return pilot,panel,account_roster


def check(root):
    if not __debug__:
        raise ValueError('Enable Python assertions for the offline checks.')
    pilot,panel,accounts=load(root)
    import check_tight,check_remote,check_pairing
    check_tight.run(pilot)
    check_remote.test_adapters()
    check_remote.check(root,pilot,panel,accounts)
    check_pairing.exercise(pilot,panel,accounts)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('mode',choices=['check','preview','live'])
    parser.add_argument('source',nargs='?',type=Path)
    args=parser.parse_args()
    print('Wingman 3.6   /   SimplePlanes 2',flush=True)
    if args.source and args.mode!='check':
        raise ValueError('Only CHECK.cmd accepts an import folder on first use.')
    if not CONTROLLER.exists():
        from first_run import install
        install(args.source)
    elif args.source:
        raise ValueError('A controller is already installed here. No files were replaced.')
    elif args.mode=='check':
        check(CONTROLLER)
    PAIRING.mkdir(exist_ok=True)
    RUNS.mkdir(exist_ok=True)
    # Check that saving will work before a live flight, with no leftover files.
    from tempfile import TemporaryFile
    with TemporaryFile(dir=RUNS) as probe:
        probe.write(b'wingman')
    print('Controller',CONTROLLER)
    print('Pairing   ',PAIRING)
    print('Flight logs',RUNS,flush=True)
    if args.mode=='check':
        print('Wingman 3.6 checks passed. No game keys sent.')
        return
    if os.name!='nt':
        raise ValueError('Run the game connection on Windows.')
    pilot,_,_=load(CONTROLLER)
    print('Phone access starts off. Choose Connect phone on the PC panel to enable it.')
    print('LIVE. F8 pauses and F9 ends the session.' if args.mode=='live' else 'PREVIEW. No game keys sent.',flush=True)
    sys.argv=['pilot.py','--roster']+(['--live'] if args.mode=='live' else [])
    pilot.main()


if __name__=='__main__':
    try:
        main()
    except (AttributeError,ValueError,TypeError,ImportError,OSError,SyntaxError) as exc:
        raise SystemExit('Wingman 3.6 stopped. '+str(exc))
