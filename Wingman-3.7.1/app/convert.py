"""One-time integration of the local controller and roster. No dependency on older launchers."""
import re
from pathlib import Path
ROOT=Path(__file__).resolve().parent
def sub_one(source,pattern,replace,desc):
    out,n=re.subn(pattern,replace,source,flags=re.MULTILINE)
    if n!=1:
        raise ValueError('Unable to locate '+desc+' exactly once. The original files are unchanged.')
    return out

def prepare(base,temp):
    # Integrate the roster, keep the controller's flight calculations and use local logs.
    read=lambda name:(base/name).read_text(encoding='utf-8-sig')
    pilot=read('pilot.py')
    panel=read('panel.py')
    html=read('panel.html')
    for marker in ('from flight_roster import FlightRoster','def release_leader(','def lost_leader(',
                   'def reset_aircraft(','sync.feed(', 'sync.request(', 'def main(', '--live','--roster'):
        if marker not in pilot:
            raise ValueError('Incompatible pilot.py. Missing '+marker)
    if not all(m in html for m in ('function send(', 'paintRoster(', 'id="roster"', 'state.roster')):
        raise ValueError('The installed roster panel layout is not recognized.')
    pilot=sub_one(pilot,r'^( +)session\.roster\s*=\s*FlightRoster\(kb\)\s*$',
        lambda m:m[1]+'from account_roster import AccountRoster\n'+m[1]+'session.roster=AccountRoster(kb,session)',
        'roster creation')
    pilot=pilot.replace('Roster 2.4 | same-frame controls','Account Roster 3.0 | same-frame controls')
    pilot=pilot.replace('Roster 2.4 required. Check Windows against your gauges, then Follow the Mac.',
                        'Account Roster 3.0. Verify Windows and use Remember Mac in the panel.')
    pilot=pilot.replace('Waiting for WingmanRoster. Run SETUP_ROSTER.cmd once.',
                        'Waiting for Account Roster. Close the game and run SETUP_ACCOUNTS.cmd once.')
    # The settings stay outside the release. All archive paths belong to this app.
    pilot=re.sub(r"\bROOT\b","CONTROLLER_ROOT",pilot)
    pilot=sub_one(pilot,r"self\.save\(CONTROLLER_ROOT\s*/\s*['\"]run_[A-Za-z0-9._-]+['\"]\)",
                  "self.save(CONTROLLER_ROOT.parent/'runs')",'log folder')
    pilot=re.sub(r'Wingman [0-9]+(?:\.[0-9]+)+(?: (?:Alpha|Beta) [0-9]+)?(?= / | \| )', 'Wingman 3.7.1',pilot)
    html=re.sub(r'LIVE_V[0-9a-zA-Z]+\.cmd','LIVE.cmd',html)
    def command(m):
        ind=m[1]
        return (ind+'from account_roster import panel_command, BUTTONS\n'+ind+
                'if cmd in BUTTONS:item=panel_command(req)\n'+ind+'elif '+m[2])
    panel=sub_one(panel,r"""^( +)if (cmd\s*(?:==|in\s)[^\n:]+:)""",command,'formation panel commands')
    panel=panel.replace('s.roster.choose(item[1],item[2],now)',"getattr(s.roster,'choose_user',s.roster.choose)(item[1],item[2],now)")
    def dispatch(m):
        ind=m[1]
        return ind+('\n'+ind).join([
            "if isinstance(item,tuple) and item[0]=='pairing':",
            "    if hasattr(s.roster,'action'):s.roster.action(item,now)",
            "    self.due=0",
            "    continue",
            "if item in ('clear','resetPlanes') and hasattr(s.roster,'manual'):s.roster.manual()",
            "if item=='stop':"])
    panel=sub_one(panel,r"""^( +)if item\s*==\s*['"]stop['"]\s*:""",dispatch,'panel command dispatch')
    panel=panel.replace("state['phase']='Choose leader'", """state['phase']='Finding Mac' if view.get('pairing',{}).get('auto') else 'Choose leader'""")
    html=sub_one(html,r'^(\s*)paintRoster\(\);?',lambda m:m[1]+'paintRoster(); if(window.updatePairing)window.updatePairing(state);','roster display')
    html=html.replace('Roster 2.4','Account Roster 3.0').replace('SETUP_ROSTER.cmd','SETUP_ACCOUNTS.cmd')
    html=html.replace("If the Mac respawned, choose its new number.","Checking for the saved Mac or a manual choice.")
    html=html.replace("Choose a leader to rejoin.","Waiting for the saved Mac or a manual choice.")
    fragment=(ROOT/'pairing.html').read_text(encoding='utf8')
    html=sub_one(html,r'(?i:</body>)',lambda m:fragment+'\n</body>','panel end')
    for name,src in [('pilot.py',pilot),('panel.py',panel),('panel.html',html)]:
        if name.endswith('.py'):
            compile(src,name,'exec')
        (temp/name).write_text(src,encoding='utf8')


    replay=temp/'replay_template.txt'
    page=replay.read_text(encoding='utf-8-sig')
    page=re.sub(r'(Wingman |WINGMAN / )[0-9]+(?:\.[0-9]+)+(?: (?:Alpha|Beta) [0-9]+)?',
                lambda m:m[1]+'3.7.1',page)
    replay.write_text(page,encoding='utf-8')
