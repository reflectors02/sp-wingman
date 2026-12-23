"""Wingman 0.2. Coordinated-turn formation trainer. SI units, angles in radians."""
import argparse, csv, json, math, os, time, webbrowser
from pathlib import Path
import torch as T
from torch import nn

DT, STEPS, G = .25, 128, 9.81
ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'run_v2'
FIELDS = ['update','steps','mean_error_m','within_5m_pct','close_pass_pct']
OBS = 12

def network(outputs):
    layers = nn.Sequential(nn.Linear(OBS,64),nn.Tanh(),nn.Linear(64,64),nn.Tanh(),nn.Linear(64,outputs))
    for m in layers[::2]:
        nn.init.orthogonal_(m.weight,1.4)
        nn.init.zeros_(m.bias)
    nn.init.orthogonal_(layers[-1].weight, .01 if outputs==3 else 1.)
    return layers

class Agent(nn.Module):
    def __init__(self):
        super().__init__()
        self.actor, self.critic = network(3), network(1)
        self.log_std = nn.Parameter(T.full((3,),-.95))

    def score(self,x,raw=None):
        mu = self.actor(x)
        if raw is None:
            raw = mu + T.randn_like(mu)*self.log_std.exp()
        lp = (-.5*((raw-mu)*(-self.log_std).exp()).square()-self.log_std).sum(-1)
        return raw,lp,self.critic(x).squeeze(-1)

def velocity(s):
    _,_,_,h,v,_,p,_ = s
    return v*p.cos()*h.sin(), v*p.cos()*h.cos(), v*p.sin()

def advance(s,cmd):
    # East, north, up. Heading is clockwise from north. Midpoint integration.
    x,y,z,h,v,b,p,t = s
    bank,pitch,power = cmd
    b1 = b + ((bank.clamp(-.96,.96)-b)*.48).clamp(-.24,.24)
    p1 = p + ((pitch.clamp(-.30,.30)-p)*.40).clamp(-.075,.075)
    t1 = t + (power.clamp(0,1)-t)*.38
    bm,pm,tm = (b+b1)*.5,(p+p1)*.5,(t+t1)*.5
    drag = 5*(v/60).square() + 1.4*bm.tan().square()
    v1 = (v+DT*(10*tm-drag-G*pm.sin())).clamp(33,96)
    vm = (v+v1)*.5
    dh = DT*G*bm.tan()/vm
    distance = DT*vm*pm.cos()
    return (x+distance*(h+dh*.5).sin(),y+distance*(h+dh*.5).cos(),
            z+DT*vm*pm.sin(),h+dh,v1,b1,p1,t1)

class World:
    def __init__(self,n,device,seed=None,mode='standard'):
        gen = None if seed is None else T.Generator(device=device).manual_seed(seed)
        def draw():
            return T.rand(n,device=device,generator=gen)*2-1
        time_axis = T.arange(STEPS,device=device)[:,None]*DT
        strength = 1.35 if mode=='steep' else 1.
        def wave(freq,amp):
            return strength*amp*(.85+.15*draw())*T.sin(time_axis*freq*(1+.20*draw())+math.pi*draw())
        self.path = (wave(.24,.55)+wave(.53,.11),wave(.35,.11),.5+wave(.31,.20))
        zero = T.zeros(n,device=device)
        self.lead = (zero,zero,zero,zero,60+zero,zero,zero,.5+zero)
        spread = 1.5 if mode=='wide' else 1.
        self.wing = (24+22*spread*draw(),-32+26*spread*draw(),15*spread*draw(),
                     .10*draw(),60+4*draw(),zero,zero,.5+zero)
        self.i = 0
        self.measure()

    def measure(self):
        x,y,z,h,v,b,p,t = self.lead
        X,Y,Z,H,V,B,P,U = self.wing
        c,s = h.cos(),h.sin()
        self.slot = (x+24*c-32*s,y-24*s-32*c,z)
        dx,dy,dz = X-self.slot[0],Y-self.slot[1],Z-z
        self.dist = (dx.square()+dy.square()+dz.square()).sqrt()
        self.sep = ((x-X).square()+(y-Y).square()+dz.square()).sqrt()
        # Subtract the slot's tangential velocity as the leader turns.
        omega = G*b.tan()/v
        vx,vy,vz = velocity(self.wing)
        self.side = vx*c-vy*s+32*omega
        self.along = vx*s+vy*c-v*p.cos()+24*omega
        self.up = vz-v*p.sin()
        self.obs = T.stack(((dx*c-dy*s)/18,(dx*s+dy*c)/18,dz/14,
                 self.side/7,self.along/7,self.up/6,(B-b)/.6,(P-p)/.2,
                 (U-t)*2,b/.6,p/.12,(v-60)/10),-1).clamp(-5,5)

    def observe(self):
        return self.obs

    def step(self,raw):
        before = self.dist
        _,_,_,_,_,b,p,t = self.lead
        # A velocity damper stabilizes the aircraft. Only the policy closes position error.
        a = raw.tanh()
        cmd = (b-.095*self.side+.64*a[:,0], p-.009*self.up+.17*a[:,2],
               t-.12*self.along+.68*a[:,1])
        self.lead = advance(self.lead,tuple(w[self.i] for w in self.path))
        self.wing = advance(self.wing,cmd)
        self.i += 1
        self.measure()
        close = self.sep < 7
        reward = (.45*(before-self.dist)+.50*T.exp(-self.dist/6)-.014*self.dist
                  -.02*a.square().sum(-1)-close.float())
        return reward,self.dist,close

    def snapshot(self,count):
        return T.stack([v[:count] for v in (*self.lead,*self.wing,*self.slot,self.dist,self.sep)],-1)

@T.no_grad()
def evaluate(model,device,seed=90210,mode='standard',count=6):
    w = World(128,device,seed,mode)
    errors,near,frames = [],[w.sep<7],[w.snapshot(count)]
    for _ in range(STEPS):
        _,d,c = w.step(model.actor(w.observe()))
        errors.append(d)
        near.append(c)
        frames.append(w.snapshot(count))
    e = T.stack(errors)[STEPS//2:]
    stats = [e.mean().item(),100*(e<=5).float().mean().item(),
             100*T.stack(near).any(0).float().mean().item()]
    return stats,T.stack(frames,1).cpu().tolist()
@T.no_grad()
def rollout(model,n,device):
    w = World(n,device)
    batch = []
    for _ in range(STEPS):
        x = w.observe()
        raw,lp,v = model.score(x)
        reward,_,_ = w.step(raw)
        batch.append((x,raw,lp,v,reward))
    x,a,lp,v,r = [T.stack(z) for z in zip(*batch)]
    # Finite episodes, no value after the last step.
    adv = T.empty_like(v)
    delta = r-v
    delta[:-1] += .98*v[1:]
    adv[-1] = delta[-1]
    for i in reversed(range(STEPS-1)):
        adv[i] = delta[i]+.98*.93*adv[i+1]
    ret = v+adv
    adv = (adv-adv.mean())/(adv.std()+1e-7)
    return [z.flatten(0,1) for z in (x,a,lp,adv,ret)]

def update(model,opt,n,device):
    data = rollout(model,n,device)
    for _ in range(4):
        for idx in T.randperm(n*STEPS,device=device).chunk(8):
            x,a,old,adv,ret = [z[idx] for z in data]
            _,lp,v = model.score(x,a)
            ratio = (lp-old).exp()
            actor = -T.minimum(adv*ratio,adv*ratio.clamp(.8,1.2)).mean()
            loss = actor + .25*(v-ret).square().mean()
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(model.parameters(),.7)
            opt.step()
            with T.no_grad():
                model.log_std.clamp_(-2.6,0.)

def atomic(path,write):
    tmp = path.with_suffix('.tmp')
    write(tmp)
    os.replace(tmp,path)

def export_actor(model):
    return [[m.weight.detach().cpu().tolist(),m.bias.detach().cpu().tolist()]
            for m in model.actor if isinstance(m, nn.Linear)]

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--device',choices=['cpu','cuda'],default='cuda')
    p.add_argument('--updates',type=int,default=120,help='Total target, including resumed updates')
    p.add_argument('--envs',type=int,default=512)
    p.add_argument('--open',action='store_true')
    p.add_argument('--resume',action='store_true')
    args = p.parse_args()
    if args.updates<1 or args.envs<1:
        p.error('Use positive counts.')
    device = args.device
    if device=='cuda' and not T.cuda.is_available():
        raise SystemExit('CUDA unavailable. Check nvidia-smi and your NVIDIA driver. No CPU fallback.')
    T.set_num_threads(2)
    T.manual_seed(42)
    name = T.cuda.get_device_name(0) if device=='cuda' else 'CPU'
    print(f'Device: {name} | PyTorch {T.__version__} | {args.envs} parallel environments',flush=True)
    model = Agent().to(device)
    opt = T.optim.Adam(model.parameters(),lr=.0008)
    RUN.mkdir(exist_ok=True)
    last = RUN/'latest.pt'
    report = RUN/'dashboard.html'
    history,best,start = [],float('inf'),0
    if last.exists():
        if not args.resume:
            p.error('A run exists. Use --resume or rename the run folder first.')
        state = T.load(last,map_location=device,weights_only=True)
        if state['envs']!=args.envs:
            p.error('Resume with the same --envs count.')
        model.load_state_dict(state['model'])
        opt.load_state_dict(state['optimizer'])
        history,best = state['history'],state['best']
        start = history[-1][0]+1
        if start>args.updates:
            print('Target already reached. Increase --updates to continue.')
            if args.open: webbrowser.open(report.as_uri())
            return
    template = (ROOT/'viewer.html').read_text(encoding='utf8')
    clock = time.monotonic()
    for i in range(start,args.updates+1):
        if i:
            T.manual_seed(1000+i)
            update(model,opt,args.envs,device)
        if i%5 and i!=args.updates and i!=1:
            continue
        stats,frames = evaluate(model,device)
        if not all(map(math.isfinite,stats)):
            raise RuntimeError('Non-finite evaluation. Previous checkpoint retained.')
        history.append([i,i*args.envs*STEPS,*stats])
        if stats[0]<best:
            best = stats[0]
            atomic(RUN/'best.pt',lambda f:T.save(model.state_dict(),f))
        atomic(last,lambda f:T.save(dict(model=model.state_dict(),optimizer=opt.state_dict(),
            history=history,best=best,envs=args.envs),f))
        with (RUN/'metrics.csv').open('w',newline='') as out:
            csv.writer(out).writerows([FIELDS]+history)
        payload = dict(actor=export_actor(model),history=history,frames=frames,device=name,target=args.updates)
        atomic(report,lambda f:f.write_text(template.replace('/*DATA*/',json.dumps(payload,allow_nan=False).replace('<',r'\u003c')),encoding='utf8'))
        print(f'{i:3}/{args.updates} | error {stats[0]:6.2f} m | within 5 m {stats[1]:5.1f}% | close passes {stats[2]:4.1f}% | {time.monotonic()-clock:.1f}s',flush=True)
        if args.open:
            webbrowser.open(report.as_uri())
            args.open=False
    print('Finished.',report)

if __name__=='__main__':
    main()
