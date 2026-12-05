"""Fit the last MLP projection on verified Y/N examples with frozen upstream activations."""
import json
from pathlib import Path
import sys

import mlx.core as mx
import mlx.nn as nn
import mlx.optimizers as optim
from local_qwen import CLASSIFY, inference_model, tokens


def fit(run):
    examples = json.loads((run / "verified.json").read_text())
    model, tokenizer = inference_model(None)
    captured = {}

    class Capture(nn.Module):
        def __init__(self, layer, name):
            super().__init__()
            self.layer = layer
            self.name = name

        def __call__(self, x):
            captured[self.name] = x[:, -1, :]
            return self.layer(x)

    mlp = model.layers[-1].mlp
    norm = model.model.norm
    mlp.down_proj = Capture(mlp.down_proj, "input")
    model.model.norm = Capture(norm, "residual")
    grouped = {}
    for row in examples:
        ids = tokens(tokenizer, [{"role": "user", "content": CLASSIFY + "\n" + row["source"]}])
        grouped.setdefault(len(ids), []).append((ids, row["issue"]))
    inputs, residuals, targets = [], [], []
    for group in grouped.values():
        for start in range(0, len(group), 4):
            batch = group[start:start + 4]
            output = model.model(mx.array([ids for ids, _ in batch]))
            mx.eval(output, captured)
            inputs.append(mx.contiguous(captured["input"]))
            residuals.append(mx.contiguous(captured["residual"]))
            targets.extend(int(issue) for _, issue in batch)
            mx.eval(inputs[-1], residuals[-1])
    x, residual = mx.concatenate(inputs), mx.concatenate(residuals)
    label_ids = [tokenizer.encode(s, add_special_tokens=False) for s in ("N", "Y")]
    assert all(len(ids) == 1 for ids in label_ids)
    head = model.model.embed_tokens(mx.array([ids[0] for ids in label_ids]))
    target = mx.array(targets)
    mx.random.seed(19)
    scale = 8.0
    rank = 8
    a = mx.random.uniform(low=-x.shape[-1]**-0.5, high=x.shape[-1]**-0.5,
                          shape=(x.shape[-1], rank))
    weights = {"lora_a": a, "lora_b": mx.zeros((rank, residual.shape[-1]))}

    def loss(params):
        delta = ((x @ params["lora_a"]) @ params["lora_b"]) * scale
        hidden = norm(residual + delta.astype(residual.dtype))
        return nn.losses.cross_entropy((hidden @ head.T).astype(mx.float32), target, reduction="mean")

    optimizer = optim.Adam(learning_rate=0.0005)
    value_grad = mx.value_and_grad(loss)
    initial = loss(weights).item()
    for _ in range(60):
        value, grads = value_grad(weights)
        weights = optimizer.apply_gradients(grads, weights)
        mx.eval(weights, optimizer.state)
    final = loss(weights).item()
    if not (0 <= final < initial):
        raise ValueError("Training failed to reduce classification loss")
    prefix = f"language_model.model.layers.{len(model.layers)-1}.mlp.down_proj."
    mx.save_safetensors(str(run / "adapters.safetensors"), {prefix+k:v for k,v in weights.items()})
    config = {"fine_tune_type": "lora", "num_layers": 1,
              "lora_parameters": {"keys": ["mlp.down_proj"], "rank": rank, "scale": scale, "dropout": 0.0}}
    (run / "adapter_config.json").write_text(json.dumps(config))
    (run / "training.json").write_text(json.dumps(dict(steps=60, initial_loss=initial, final_loss=final,
                                                       examples=len(examples), seed=19)))
    print(f"Classification training loss: {initial:.4f} -> {final:.4f}", flush=True)


if __name__ == "__main__":
    fit(Path(sys.argv[1]))
