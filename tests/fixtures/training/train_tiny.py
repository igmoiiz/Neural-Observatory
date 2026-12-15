"""Fixture training script: a tiny regression it can print and we can compare.

Usage: python train_tiny.py --steps N [--sleep S] [--lr LR] [--workers W] [--save PATH]
It prints "step <n> loss <value>" for every optimizer step, so a test can check
that the telemetry it reports is exactly what the script itself saw.
"""

import argparse
import os
import time

import torch
from torch import nn


class Points(torch.utils.data.Dataset):
    def __len__(self):
        return 64

    def __getitem__(self, i):
        x = torch.tensor([float(i % 8), 1.0])
        return x, x.sum(dim=0, keepdim=True)


class Net(nn.Module):
    def __init__(self):
        super().__init__()
        self.body = nn.Sequential(nn.Linear(2, 8), nn.Tanh())
        self.head = nn.Linear(8, 1)

    def forward(self, x):
        return self.head(self.body(x))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--steps", type=int, required=True)
    parser.add_argument("--sleep", type=float, default=0.0)
    parser.add_argument("--lr", type=float, default=0.01)
    parser.add_argument("--workers", type=int, default=0)
    parser.add_argument("--save")
    args = parser.parse_args()
    torch.manual_seed(0)
    model = Net()
    opt = torch.optim.SGD(model.parameters(), lr=args.lr)
    loader = torch.utils.data.DataLoader(Points(), batch_size=8, num_workers=args.workers)
    step = 0
    while step < args.steps:
        for x, y in loader:
            opt.zero_grad()
            loss = nn.functional.mse_loss(model(x), y)
            loss.backward()
            opt.step()
            step += 1
            print(f"step {step} loss {loss.item()!r}", flush=True)
            if args.sleep:
                time.sleep(args.sleep)
            if step >= args.steps:
                break
    if args.save:
        os.makedirs(os.path.dirname(args.save) or ".", exist_ok=True)
        with open(args.save, "w") as fh:
            fh.write("done\n")


if __name__ == "__main__":
    main()
