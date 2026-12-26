"""Wingman keyboard profiles. No OS hooks, key injection or third-party dependencies."""
import json
from pathlib import Path
import re

DEFAULT = Path(__file__).with_name('profiles.json')
AXES = {'throttle': ('throttle_up','throttle_down'),
        'pitch': ('pitch_up','pitch_down'), 'roll': ('roll_right','roll_left'),
        'yaw': ('yaw_right','yaw_left')}
ACTIONS = {a for pair in AXES.values() for a in pair}
VALID = re.compile(r'Key[A-Z]|Digit[0-9]|Arrow(?:Up|Down|Left|Right)|Space|Shift|Control')

def key_name(code):
    if code in ('ShiftLeft','ShiftRight'): return 'Shift'
    if code in ('ControlLeft','ControlRight','Ctrl'): return 'Control'
    return code

class Bindings:
    def __init__(self, path=DEFAULT, profile=None):
        data=json.loads(Path(path).read_text(encoding='utf-8-sig'))
        self.profiles={}
        for game,mapping in data['profiles'].items():
            if set(mapping)!=ACTIONS: raise ValueError(f'{game}: expected {sorted(ACTIONS)}')
            keys={}
            for action,raw in mapping.items():
                if raw is None: continue
                code=key_name(raw)
                if not isinstance(code,str) or not VALID.fullmatch(code):
                    raise ValueError(f'{game}: unsupported key {raw}')
                if code in keys: raise ValueError(f'{game}: {code} assigned to both {keys[code]} and {action}')
                keys[code]=action
            self.profiles[game]=keys
        self.select(profile or data['selected'])

    def select(self, game):
        if game not in self.profiles: raise ValueError(f'Unknown profile {game}')
        self.game=game
        self.mapping=self.profiles[game]
        self.codes={v:k for k,v in self.mapping.items()}

    def axes(self, held):
        """Convert a snapshot of physical key codes to signed axes. Opposites cancel."""
        actions={self.mapping.get(key_name(code)) for code in held}
        return {axis:int(positive in actions)-int(negative in actions)
                for axis,(positive,negative) in AXES.items()}

    def keys(self, **directions):
        """Translate signed -1, 0, +1 actions to a desired set of key names."""
        result=set()
        for axis,value in directions.items():
            if axis not in AXES or value not in (-1,0,1): raise ValueError((axis,value))
            if value==0: continue
            action=AXES[axis][0 if value>0 else 1]
            if action not in self.codes: raise ValueError(f'{self.game}: unbound {action}')
            result.add(self.codes[action])
        return result

if __name__=='__main__':
    b=Bindings()
    print('Selected:',b.game)
    for game in b.profiles:
        b.select(game)
        print(game,b.codes)
