# Jupyter mein naye cell mein chalayein (dev set se threshold, phir eval par check)
import sys, json, yaml, torch, numpy as np
from pathlib import Path
from torch.utils.data import DataLoader
from sklearn.metrics import roc_curve

repo = Path.home() / "asvspoof2021-baseline/LA/Baseline-RawNet2"
la = Path.home() / "deepforensics_data/asvspoof2019/extracted/LA"
sys.path.insert(0, str(repo))
from model import RawNet
from data_utils import genSpoof_list, Dataset_ASVspoof2019_train

device = "cuda"
cfg = yaml.safe_load((repo / "model_config_RawNet.yaml").read_text())
model = RawNet(cfg["model"], device).to(device)
ckpt = repo / "models/model_LA_weighted_CCE_100_32_0.0001/epoch_96.pth"
model.load_state_dict(torch.load(ckpt, map_location=device, weights_only=True))
model.eval()

def fake_scores(protocol, audio_dir):
    labels, ids = genSpoof_list(str(la / "ASVspoof2019_LA_cm_protocols" / protocol))
    ds = Dataset_ASVspoof2019_train(ids, labels, str(la / audio_dir) + "/")
    loader = DataLoader(ds, batch_size=128, shuffle=False, num_workers=4)
    s, y = [], []
    with torch.no_grad():
        for x, t in loader:
            s.extend(torch.exp(model(x.to(device))[:, 0]).cpu().numpy())  # P(spoof)
            y.extend(t.numpy())
    return np.array(s), 1 - np.array(y)  # y: 1 = spoof

ds_s, ds_y = fake_scores("ASVspoof2019.LA.cm.dev.trl.txt", "ASVspoof2019_LA_dev")
fpr, tpr, thr = roc_curve(ds_y, ds_s)
i = np.nanargmin(np.abs(fpr - (1 - tpr)))
threshold = float(thr[i])
print(f"Dev EER {(fpr[i] + 1 - tpr[i]) / 2 * 100:.2f}% at threshold {threshold:.4f}")

ev_s, ev_y = fake_scores("ASVspoof2019.LA.cm.eval.trl.txt", "ASVspoof2019_LA_eval")
pred = ev_s >= threshold
print(f"Eval @dev threshold: spoof missed {np.mean(~pred[ev_y == 1]) * 100:.2f}% | "
      f"genuine flagged fake {np.mean(pred[ev_y == 0]) * 100:.2f}%")

out = Path.home() / "threshold.json"
out.write_text(json.dumps({"threshold": threshold, "selected_on": "ASVspoof2019 LA dev, EER point",
                           "checkpoint": "epoch_96.pth"}, indent=2))
print("Saved:", out)
