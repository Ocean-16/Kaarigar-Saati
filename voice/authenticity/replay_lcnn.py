"""Inference-only adaptation of the official ASVspoof 2021 PA LFCC-LCNN.

Copyright (c) 2020 Xin Wang, National Institute of Informatics.
BSD-3-Clause: see licenses/ASVSPOOF-LCNN.txt.
Source revision: 9b33f5eca887bd3bf629e3fb79428cd9bb7ac972.
Modernizes torch.stft complex output; removes training/protocol/CLI machinery.
"""
from functools import lru_cache
import threading

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from ..audio import resample_audio
from .models import checked_file, ModelUnavailable


class _MFM(nn.Module):
    def forward(self, x):
        shape = list(x.shape)
        shape[1] //= 2
        shape.insert(1, 2)
        return x.reshape(shape).max(dim=1).values


class _BLSTM(nn.Module):
    def __init__(self):
        super().__init__()
        self.l_blstm = nn.LSTM(96, 48, bidirectional=True)

    def forward(self, x):
        output, _ = self.l_blstm(x.permute(1, 0, 2))
        return output.permute(1, 0, 2)


def _delta(x):
    padded = F.pad(x.unsqueeze(1), (0, 0, 1, 1), "replicate").squeeze(1)
    return padded[:, 2:] - padded[:, :-2]


class _LFCC(nn.Module):
    def __init__(self):
        super().__init__()
        # These fixed matrices are loaded from the official checkpoint.
        self.lfcc_fb = nn.Parameter(torch.zeros(256, 20), requires_grad=False)
        self.l_dct = nn.Linear(20, 20, bias=False)

    def forward(self, audio):
        emphasized = audio.clone()
        emphasized[:, 1:] = audio[:, 1:] - 0.97 * audio[:, :-1]
        spectrum = torch.stft(emphasized, n_fft=1024, hop_length=160,
                              win_length=320, window=torch.hamming_window(320),
                              onesided=True, pad_mode="constant", return_complex=True)
        power = spectrum.abs().square().transpose(1, 2).contiguous()[:, :, :256]
        epsilon = torch.finfo(torch.float32).eps
        coefficients = self.l_dct(torch.log10(power @ self.lfcc_fb + epsilon))
        coefficients[:, :, 0] = torch.log10((power / 1024).sum(dim=2) + epsilon)
        delta = _delta(coefficients)
        return torch.cat((coefficients, delta, _delta(delta)), dim=2)


class _LCNN(nn.Module):
    def __init__(self):
        super().__init__()
        for name, value in (("input_mean", 0), ("input_std", 1), ("output_mean", 0), ("output_std", 1)):
            setattr(self, name, nn.Parameter(torch.tensor([float(value)]), requires_grad=False))
        self.m_frontend = nn.ModuleList([_LFCC()])
        self.m_transform = nn.ModuleList([nn.Sequential(
            nn.Conv2d(1, 64, 5, padding=2), _MFM(), nn.MaxPool2d(2),
            nn.Conv2d(32, 64, 1), _MFM(), nn.BatchNorm2d(32, affine=False),
            nn.Conv2d(32, 96, 3, padding=1), _MFM(), nn.MaxPool2d(2), nn.BatchNorm2d(48, affine=False),
            nn.Conv2d(48, 96, 1), _MFM(), nn.BatchNorm2d(48, affine=False),
            nn.Conv2d(48, 128, 3, padding=1), _MFM(), nn.MaxPool2d(2),
            nn.Conv2d(64, 128, 1), _MFM(), nn.BatchNorm2d(64, affine=False),
            nn.Conv2d(64, 64, 3, padding=1), _MFM(), nn.BatchNorm2d(32, affine=False),
            nn.Conv2d(32, 64, 1), _MFM(), nn.BatchNorm2d(32, affine=False),
            nn.Conv2d(32, 64, 3, padding=1), _MFM(), nn.MaxPool2d(2), nn.Dropout(0.7),
        )])
        self.m_before_pooling = nn.ModuleList([nn.Sequential(_BLSTM(), _BLSTM())])
        self.m_output_act = nn.ModuleList([nn.Linear(96, 1)])

    def forward(self, audio):
        features = self.m_frontend[0](audio)
        hidden = self.m_transform[0](features.unsqueeze(1))
        hidden = hidden.permute(0, 2, 1, 3).contiguous()
        hidden = hidden.reshape(hidden.shape[0], hidden.shape[1], -1)
        recurrent = self.m_before_pooling[0](hidden)
        return self.m_output_act[0]((recurrent + hidden).mean(dim=1)).squeeze(1)


@lru_cache(maxsize=1)
def replay_model():
    with torch.random.fork_rng():
        model = _LCNN()
    weights = torch.load(checked_file("replay/weights.pt"), map_location="cpu", weights_only=True)
    model.load_state_dict(weights, strict=True)
    torch.set_num_threads(4)
    return model.eval()


_LOCK = threading.Lock()


class AcousticReplayDetector:
    model_id = "asvspoof2021-pa-lfcc-lcnn-9b33f5ec"

    def score(self, samples, sample_rate_hz):
        audio = resample_audio(samples, sample_rate_hz)
        if len(audio) < 16000:
            raise ValueError("Acoustic-replay research needs at least one second of audio.")
        if len(audio) > 16000 * 30:
            raise ValueError("Use replay-assessment recordings up to 30 seconds.")
        with _LOCK, torch.inference_mode():
            score = float(replay_model()(torch.from_numpy(audio.copy()).unsqueeze(0))[0])
        if not np.isfinite(score):
            raise ModelUnavailable("The replay model returned an invalid score.")
        return score
