"""Checagem rápida da GPU antes das simulações (segundos, sem Ray).

    python gpu_check.py --dataset cifar10

Treina um cliente (rodada 1, semente 0) duas vezes com o mesmo estado e confere que os pesos
saem bit a bit iguais, com e sem o termo proximal. Falha aqui com o erro real, em vez de
"rodada 1: 10 falhas" depois de vários minutos dentro dos atores do Ray.
"""
import argparse
import time

import numpy as np
import torch

import data
import models
from client import FLClient


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", default="cifar10")
    a = p.parse_args()
    print("torch", torch.__version__, "cuda", torch.version.cuda, "disponível", torch.cuda.is_available())
    if torch.cuda.is_available():
        cap = torch.cuda.get_device_capability(0)
        arch = torch.cuda.get_arch_list()
        print("GPU", torch.cuda.get_device_name(0), "sm_%d%d" % cap, "| arquiteturas do build:", " ".join(arch))
        if f"sm_{cap[0]}{cap[1]}" not in arch:
            raise SystemExit(f"este build do torch não tem kernels para sm_{cap[0]}{cap[1]}: use o torch do Kaggle")
    _, ytr, _, _ = data.load(a.dataset)
    data.normalized_train(a.dataset); data.train_labels(a.dataset)
    tr, te, _ = data.make_partitions(ytr, "dirichlet", 0.1, 0)
    parts = data.DATA_DIR / "parts" / f"gpu_check_{a.dataset}.npz"
    parts.parent.mkdir(exist_ok=True)
    np.savez(parts, train=np.array(tr, dtype=object), test=np.array(te, dtype=object))
    torch.manual_seed(0)
    init = models.get_weights(models.build(a.dataset))
    pid = int(np.argmax([len(t) for t in tr]))
    for mu in (0.0, 0.1):
        cfg = dict(dataset=a.dataset, parts=str(parts), seed=0, epochs=2, lr=0.01, batch=32,
                   round=1, pid=pid, proximal_mu=mu)
        outs = []
        for _ in range(2):
            t0 = time.perf_counter()
            w, n, m = FLClient().fit([x.copy() for x in init], cfg)
            outs.append(w)
            print(f"mu={mu:g}: cliente {pid} ({n} amostras), 2 épocas em {time.perf_counter() - t0:.2f} s "
                  f"(época média {m['t_epoch_mean']:.2f} s)", flush=True)
        same = all(np.array_equal(x, y) for x, y in zip(*outs))
        print(f"mu={mu:g}: repetição bit a bit igual: {same}")
        if not same:
            raise SystemExit("GPU não determinística com esta configuração")
    print("GPU OK")


if __name__ == "__main__":
    main()
