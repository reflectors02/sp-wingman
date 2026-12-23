from pathlib import Path
import json,sys,webbrowser
from bindings import Bindings, DEFAULT
ROOT=Path(__file__).resolve().parent

def build(source,out):
    # Only take the numeric dashboard payload, never copy scripts from the dashboard.
    raw=source.read_text(encoding='utf-8')
    data=json.JSONDecoder().raw_decode(raw.split('const D=',1)[1])[0]
    if not all(k in data for k in ('actor','frames','history','device','target')):
        raise ValueError('Expected a v0.2 Fly lead dashboard.')
    Bindings()
    config=json.loads(DEFAULT.read_text(encoding='utf-8-sig'))
    def safe(obj):
        return json.dumps(obj,allow_nan=False,separators=(',',':')).replace('<',r'\u003c')
    text=(ROOT/'template.html').read_text(encoding='utf-8')
    out.write_text(text.replace('/*CONFIG*/',safe(config)).replace('/*DATA*/',safe(data)),encoding='utf-8')

if __name__=='__main__':
    files=[p/'Wingman-v02'/'run_v2'/'dashboard.html' for p in (ROOT.parent,ROOT.parent.parent)]
    source=next((f for f in files if f.is_file()),None)
    out=ROOT/'Wingman-Controls.html'
    if source:
        out=ROOT/'My-Controls.html'
        build(source,out)
        print('Loaded',source)
    else: print('Opening the included v0.2 demo.')
    print('Open',out,'if the browser does not start.')
    webbrowser.open(out.as_uri())
