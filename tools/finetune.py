"""OH-025: train only the output normalization and convolution of FontDiffuser."""
import torch


def fit(unet, labels, choose, pair, encode, style, predict, schedule, lr=0.0001):
    unet.requires_grad_(False)
    layers = torch.nn.ModuleDict({k: getattr(unet, k) for k in ("conv_norm_out", "conv_out")})
    layers.requires_grad_(True)
    optimizer = torch.optim.AdamW(layers.parameters(), lr=lr, weight_decay=0)
    before = {k: v.detach().clone() for k, v in layers.named_parameters()}
    losses = []
    for i, c in enumerate(labels):
        refs = [r["char"] for r in choose(c)]
        if c in refs:
            raise ValueError("Self-reference in training")
        with torch.no_grad():
            src, target = pair(c)
            embedding, residual = style(refs)
            content = encode(src)
            t = torch.tensor([[250, 500, 700, 400][i % 4]])
            noise = torch.randn_like(target)
            noisy = schedule.add_noise(target, noise, t)
        optimizer.zero_grad()
        prediction = predict(noisy, t, embedding, content, residual)
        loss = (noise - prediction).square().mean()
        loss.backward()
        torch.nn.utils.clip_grad_norm_(layers.parameters(), 1., error_if_nonfinite=True)
        optimizer.step()
        losses.append(loss.item())
        print(i+1, c, loss.item(), flush=True)
    layers.requires_grad_(False)
    delta = sum((v-before[k]).square().sum().item() for k,v in layers.named_parameters())
    if not delta > 0:
        raise ValueError("No parameter update")
    return layers.state_dict(), dict(training=labels, losses=losses, lr=lr,
                                    parameters=sum(v.numel() for v in before.values()),
                                    update_norm=delta**.5)


def restore(unet, path):
    layers = torch.nn.ModuleDict({k: getattr(unet, k) for k in ("conv_norm_out", "conv_out")})
    layers.load_state_dict(torch.load(path, weights_only=True, map_location="cpu"), strict=True)
