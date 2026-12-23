"""Formation lab. All world and learner operations run on the chosen torch device."""
import argparse, csv, json, math, os, time, webbrowser
from pathlib import Path
import torch as T
from torch import nn

DT, STEPS = .2, 96
ROOT = Path(__file__).resolve().parent
RUN = ROOT / 'run'
FIELDS = ['update','steps','mean_error_m','within_5m_pct','close_pass_pct']

def network(outputs):
    layers = nn.Sequential(nn.Linear(9,64),nn.Tanh(),nn.Linear(64,64),nn.Tanh(),nn.Linear(64,outputs))
    for m in layers[::2]:
        nn.init.orthogonal_(m.weight,1.4)
        nn.init.zeros_(m.bias)
    nn.init.orthogonal_(layers[-1].weight, .01 if outputs==3 else 1.)
    return layers

class Agent(nn.Module):
    def __init__(self):
        super().__init__()
        self.actor, self.critic = network(3), network(1)
        self.log_std = nn.Parameter(T.full((3,),-.55))

    def score(self,x,raw=None):
        mu = self.actor(x)
        if raw is None:
            raw = mu + T.randn_like(mu)*self.log_std.exp()
        # Evaluate probability of the latent Gaussian sample before the simulator's tanh.
        lp = (-.5*((raw-mu)*(-self.log_std).exp()).square()-self.log_std).sum(-1)
        return raw,lp,self.critic(x).squeeze(-1)

class World:
    """Arcade velocity dynamics in a frame translating at 30 m/s forward."""
    def __init__(self,n,device,seed=None):
        gen = None if seed is None else T.Generator(device=device).manual_seed(seed)
        def draw():
            return T.rand(n,3,device=device,generator=gen)*2-1
        self.slot = T.tensor([24.,-32.,0.],device=device)
        self.lead = T.zeros(n,3,device=device)
        self.wing = self.slot + draw()*28
        self.vel = draw()*4
        t = T.arange(STEPS+1,device=device)[:,None,None]*DT
        self.path = T.sin(t*(.37+.19*draw())+math.pi*draw())*(4+2*draw())
        self.i = 0

    def observe(self):
        lead_v = self.path[self.i]
        return T.cat(((self.lead+self.slot-self.wing)/24,(lead_v-self.vel)/10,lead_v/6),-1)

    def step(self,raw):
        before = (self.lead+self.slot-self.wing).norm(dim=-1)
        self.vel = .78*self.vel + .22*14*raw.tanh()
        self.lead = self.lead + DT*self.path[self.i]
        self.wing = self.wing + DT*self.vel
        self.i += 1
        d = (self.lead+self.slot-self.wing).norm(dim=-1)
        close = (self.lead-self.wing).norm(dim=-1)<7
        reward = (before-d)*.6 + .5*T.exp(-d/6) - .01*d - close.float()
        return reward,d,close

@T.no_grad()
def evaluate(model,device,seed=90210):
    w = World(128,device,seed)
    errors,near,frames = [],[],[]
    for _ in range(STEPS):
        _,d,c = w.step(model.actor(w.observe()))
        errors.append(d)
        near.append(c)
        frames.append(T.cat((w.lead[0],w.wing[0],d[:1])))
    e = T.stack(errors)[STEPS//2:]
    stats = [e.mean().item(),100*(e<=5).float().mean().item(),
             100*T.stack(near).any(0).float().mean().item()]
    return stats,T.stack(frames).cpu().tolist()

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
                model.log_std.clamp_(-2.,0.)

def atomic(path,write):
    tmp = path.with_suffix('.tmp')
    write(tmp)
    os.replace(tmp,path)

def main():
    p = argparse.ArgumentParser()
    p.add_argument('--device',choices=['cpu','cuda'],default='cuda')
    p.add_argument('--updates',type=int,default=80,help='Total target, including resumed updates')
    p.add_argument('--envs',type=int,default=1024)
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
    opt = T.optim.Adam(model.parameters(),lr=.0006)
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
        payload = dict(history=history,frames=frames,device=name,target=args.updates)
        atomic(report,lambda f:f.write_text(template.replace('/*DATA*/',json.dumps(payload)),encoding='utf8'))
        print(f'{i:3}/{args.updates} | error {stats[0]:6.2f} m | within 5 m {stats[1]:5.1f}% | close passes {stats[2]:4.1f}% | {time.monotonic()-clock:.1f}s',flush=True)
        if args.open:
            webbrowser.open(report.as_uri())
            args.open=False
    print('Finished.',report)

if __name__=='__main__':
    main()
