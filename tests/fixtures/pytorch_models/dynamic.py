"""Golden fixture: value-dependent control flow that no tracer can capture whole."""

import torch
from torch import nn


class DynamicNet(nn.Module):
    def __init__(self):
        super().__init__()
        self.small = nn.Linear(4, 4)
        self.large = nn.Linear(4, 4)

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        return self.large(x) if x.sum() > 0 else self.small(x)


class BrokenInit(nn.Module):
    def __init__(self):
        super().__init__()
        raise RuntimeError("cannot build this model")
