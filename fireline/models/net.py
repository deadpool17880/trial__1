"""Two-head MLP. The hazard form guarantees P(60 min) >= P(30 min)."""

from pathlib import Path

import numpy as np

WEIGHTS = Path(__file__).with_name("weights.npz")


def sigmoid(x: np.ndarray) -> np.ndarray:
    """Numerically safe logistic function."""
    return 1.0 / (1.0 + np.exp(-np.clip(x, -30, 30)))


def forward(params: list[np.ndarray], x: np.ndarray) -> tuple[list[np.ndarray], np.ndarray]:
    """Return hidden activations and the two logits."""
    w1, b1, w2, b2, w3, b3 = params
    h1 = np.tanh(x @ w1 + b1)
    h2 = np.tanh(h1 @ w2 + b2)
    return [x, h1, h2], h2 @ w3 + b3


def train(
    x: np.ndarray, y30: np.ndarray, y60: np.ndarray, seed: int, epochs: int = 12
) -> list[np.ndarray]:
    """Adam on P30 and on the conditional hazard for minutes 30-60."""
    rng = np.random.default_rng(seed)
    sizes = (x.shape[1], 32, 32, 2)
    params: list[np.ndarray] = []
    for i, o in zip(sizes[:-1], sizes[1:]):
        params += [rng.normal(0, 1 / np.sqrt(i), (i, o)), np.zeros(o)]
    target = np.stack([y30, y60], 1).astype(float)
    weight = np.stack([np.ones_like(y30), 1 - y30], 1).astype(float)
    first = [np.zeros_like(p) for p in params]
    second = [np.zeros_like(p) for p in params]
    t = 0
    for epoch in range(epochs):
        rate = 0.006 * (1 - epoch / (epochs + 1))
        order = rng.permutation(len(x))
        for batch in np.array_split(order, max(1, len(x) // 1024)):
            (xb, h1, h2), logits = forward(params, x[batch])
            d3 = (sigmoid(logits) - target[batch]) * weight[batch] / len(batch)
            d2 = (d3 @ params[4].T) * (1 - h2**2)
            d1 = (d2 @ params[2].T) * (1 - h1**2)
            grads = [xb.T @ d1, d1.sum(0), h1.T @ d2, d2.sum(0), h2.T @ d3, d3.sum(0)]
            t += 1
            for p, g, m, v in zip(params, grads, first, second):
                m += 0.1 * (g - m)
                v += 0.001 * (g * g - v)
                p -= rate * (m / (1 - 0.9**t)) / (np.sqrt(v / (1 - 0.999**t)) + 1e-8)
    return params


def predict(params: list[np.ndarray], x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(P within 30 min, P within 60 min) for each row."""
    out = sigmoid(forward(params, x)[1])
    p30 = out[:, 0]
    return p30, p30 + (1 - p30) * out[:, 1]


def load(path: Path = WEIGHTS) -> list[np.ndarray]:
    """Read saved parameters."""
    with np.load(path) as data:
        return [data[f"p{i}"] for i in range(6)]
