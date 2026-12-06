"""Controle das execuções divididas em sessões (Kaggle): situação por semente, poda e orçamento.

    python kaggle_tools.py status --block A --dataset cifar10
    python kaggle_tools.py prune  --block D --dataset cifar10 --mu-star 0.01
    python kaggle_tools.py budget --minutes 3.5

Por que podar: no Kaggle, cada sessão roda em um contêiner com nome de máquina (env.host) próprio,
e os resultados não são bit a bit iguais entre máquinas. Uma semente cujas execuções ficaram
divididas entre duas sessões (incompleta quando a sessão acabou, completada na seguinte) não forma
pares válidos: as análises descartam pares de máquinas diferentes. O "prune" apaga as execuções de
toda semente incompleta ou com mais de uma máquina, para que o grid.py a refaça inteira na sessão
atual. Execuções de sementes completas e de uma só máquina nunca são apagadas.
"""
import argparse
import json
from argparse import Namespace
from pathlib import Path

import grid
from run import key_of

HERE = Path(__file__).parent
DEFAULTS = dict(partition="dirichlet", alpha=0.1, strategy="fedavg", mu=0.0, epochs=2, unsorted=False)
# execuções por bloco (um dataset)
SIZES = {"A": 100, "B": 45, "C": 40, "D": 100}


def keys_by_seed(block, dataset, mu_star):
    out = {}
    for c in grid.block(block, dataset, mu_star):
        out.setdefault(c["seed"], []).append(key_of(Namespace(**{**DEFAULTS, **c})))
    return out


def seed_state(folder, keys):
    found = [k for k in keys if (folder / f"{k}.json").exists()]
    hosts = sorted({json.loads((folder / f"{k}.json").read_text())["env"].get("host") or "?" for k in found})
    return found, hosts


def status(folder, block, dataset, mu_star, quiet=False):
    folder = (HERE / folder).resolve()
    rows = {}
    for seed, keys in sorted(keys_by_seed(block, dataset, mu_star).items()):
        found, hosts = seed_state(folder, keys)
        ok = len(found) == len(keys) and len(hosts) == 1
        rows[seed] = dict(n=len(found), total=len(keys), hosts=hosts, complete=ok)
        if not quiet:
            mark = "ok" if ok else ("--" if not found else "INCOMPLETA" if len(hosts) <= 1 else "MÁQUINAS MISTAS")
            print(f"  semente {seed:2d}: {len(found):2d}/{len(keys)}  {mark:15s} {', '.join(hosts)}")
    done = sum(r["complete"] for r in rows.values())
    if not quiet:
        print(f"bloco {block} ({dataset}, {folder.relative_to(HERE)}): {done}/{len(rows)} sementes completas")
    return rows


def prune(folder, block, dataset, mu_star):
    if dataset == "fmnist":
        raise SystemExit("prune não se aplica ao F-MNIST: os resultados dele são definitivos (e parte não tem env.host)")
    folder = (HERE / folder).resolve()
    removed = 0
    for seed, keys in keys_by_seed(block, dataset, mu_star).items():
        found, hosts = seed_state(folder, keys)
        if "?" in hosts:  # execução sem env.host: não há como saber a máquina; não apaga nada
            print(f"  semente {seed}: execuções sem env.host, mantidas (verifique à mão)")
            continue
        if found and (len(found) < len(keys) or len(hosts) > 1):
            for k in keys:
                for ext in ("json", "csv"):
                    f = folder / f"{k}.{ext}"
                    if f.exists():
                        f.unlink()
                        removed += 1
            print(f"  semente {seed}: {len(found)}/{len(keys)} execuções, máquinas {hosts} → apagada, será refeita")
        else:
            # CSV sem JSON = execução interrompida; o grid.py a refaz, mas o CSV antigo não serve
            for k in keys:
                csv, js = folder / f"{k}.csv", folder / f"{k}.json"
                if csv.exists() and not js.exists():
                    csv.unlink()
                    removed += 1
    print(f"prune bloco {block}: {removed} arquivos removidos")


def budget(minutes, quota_h=30.0, session_h=12.0):
    print(f"tempo por execução: {minutes:.1f} min")
    for b, n in SIZES.items():
        print(f"  bloco {b}: {n:3d} execuções ≈ {n * minutes / 60:5.1f} h")
    tot = sum(SIZES.values())
    h = tot * minutes / 60
    print(f"  total : {tot} execuções ≈ {h:.1f} h  ({h / quota_h:.1f} semana(s) de cota de {quota_h:g} h; "
          f"{h / (session_h - 0.5):.1f} sessões de {session_h:g} h)")
    for b in ("A", "D", "C", "B"):
        per_seed = SIZES[b] // (5 if b == "A" else 3 if b == "B" else 10)
        print(f"  uma semente do bloco {b}: {per_seed} execuções ≈ {per_seed * minutes / 60:.1f} h")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("cmd", choices=["status", "prune", "budget"])
    p.add_argument("--block", default="A")
    p.add_argument("--dataset", default="cifar10")
    p.add_argument("--mu-star", type=float, default=0.1)
    p.add_argument("--out", default="results")
    p.add_argument("--minutes", type=float, help="tempo médio por execução (budget)")
    a = p.parse_args()
    folder = HERE / a.out
    if a.cmd == "budget":
        budget(a.minutes)
    elif a.cmd == "status":
        status(folder, a.block, a.dataset, a.mu_star)
    else:
        prune(folder, a.block, a.dataset, a.mu_star)


if __name__ == "__main__":
    main()
