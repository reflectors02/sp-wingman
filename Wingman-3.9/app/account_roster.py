"""SP2 account-aware transport for the existing Wingman flight controller."""
import os
import re
import secrets
import tempfile
import time
from pathlib import Path
from collections import Counter
from flight_roster import FlightRoster
from roster import ROSTER, MissingLocal, LeaderLost

from paths import PAIRING
from radio_signals import Sample as RadioSample

ACCOUNT_PORT = ('127.0.0.1', 5578)
PREFERENCE = PAIRING/'mac-account.txt'
KEY = re.compile(r'[a-f0-9]{32}')
BUTTONS = ('rememberMac','useMac','forgetMac')

def panel_command(req):
    cmd=req['cmd']
    if cmd=='rememberMac':
        if (type(req.get('id')) is not int or req['id']<=0 or
            not isinstance(req.get('epoch'),str) or not KEY.fullmatch(req['epoch']) or
            not isinstance(req.get('token'),str) or not re.fullmatch('[a-f0-9]{16}',req['token'])):
            raise ValueError('Invalid Mac choice')
        return ('pairing',cmd,req['epoch'],req['id'],req['token'])
    if cmd in ('useMac','forgetMac'):
        return ('pairing',cmd)
    raise ValueError('Unknown choice')

def split_packet(data):
    """Strip only the account extension before the original frame validator."""
    if data.startswith(b'WAITR|'):
        return data, {}, {}
    f=data.split(b'|')
    if len(f)<7 or f[0]!=b'WMA1' or not f[5].isdigit() or int(f[5])>128 or len(f)!=7+18*int(f[5]):
        raise MissingLocal('Incomplete Wingman account roster')
    out=[b'WMR3',*f[1:7]]
    roles,keys={},{}
    for start in range(7,len(f),18):
        row=f[start:start+18]
        k=int(row[0])
        role=row[1].decode('ascii')
        key=row[-1].decode('ascii')
        if (k<=0 or k in roles or role not in ('local','remote','unknown')
                or (key and not KEY.fullmatch(key))):
            raise MissingLocal('Invalid aircraft identity')
        roles[k]=role
        if key:
            keys[k]=key
        if role!='local':
            row[1]=b'unknown'
            row[9:17]=[b'']*8
        out.extend(row[:17])
    return b'|'.join(out),roles,keys

class AccountRoster(FlightRoster):
    """Identity comes from the same aircraft row that supplies the position."""
    def __init__(self,kb,session,path=PREFERENCE):
        super().__init__(kb)
        self.session=session
        self.path=Path(path)
        self.saved=''
        self.warning=''
        try:
            key=self.path.read_text(encoding='ascii').strip()
            if not KEY.fullmatch(key):
                raise ValueError()
            self.saved=key
        except FileNotFoundError:
            pass
        except (OSError,ValueError):
            self.warning='Could not read mac-account.txt. Choose your Mac again.'
        self.auto=bool(self.saved)
        self.reset_evidence()
        self.message='Waiting for Account Roster. Run SETUP_ACCOUNTS.cmd with the game closed.'

    def reset_evidence(self):
        self.radio_frame=None
        self.roles={}
        self.keys={}
        self.ready_keys={}
        self.window={}
        self.observed=None
        self.local_account=''
        self.manual_key=''

    def clear(self):
        super().clear()
        self.reset_evidence()

    def clear_leader(self):
        self.radio_frame=None
        super().clear_leader()
        self.manual_key=''

    def request(self,sock):
        sock.sendto(b'WMA1-READ',ACCOUNT_PORT)

    def set_owner(self,epoch,k,now):
        # Never override which aircraft the Windows game marks primary.
        return False

    def choose(self,epoch,k,now):
        # Called also by LinkHold for temporary aircraft numbers. While auto
        # pairing, only a newly validated account in feed() can select a craft.
        if self.auto or self.roles.get(k)!='remote':
            return False
        if self.manual_key and self.keys.get(k)!=self.manual_key:
            return False
        if not super().choose(epoch,k,now):
            return False
        self.manual_key=self.keys.get(k,'')
        return True

    def choose_user(self,epoch,k,now):
        # An explicit Follow can temporarily override the saved leader.
        # A stale click cannot switch off automatic pairing.
        was_auto,old_key=self.auto,self.manual_key
        self.auto=False
        self.manual_key=''
        if self.choose(epoch,k,now):
            self.warning=''
            return True
        self.auto,self.manual_key=was_auto,old_key
        return False

    def manual(self):
        self.auto=False
        self.warning=''
        self.manual_key=''

    def _store(self,key):
        if not key:
            self.path.unlink(missing_ok=True)
            return
        tmp=None
        try:
            with tempfile.NamedTemporaryFile('w',encoding='ascii',dir=self.path.parent,delete=False) as f:
                tmp=Path(f.name)
                f.write(key+'\n')
            os.replace(tmp,self.path)
        finally:
            if tmp:
                tmp.unlink(missing_ok=True)

    def action(self,item,now):
        _,cmd,*args=item
        s=self.session
        if s.exit_requested or s.stop:
            return
        if cmd=='rememberMac':
            epoch,k,token=args
            choices=self.snapshot(now)['pairing']['candidates']
            if (s.game_paused or self.epoch!=epoch or
                not any(c['id']==k and c['token']==token for c in choices)):
                self.warning='The aircraft changed. Check the current name and try again.'
                return
            wanted=self.ready_keys[k][0]
        elif cmd=='useMac' and self.saved:
            wanted=self.saved
        elif cmd=='forgetMac':
            wanted=''
        else:
            return
        try:
            if cmd!='useMac':
                if s.releases or s.pending:
                    s.drop_tap('pairing preference')
                self._store(wanted)
        except OSError:
            self.warning='Could not update mac-account.txt. Check the folder permissions.'
            return
        old_auto=self.auto
        self.saved=wanted
        self.auto=bool(wanted)
        self.warning=''
        if old_auto or self.auto:
            self.manual_key=''
        if (old_auto or self.auto) and (self.selected is not None or s.link):
            if not self.auto or self.selected is None or self.keys.get(self.selected)!=wanted:
                s.release_leader('Mac preference changed')
        if self.auto:
            self.message='Waiting for the saved Mac account'
        if s.link and (old_auto or self.auto):
            s.link.preferred=self.selected

    def snapshot(self,now=None):
        if now is None:
            now=time.monotonic()
        v=super().snapshot(now)
        current=(self.seen is not None and 0<=now-self.seen<.30 and
                 self.local is not None and self.roles.get(self.local)=='local')
        v['ready']=bool(current and v['ready'])
        options=[]
        match=None
        for row in v['rows']:
            k=row['id']
            if not current or k not in self.ready_keys or row['speed'] is None:
                continue
            key,token=self.ready_keys[k]
            if key==self.saved:
                match=k
            options.append(dict(id=k,name=row.get('name') or 'Aircraft',suffix=key[-4:],token=token))
        if self.warning:
            status=self.warning
        elif not current:
            status='Waiting for a verified Windows aircraft.'
        elif not self.saved:
            status='Choose your Mac once. Its account will be remembered on this PC.' if options else 'Waiting for a remote player with a unique Steam ID.'
        elif not self.auto:
            status='Automatic pairing is off for this session.'
        elif match is not None and self.selected==match:
            status=f'Saved Mac matched to aircraft #{match}.'
        elif match is not None:
            status=f'Checking aircraft #{match}.'
        else:
            status='Waiting for the saved Steam account to appear on one aircraft.'
        v['pairing']=dict(saved=bool(self.saved),auto=self.auto,reason=status,match=match,
                          candidates=options,suffix=self.saved[-4:])
        if self.auto and self.selected is None:
            v['message']=status
        return v

    def _observe(self,r,roles,keys,local,now):
        """Require continuous game and receive time for a new choice."""
        tick=r['game_s']
        if self.observed is not None:
            then,game,seq,win=self.observed
            if (win!=local or not 0<now-then<=.22 or not 0<tick-game<=.22 or
                    not 0<r['seq']-seq<=6):
                self.window={}
        self.observed=(now,tick,r['seq'],local)
        counts=Counter(keys.values())
        window,ready={},{}
        for k,key in keys.items():
            if (roles[k]!='remote' or counts[key]!=1 or k not in r['planes'] or
                    r['planes'][k][3] is None or key==self.local_account):
                continue
            prev=self.window.get(k)
            if not prev or prev[0]!=key:
                prev=(key,now,tick,0,secrets.token_hex(8))
            _,start,first,n,token=prev
            window[k]=(key,start,first,n+1,token)
            if n+1>=4 and min(now-start,tick-first)>=.30:
                ready[k]=(key,token)
        self.window=window
        self.ready_keys=ready
        self.keys=keys
        self.roles=roles

    def _detach(self,now):
        s=self.session
        if s.link:
            s.link.reset_remote()
            s.link.preferred=None
        elif s.hold:
            # A newly released game axis needs a moment to settle. Preserve
            # its existing short window. Actual keyboard overrides still win.
            tails={k:min(end,now+.28) for k,end in s.input_until.items() if end>now}
            s.lost_leader('Mac aircraft changed | checking the saved account',now)
            s.input_until.update(tails)
            if s.link:
                s.link.preferred=None
        else:
            s.invalid('Checking the saved Mac account',now)
        self.selected=None
        self.pairs.clear()
        self.seen=None

    def feed(self,is_pair,data,src,now):
        if not is_pair or src!=ACCOUNT_PORT:
            return
        self.radio_frame=None
        try:
            base,roles,keys=split_packet(data)
            r,frames=self.unpack(base)
        except ValueError:
            self.seen=None
            self.ready_keys={}
            self.window={}
            raise
        if self.epoch and self.epoch!=r['epoch']:
            if self.owner is not None or self.selected is not None:
                raise LeaderLost('Windows game session changed')
            self.clear()
        if r['epoch']==self.epoch and r['seq']<=self.last_seq:
            return
        marked=[k for k,v in roles.items() if v=='local']
        if len(marked)==1 and self.owner is not None and self.owner!=marked[0]:
            raise LeaderLost('Windows aircraft changed')
        if len(marked)!=1 or marked[0] not in frames:
            self.seen=None
            self.roles={}
            self.keys={}
            self.ready_keys={}
            self.window={}
            if self.owner is not None:
                if self.unavailable is None:
                    self.unavailable=now
                if now-self.unavailable>4. and self.owner not in r['planes']:
                    raise LeaderLost('Windows aircraft left the roster')
            self.message='Waiting for exactly one primary Windows aircraft with fresh controls.'
            raise MissingLocal(self.message)
        local=marked[0]
        if local in keys:
            if self.local_account and self.local_account!=keys[local]:
                raise LeaderLost('Windows account changed')
            self.local_account=keys[local]
        self._observe(r,roles,keys,local,now)
        s=self.session
        if self.auto:
            found=next((k for k,(key,_) in self.ready_keys.items() if key==self.saved),None)
            # Do not pass even one frame from a replacement pilot under
            # an old number. Brief absent rows use the existing gap logic.
            k=self.selected
            if k is not None and ((k in roles and
                (roles[k]!='remote' or keys.get(k)!=self.saved or
                 list(keys.values()).count(self.saved)!=1 or self.saved==self.local_account))
                or (not s.hold and k not in roles)
                or (found is not None and k!=found)):
                self._detach(now)
            if self.selected is None and found is not None and not s.stop:
                if s.hold and not s.link:
                    self._detach(now)
                self.selected=found
                if s.link:
                    s.link.preferred=found
                    s.link.reset_remote()
        elif self.selected is not None and self.selected in roles:
            if (roles[self.selected]!='remote' or
                (self.manual_key and keys.get(self.selected)!=self.manual_key)):
                raise LeaderLost('Manual leader identity changed')
        # The existing roster validates same-frame position, motion,
        # marker uniqueness, timestamps and the selected pair again.
        yield from super().feed(True,base,ROSTER,now)
        # Audio observes only accepted frames, after the existing identity checks.
        # No data is added to the network roster or the public panel snapshot.
        if self.local==local and self.seen==now:
            leader=self.selected if roles.get(self.selected)=='remote' else 0
            self.radio_frame=RadioSample(now,self.epoch,local,leader,frames[local],r['planes'],roles)
