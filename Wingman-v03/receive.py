"""Local, read-only SimplePlanes 2 flight recorder. Only uses Python's standard library."""
import argparse, csv, datetime, math, socket, statistics, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST = '127.0.0.1'
COLUMNS = 'sequence game_s x y z vx vy vz altitude pitch bank heading throttle pitch_input roll_input yaw_input'.split()

def numeric(s):
    if not s: return None
    value = float(s.replace(',','.'))
    if not math.isfinite(value) or abs(value)>1e15: raise ValueError('Out of range')
    return value

def vector(s):
    items = s.split(',')
    if len(items)==6: items = ['.'.join(items[i:i+2]) for i in (0,2,4)]
    if len(items)!=3: raise ValueError('Bad vector')
    return items

def parse(packet,neth=False):
    parts=packet.decode('utf-8').strip().split('|')
    if neth:
        if len(parts)!=47: raise ValueError('Expected 47 NethLogger 7.3 fields')
        raw=[parts[0],parts[2],*vector(parts[11]),*vector(parts[12]),*parts[4:8],*parts[17:21]]
    else:
        if len(parts)!=17 or parts[0]!='WM3': raise ValueError('Unknown packet')
        raw=parts[1:]
    values=[int(raw[0])]+[numeric(x) for x in raw[1:]]
    if values[0]<0 or values[1] is None: raise ValueError('Missing timestamp')
    return dict(zip(COLUMNS,values,strict=True))

def speed(row):
    v=[row[k] for k in ('vx','vy','vz')]
    return None if None in v else math.hypot(*v)

def fmt(n):
    return '---' if n is None else f'{n:.2f}'

def summarize(rows,invalid,label):
    gaps=resets=0
    for a,b in zip(rows,rows[1:]):
        change=b['sequence']-a['sequence']
        if change<=0 or b['game_s']<a['game_s']: resets+=1
        else: gaps+=change-1
    duration=rows[-1]['elapsed_s']
    lines=['WINGMAN 0.3    /    '+label,
           f'{len(rows)} samples in {duration:.1f} s, {(len(rows)-1)/max(duration,.001):.1f} Hz average',
           f'{gaps} skipped sequence numbers, {resets} resets or reordered samples, {invalid} rejected packets']
    warnings=[]
    if len(rows)<2 or duration<10: warnings.append('Short capture. Repeat for 60 seconds in flight.')
    if gaps or resets: warnings.append('Check signal continuity before using this flight for calibration.')
    if rows[-1]['game_s']<=rows[0]['game_s']: warnings.append('Game time did not advance.')
    ranges={}
    lines+=['','Raw game values                  min           max      missing']
    for k in COLUMNS[2:]+['speed']:
        vals=[r[k] for r in rows if r[k] is not None]
        if vals:
            ranges[k]=max(vals)-min(vals)
            lines.append(f'{k:22} {min(vals):13.4f} {max(vals):13.4f} {len(rows)-len(vals):9}')
        else: lines.append(k+' unavailable')
        if len(vals)<len(rows) and k not in ('yaw_input','speed'):
            warnings.append('Missing '+k+' data. Check game version or plugin fields.')
    if max((ranges.get(k,0) for k in ('x','y','z')))<1:
        warnings.append('Position did not change appreciably. Verify the plane is moving and global coordinates are available.')
    if not any((r['speed'] or 0)>1 for r in rows):
        warnings.append('No usable motion in velocity data.')
    for key in ['pitch_input','roll_input','throttle','pitch','bank']:
        if ranges.get(key,1)<.001: warnings.append('No change in '+key+'. Test this axis during the flight.')
    # Compare position change with reported speed over ~0.5 s intervals.
    ratios=[]; a=rows[0]
    for b in rows[1:]:
        dt=b['game_s']-a['game_s']
        if dt<0 or dt>1: a=b; continue
        if dt<.5: continue
        if (a['speed'] or 0)>5 and (b['speed'] or 0)>5 and all(r[k] is not None for r in (a,b) for k in 'xyz'):
            dist=math.dist([a[k] for k in 'xyz'],[b[k] for k in 'xyz'])
            ratios.append(dist/(dt*(a['speed']+b['speed'])/2))
        a=b
    if ratios:
        ratio=statistics.median(ratios)
        lines+=['',f'Median displacement / speed integral estimate = {ratio:.3f}']
        if not .8<ratio<1.2: warnings.append('Position and velocity may use different scales or frames.')
    lines+=['','CHECK THESE ITEMS' if warnings else 'Motion and control variation detected.',*warnings,
            'This check does not establish axis signs, world alignment or controller compatibility.']
    return '\n'.join(lines)

def selftest():
    data=b'WM3|9|0.10|100|200|300|3|0|4|200|-5|7|90|0.63|0.2|-0.3|0'
    n=['0']*47
    n[0:3]=['9','Demo','0.10']; n[4:8]=['200','-5','7','90']
    n[11:13]=['100,200,300','3,0,4']; n[17:21]=['0.63','0.2','-0.3','0']
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as rx, socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as tx:
        rx.bind((HOST,0)); rx.settimeout(2)
        for mode,payload in [(False,data),(True,'|'.join(n).encode())]:
            tx.sendto(payload,rx.getsockname())
            r=parse(rx.recv(8192),mode)
            if speed(r)!=5 or r['bank']!=7 or r['throttle']!=.63 or r['roll_input']!=-.3:
                raise RuntimeError('Field mapping failed')
    print('PASS - both packet formats and loopback UDP. Synthetic only. No game connection tested.')

def record(neth,seconds,folder):
    port=5555 if neth else 5563
    label='NethLogger 7.3' if neth else 'Wingman Probe'
    rows=[]; invalid=0; start=None; file=None
    print(f'{label}   |   {HOST}:{port}   |   {seconds:g} s from first aircraft sample')
    print('Enter an unpaused solo flight. Ctrl+C ends and saves a partial capture.')
    status='Waiting for plugin. Check BepInEx/LogOutput.log if this persists.'
    tick=time.monotonic(); last=tick; next_status=tick; latest=None
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.bind((HOST,port)); sock.settimeout(.3)
            while True:
                now=time.monotonic()
                if start is not None and now-start>=seconds: break
                if start is None and now-tick>=120: break
                if now>=next_status:
                    if latest and now-last<1.5:
                        print(f"{now-start:5.1f}s  LIVE  speed {fmt(latest['speed'])}  altitude {fmt(latest['altitude'])}  pitch {fmt(latest['pitch'])}  bank {fmt(latest['bank'])}  power {fmt(latest['throttle'])}")
                    else: print(status)
                    if file: file.flush()
                    next_status=now+(1 if start is not None else 4)
                try: packet=sock.recv(8192)
                except socket.timeout: continue
                if not neth and packet in (b'WM3:WAIT',b'WM3:PAUSE'):
                    status='Plugin online. '+('Unpause the game.' if packet==b'WM3:PAUSE' else 'Waiting for an active local aircraft.')
                    latest=None; continue
                try: row=parse(packet,neth)
                except (ValueError,OverflowError):
                    invalid+=1; status='Unexpected packet format. Verify plugin and receiver versions.'; continue
                now=time.monotonic()
                if start is None:
                    start=now
                    folder.mkdir(exist_ok=True,parents=True)
                    base=folder/datetime.datetime.now().strftime('flight-%Y%m%d-%H%M%S-%f')
                    file=base.with_suffix('.csv').open('x',newline='',encoding='utf-8')
                    writer=csv.DictWriter(file,fieldnames=['elapsed_s',*COLUMNS,'speed'])
                    writer.writeheader()
                    print('Receiving flight data. Saving',file.name)
                    next_status=now
                row['elapsed_s']=round(now-start,6); row['speed']=speed(row)
                writer.writerow(row); rows.append(row)
                last=now; latest=row; status='Signal interrupted. Check game focus, pause or aircraft selection.'
    except KeyboardInterrupt: pass
    finally:
        if file: file.close()
    if not rows: raise SystemExit('No valid aircraft data recorded. '+status)
    report=summarize(rows,invalid,label)
    base.with_suffix('.txt').write_text(report+'\n',encoding='utf-8')
    print('\n'+report+'\n\nSaved CSV and summary in',folder)
    return rows

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--neth',action='store_true')
    p.add_argument('--test',action='store_true')
    p.add_argument('--seconds',type=float,default=60)
    args=p.parse_args()
    if not 1<=args.seconds<=600: p.error('Choose 1 to 600 seconds.')
    try:
        if args.test: selftest()
        else: record(args.neth,args.seconds,ROOT/'run_v3')
    except OSError as e:
        sys.exit('Receiver error: '+str(e)+'\nCheck folder access and close any other receiver on the same port.')
