"""Independent evaluation on a different set of 128 leader paths."""
import torch
from train import RUN, Agent, evaluate
torch.set_num_threads(2)
torch.manual_seed(42)
model = Agent()
for label in ('initial','best'):
    if label=='best':
        model.load_state_dict(torch.load(RUN/'best.pt',map_location='cpu',weights_only=True))
    (error,inside,close),_ = evaluate(model,'cpu',seed=785123)
    print(f'{label}: {error:.3f} m mean error, {inside:.2f}% within 5 m, {close:.2f}% close passes')
