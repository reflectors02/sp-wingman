"""Test a checkpoint on separate routes. Works on a CPU with the existing CUDA wheel."""
import argparse
from pathlib import Path
import torch as T
from train import RUN, Agent, evaluate, World, advance, DT, STEPS

def test_physics():
    z = T.zeros(4)
    initial = z,z,z,z,z+60,z,z,z+.5
    straight = advance(initial,(z,z,z+.5))
    assert T.allclose(straight[1],z+60*DT)
    assert T.allclose(straight[4],z+60)
    right = advance(initial,(z+1,z+.2,z+.9))
    assert (right[0]>0).all() and (right[2]>0).all() and (right[3]>0).all()
    assert (right[5]<=.24).all() and (right[6]<=.075).all() and (right[7]<.9).all()
    assert (advance(initial,(z,z,z))[4]<60).all()
    w = World(32,'cpu',123,'steep')
    for _ in range(STEPS):
        w.step(T.randn(32,3))
        assert T.isfinite(w.obs).all()
        assert T.allclose(sum((u-v)**2 for u,v in zip(w.lead,w.slot)).sqrt(),
                          T.full((32,),40.),atol=.0005)
    print('Physics checks passed.')

def main():
    p = argparse.ArgumentParser()
    p.add_argument('file',nargs='?',type=Path,default=RUN/'best.pt')
    args = p.parse_args()
    T.set_num_threads(2)
    T.manual_seed(52)
    test_physics()
    model = Agent()
    if not args.file.is_file():
        raise SystemExit('No checkpoint yet. Train first or pass the path to example/best.pt.')
    model.load_state_dict(T.load(args.file,map_location='cpu',weights_only=True))
    model.eval()
    print('128 unseen flights per set. Final 16 seconds scored. Close passes cover all 32 seconds.')
    for i,mode in enumerate(['standard','steep','wide']):
        (error,inside,close),_ = evaluate(model,'cpu',seed=785123+i,mode=mode,count=0)
        print(f'{mode:9} {error:.3f} m mean error, {inside:.2f}% within 5 m, {close:.2f}% close passes')
if __name__=='__main__':
    main()
