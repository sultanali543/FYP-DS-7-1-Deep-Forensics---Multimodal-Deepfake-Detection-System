"""Grad-CAM correctness on small or untrained networks; no accuracy claims."""
import base64

import cv2
import numpy as np
import pytest
import torch
from torch import nn
from torchvision import models

from ml.face_focus import focus_stats
from ml.gradcam import evidence_item, resize_heat, score_with_heatmaps


@pytest.fixture(scope="module")
def network():
    torch.manual_seed(3)
    model = models.efficientnet_b4(weights=None)
    model.classifier[1] = nn.Linear(model.classifier[1].in_features, 2)
    return model.eval()


def test_heatmaps_match_full_backpropagation_and_keep_the_score(network):
    batch = torch.randn(2, 3, 96, 96, generator=torch.Generator().manual_seed(1))
    scores, maps = score_with_heatmaps(network, batch)
    with torch.no_grad():
        assert np.allclose(scores, torch.softmax(network(batch), 1)[:, 1].numpy(), atol=1e-6)
    # Reference: hooks on the last convolution block and a backward pass through the whole model.
    saved = {}
    layer = network.features[-1]
    handles = [layer.register_forward_hook(lambda _m, _i, out: saved.update(activation=out)),
               layer.register_full_backward_hook(lambda _m, _i, out: saved.update(gradient=out[0]))]
    try:
        logits = network(batch.clone().requires_grad_(True))
        (logits[:, 1] - logits[:, 0]).sum().backward()
    finally:
        for handle in handles:
            handle.remove()
        network.zero_grad()
    expected = torch.relu((saved["gradient"].mean((2, 3), keepdim=True) * saved["activation"]).sum(1))
    assert maps.shape == (2, 3, 3)
    assert np.allclose(maps, expected.detach().numpy(), rtol=1e-3, atol=1e-7)


def test_heat_lands_on_the_region_that_raises_the_fake_score():
    class Brightness(nn.Module):
        def __init__(self):
            super().__init__()
            self.features, self.avgpool = nn.AvgPool2d(8), nn.AdaptiveAvgPool2d(1)
            self.classifier = nn.Linear(3, 2, bias=False)
            self.classifier.weight.data = torch.tensor([[0., 0., 0.], [1., 1., 1.]])
    image = torch.zeros(1, 3, 80, 80)
    image[:, :, 0:16, 64:80] = 1
    _, maps = score_with_heatmaps(Brightness().eval(), image)
    heat = resize_heat(maps[0], 160, 160)
    assert focus_stats(maps[0], (120, 0, 160, 40), 160, 160)[0] > 0.9
    assert heat[:40, 120:].max() == pytest.approx(1, abs=0.05) and heat[100:, :60].max() == 0


def test_evidence_images_decode_and_flag_missing_signal():
    frame = np.full((1080, 1920, 3), 90, np.uint8)
    def decode(url):
        header, data = url.split(",")
        assert header == "data:image/jpeg;base64"
        return cv2.imdecode(np.frombuffer(base64.b64decode(data), np.uint8), cv2.IMREAD_COLOR)
    heat = np.zeros((10, 10), np.float32)
    empty = evidence_item(frame, heat, 0.1, 5, 0.2)
    assert empty["has_signal"] is False and "no region" in empty["caption"]
    assert np.abs(decode(empty["image_url"]).astype(int) - decode(empty["base_image_url"])).max() <= 2
    heat[2, 7] = 0.4
    item = evidence_item(frame, heat, 0.734, 5, 0.2)
    assert item["kind"] == "grad_cam" and item["has_signal"] and item["caption"] == "Frame score 73%"
    changed = np.abs(decode(item["image_url"]).astype(int) - decode(item["base_image_url"])).sum(2)
    assert changed.shape == (270, 480)
    row, column = np.unravel_index(changed.argmax(), changed.shape)
    assert 27 < row < 108 and 300 < column < 420


def test_face_focus_measures_the_heat_share_in_the_box():
    share, area, peak = focus_stats(np.ones((10, 10), np.float32), (0, 0, 50, 100), 100, 100)
    assert share == pytest.approx(0.5, abs=0.01) and area == 0.5 and peak
    assert focus_stats(np.zeros((10, 10), np.float32), (0, 0, 50, 100), 100, 100) is None
