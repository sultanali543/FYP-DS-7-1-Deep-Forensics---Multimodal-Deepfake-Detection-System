# Run in a Jupyter cell on the university server. Tests RawNet2 v1 on ASVspoof 2021 LA.
import os, sys, time, yaml, torch, numpy as np, soundfile as sf
from pathlib import Path
from torch.utils.data import Dataset, DataLoader
from sklearn.metrics import roc_curve

assert sf.__version__ == "0.12.1", "Pehle Kernel > Restart Kernel karein"

home = Path.home()
repo = home / "asvspoof2021-baseline/LA/Baseline-RawNet2"
data = home / "deepforensics_data/asvspoof2021"
sys.path.insert(0, str(repo))
from model import RawNet

device = "cuda"
cfg = yaml.safe_load((repo / "model_config_RawNet.yaml").read_text())
model = RawNet(cfg["model"], device).to(device)
ckpt = repo / "models/model_LA_weighted_CCE_100_32_0.0001/epoch_96.pth"
model.load_state_dict(torch.load(ckpt, map_location=device, weights_only=True))
model.eval()

# speaker, clip, codec, transmission, attack, label, trim, phase
rows = [l.split() for l in (data / "keys/LA/CM/trial_metadata.txt").read_text().splitlines()]
rows = [r for r in rows if r[7] == "eval"]  # official evaluation part only
folder = data / "ASVspoof2021_LA_eval/flac"

class Clips(Dataset):
    def __len__(self):
        return len(rows)
    def __getitem__(self, i):
        x, sr = sf.read(folder / f"{rows[i][1]}.flac", dtype="float32")
        assert sr == 16000, rows[i][1]
        if len(x) < 64600:  # repeat short clips, as in training
            x = np.tile(x, 64600 // len(x) + 1)
        return torch.from_numpy(x[:64600].copy())

loader = DataLoader(Clips(), batch_size=128, num_workers=min(8, os.cpu_count()))
prob, margin, start = [], [], time.time()
with torch.no_grad():
    for n, x in enumerate(loader, 1):
        out = model(x.to(device))  # log-probabilities: 0 = fake, 1 = real
        prob.append(out[:, 0].exp().cpu().numpy())
        margin.append((out[:, 0] - out[:, 1]).cpu().numpy())
        if n % 20 == 0 or n == len(loader):
            left = (time.time() - start) / n * (len(loader) - n) / 60
            print(f"\r{n / len(loader) * 100:5.1f}%  about {left:.0f} min left   ", end="", flush=True)

prob, margin = np.concatenate(prob), np.concatenate(margin)
fake = np.array([r[5] == "spoof" for r in rows])
codec = np.array([r[2] for r in rows])
attack = np.array([r[4] for r in rows])
np.savez(home / "rawnet2_v1_2021LA_scores.npz", prob=prob, margin=margin, fake=fake,
         codec=codec, attack=attack, clip=np.array([r[1] for r in rows]))

def eer(mask):
    fpr, tpr, _ = roc_curve(fake[mask], margin[mask])
    i = np.argmin(np.abs(fpr - (1 - tpr)))
    return (fpr[i] + 1 - tpr[i]) / 2 * 100

every = np.ones(len(rows), bool)
print(f"\n\nClips: {len(rows)} | real: {(~fake).sum()} | fake: {fake.sum()}")
print(f"2021 LA EER: {eer(every):.2f}%")
print(f"At 0.5: fake missed {np.mean(prob[fake] < .5) * 100:.2f}% | real flagged {np.mean(prob[~fake] >= .5) * 100:.2f}%")
for name, p in (("real", prob[~fake]), ("fake", prob[fake])):
    print(f"App bands, {name} clips: real {np.mean(p < .30) * 100:.1f}% | "
          f"suspicious {np.mean((p >= .30) & (p < .65)) * 100:.1f}% | fake {np.mean(p >= .65) * 100:.1f}%")
for c in np.unique(codec):
    print(f"{c:<8} EER {eer(codec == c):6.2f}%  ({(codec == c).sum()} clips)")
