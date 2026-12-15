"""Fixture generation script: a tiny decoder with its own KV cache and sampler.

Usage: python generate_tiny.py --tokens N [--no-cache] [--sdpa] [--prompt 1,2,3]
Prints "generated <ids>" so a test can compare what the tracer saw.
The weights are random (seeded); this checks mechanics, not quality.
"""

import argparse
import math

import torch
from torch import nn


class Attention(nn.Module):
    def __init__(self, d, heads, sdpa):
        super().__init__()
        self.heads, self.sdpa = heads, sdpa
        self.qkv = nn.Linear(d, 3 * d, bias=False)
        self.out = nn.Linear(d, d, bias=False)

    def forward(self, x, past):
        b, t, d = x.shape
        q, k, v = (z.view(b, t, self.heads, -1).transpose(1, 2) for z in self.qkv(x).chunk(3, -1))
        if past is not None:
            k, v = torch.cat([past[0], k], 2), torch.cat([past[1], v], 2)
        p = k.size(2) - t
        if self.sdpa:
            mask = torch.ones(t, k.size(2), dtype=torch.bool).tril(p)
            y = nn.functional.scaled_dot_product_attention(q, k, v, attn_mask=mask)
        else:
            scores = q @ k.transpose(-2, -1) / math.sqrt(q.size(-1))
            mask = torch.ones(t, k.size(2), dtype=torch.bool).tril(p)
            y = torch.softmax(scores.masked_fill(~mask, float("-inf")), dim=-1) @ v
        return self.out(y.transpose(1, 2).reshape(b, t, d)), (k, v)


class TinyDecoder(nn.Module):
    def __init__(self, vocab=20, d=16, heads=2, layers=2, sdpa=False):
        super().__init__()
        self.emb = nn.Embedding(vocab, d)
        self.pos = nn.Embedding(64, d)
        self.layers = nn.ModuleList([Attention(d, heads, sdpa) for _ in range(layers)])
        self.head = nn.Linear(d, vocab)

    def forward(self, ids, past=None):
        offset = 0 if past is None else past[0][0].size(2)
        x = self.emb(ids) + self.pos(torch.arange(offset, offset + ids.size(1)))
        new = []
        for i, layer in enumerate(self.layers):
            y, kv = layer(x, None if past is None else past[i])
            x = x + y
            new.append(kv)
        return self.head(x), new


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tokens", type=int, default=5)
    parser.add_argument("--prompt", default="1,2,3")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--sdpa", action="store_true")
    args = parser.parse_args()
    torch.manual_seed(0)
    model = TinyDecoder(sdpa=args.sdpa).eval()
    ids = torch.tensor([[int(t) for t in args.prompt.split(",")]])
    past = None
    with torch.no_grad():
        for _ in range(args.tokens):
            if args.no_cache:
                logits, _ = model(ids)
            else:
                logits, past = model(ids if past is None else ids[:, -1:], past)
            # The project's own sampling: temperature 0.5 then argmax of a scaled softmax.
            nxt = torch.softmax(logits[:, -1] / 0.5, -1).argmax(-1, keepdim=True)
            ids = torch.cat([ids, nxt], 1)
    print("generated", ",".join(str(i) for i in ids[0].tolist()), flush=True)


if __name__ == "__main__":
    main()
