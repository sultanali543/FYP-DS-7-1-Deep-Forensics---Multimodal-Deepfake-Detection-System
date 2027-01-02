"""AntiDeepfake Wav2Vec2-Large inference in plain PyTorch, without fairseq.

The weights are NII's published checkpoint w2v_large.ckpt, not trained by this project:
Ge et al., "Post-training for Deepfake Speech Detection", arXiv 2506.21090,
https://zenodo.org/records/15580543, licence CC BY-NC-SA 4.0 (non-commercial).
The layer names below follow the checkpoint, so it loads without renaming.
"""
from __future__ import annotations

import torch
import torch.nn.functional as F
from torch import nn

WIDTH, HEADS, LAYERS = 1024, 16, 24
CONVS = [(10, 5)] + [(3, 2)] * 4 + [(2, 2)] * 2  # (kernel, stride)
UNUSED = ("mask_emb", "quantizer.", "project_q.", "final_proj.")  # only used in pretraining


class _Transpose(nn.Module):
    def forward(self, x):
        return x.transpose(1, 2)


class _Features(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv_layers = nn.ModuleList(
            nn.Sequential(nn.Conv1d(1 if i == 0 else 512, 512, kernel, stride), nn.Identity(),
                          nn.Sequential(_Transpose(), nn.LayerNorm(512), _Transpose()), nn.GELU())
            for i, (kernel, stride) in enumerate(CONVS))

    def forward(self, x):
        for layer in self.conv_layers:
            x = layer(x)
        return x


class _Position(nn.Module):
    """Grouped convolution stored as weight_g and weight_v (weight norm over dimension 2)."""
    def __init__(self):
        super().__init__()
        self.weight_g = nn.Parameter(torch.ones(1, 1, 128))
        self.weight_v = nn.Parameter(torch.ones(WIDTH, WIDTH // 16, 128))
        self.bias = nn.Parameter(torch.zeros(WIDTH))

    def forward(self, x):
        weight = self.weight_v * (self.weight_g / self.weight_v.norm(dim=(0, 1), keepdim=True))
        return F.gelu(F.conv1d(x, weight, self.bias, padding=64, groups=16)[..., :-1])


class _Attention(nn.Module):
    def __init__(self):
        super().__init__()
        self.k_proj, self.v_proj = nn.Linear(WIDTH, WIDTH), nn.Linear(WIDTH, WIDTH)
        self.q_proj, self.out_proj = nn.Linear(WIDTH, WIDTH), nn.Linear(WIDTH, WIDTH)

    def forward(self, x):
        batch, length, _ = x.shape
        q, k, v = (layer(x).view(batch, length, HEADS, -1).transpose(1, 2)
                   for layer in (self.q_proj, self.k_proj, self.v_proj))
        return self.out_proj(F.scaled_dot_product_attention(q, k, v).transpose(1, 2).reshape(batch, length, WIDTH))


class _Layer(nn.Module):
    def __init__(self):
        super().__init__()
        self.self_attn, self.self_attn_layer_norm = _Attention(), nn.LayerNorm(WIDTH)
        self.fc1, self.fc2 = nn.Linear(WIDTH, 4 * WIDTH), nn.Linear(4 * WIDTH, WIDTH)
        self.final_layer_norm = nn.LayerNorm(WIDTH)

    def forward(self, x):
        x = x + self.self_attn(self.self_attn_layer_norm(x))
        return x + self.fc2(F.gelu(self.fc1(self.final_layer_norm(x))))


class _Encoder(nn.Module):
    def __init__(self):
        super().__init__()
        self.pos_conv = nn.Sequential(_Position())
        self.layers = nn.ModuleList(_Layer() for _ in range(LAYERS))
        self.layer_norm = nn.LayerNorm(WIDTH)

    def forward(self, x):
        x = x + self.pos_conv(x.transpose(1, 2)).transpose(1, 2)
        for layer in self.layers:
            x = layer(x)
        return self.layer_norm(x)


class _Wav2Vec2(nn.Module):
    def __init__(self):
        super().__init__()
        self.feature_extractor, self.layer_norm = _Features(), nn.LayerNorm(512)
        self.post_extract_proj, self.encoder = nn.Linear(512, WIDTH), _Encoder()

    def forward(self, wave):
        x = self.feature_extractor(wave[:, None]).transpose(1, 2)
        return self.encoder(self.post_extract_proj(self.layer_norm(x)))


class AntiDeepfake(nn.Module):
    """Wave in, two logits out. Index 0 is fake and index 1 is real, as in the authors' code."""
    def __init__(self):
        super().__init__()
        self.m_ssl = nn.Module()
        self.m_ssl.model = _Wav2Vec2()
        self.proj_fc = nn.Linear(WIDTH, 2)

    def forward(self, wave):
        wave = F.layer_norm(wave, wave.shape[1:])  # each clip: zero mean, unit variance
        return self.proj_fc(self.m_ssl.model(wave).mean(dim=1))


def load_network(path):
    """Load the published checkpoint. Any missing or unexpected layer is an error."""
    state = torch.load(path, map_location="cpu", weights_only=True, mmap=True)
    state = state.get("state_dict", state)
    kept = {}
    for name, value in state.items():
        short = name.removeprefix("m_ssl.model.")
        if not short.startswith(UNUSED):
            kept[name] = value.float()
    with torch.device("meta"):
        network = AntiDeepfake()
    network.load_state_dict(kept, strict=True, assign=True)
    return network.eval()


def fake_probability(network, wave):
    """Probability that one 16 kHz mono clip is fake."""
    with torch.inference_mode():
        return float(network(torch.as_tensor(wave, dtype=torch.float32)[None]).softmax(-1)[0, 0])
