"""Micro-experimento de custo (QP2, H4): tempo local por época do FedProx × FedAvg em CPU de 1 thread.

    python microbench.py                       # coleta (F-MNIST e CIFAR-10, mu em {0; 0,01; 0,1; 1}, 30 rep.)
    python microbench.py --analyze             # só refaz a análise a partir de results/microbench.csv

Desenho (Metodologia, tab:ambiente e "Execuções censuradas"):
  - cada repetição é um processo novo (repetições independentes; ru_maxrss por configuração),
    com torch.set_num_threads(1) e afinidade fixa em um único núcleo de desempenho (--cpu; no
    i5-1235U, as CPUs 0-3 são os núcleos P e as 4-11 os E, cujo tempo é outro);
  - o treino é o client.train das simulações (o mesmo código, incluindo o termo proximal como
    soma por tensor e torch.use_deterministic_algorithms), sobre um cliente com o tamanho médio
    do treino local (0,8 · N / 100 amostras), lote 32, lr 0,01;
  - em cada repetição: --warmup épocas descartadas e --epochs épocas medidas; t_e da repetição
    é a mediana das épocas medidas;
  - a ordem das configurações × repetições é embaralhada (semente fixa), para que variações de
    frequência ou temperatura da CPU não caiam todas sobre um algoritmo.

mu = 0 é o FedAvg (o client.train não calcula o termo proximal quando mu = 0).

Análise, por dataset e mu > 0, contra mu = 0: Mann-Whitney bilateral e unilateral (Prox > Avg),
razão das medianas com IC 95 % por bootstrap e diferença de memória de pico. H4 (parte de custo
por época) prevê t_e^Prox > t_e^Avg com razão < 1,10. Com o bloco D, calcula C_tau = C · R_tau · E · t_e
(mediana) nos pares de sementes em que os dois algoritmos atingem tau.

Grava results/microbench.csv (uma linha por repetição) e results/microbench_resumo.json.
"""
import argparse
import json
import os
import platform
import resource
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).parent
CSV = HERE / "results" / "microbench.csv"
OUT = HERE / "results" / "microbench_resumo.json"
SAMPLES = {"fmnist": 480, "cifar10": 400}   # 0,8 · 60.000 / 100 e 0,8 · 50.000 / 100


def worker(a):
    """Uma repetição: imprime uma linha JSON com o tempo por época e a memória de pico."""
    os.sched_setaffinity(0, {a.cpu})
    import numpy as np
    import torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    sys.path.insert(0, str(HERE))
    import client
    import data
    import models

    x, y = data.normalized_train(a.dataset), data.train_labels(a.dataset)
    rng = np.random.default_rng([a.rep, 7])
    idx = np.sort(rng.choice(len(y), SAMPLES[a.dataset], replace=False))
    ds = torch.utils.data.TensorDataset(torch.from_numpy(np.ascontiguousarray(x[idx])),
                                        torch.from_numpy(y[idx]))
    loader = torch.utils.data.DataLoader(ds, batch_size=32, shuffle=True,
                                         generator=torch.Generator().manual_seed(a.rep))
    torch.manual_seed(a.rep)
    net = models.build(a.dataset)
    times = client.train(net, loader, a.warmup + a.epochs, 0.01, a.mu, torch.device("cpu"))
    meas = times[a.warmup:]
    print(json.dumps(dict(dataset=a.dataset, mu=a.mu, rep=a.rep, t_epoch=float(np.median(meas)),
                          t_epochs=meas, maxrss_kb=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                          cpu=a.cpu, freq_mhz=_freq(a.cpu))))


def _freq(cpu):
    try:
        return int(Path(f"/sys/devices/system/cpu/cpu{cpu}/cpufreq/scaling_cur_freq").read_text()) // 1000
    except OSError:
        return None


def collect(a):
    import random
    import pandas as pd
    for ds in a.datasets:            # baixa e normaliza fora da medição
        subprocess.run([sys.executable, "-c", f"import data; data.normalized_train('{ds}'); data.train_labels('{ds}')"],
                       cwd=HERE, check=True)
    jobs = [(ds, mu, r) for ds in a.datasets for mu in a.mus for r in range(a.reps)]
    done = set()
    if CSV.exists() and not a.force:
        old = pd.read_csv(CSV)
        done = {(d, float(m), int(r)) for d, m, r in zip(old.dataset, old.mu, old.rep)}
    elif CSV.exists():
        CSV.unlink()
    random.Random(0).shuffle(jobs)
    todo = [j for j in jobs if (j[0], float(j[1]), j[2]) not in done]
    print(f"{len(jobs)} repetições; {len(todo)} a fazer; CPU {a.cpu}", flush=True)
    t0 = time.perf_counter()
    for i, (ds, mu, r) in enumerate(todo, 1):
        out = subprocess.run([sys.executable, __file__, "--worker", "--dataset", ds, "--mu", str(mu),
                              "--rep", str(r), "--cpu", str(a.cpu), "--warmup", str(a.warmup),
                              "--epochs", str(a.epochs)],
                             cwd=HERE, check=True, capture_output=True, text=True).stdout
        row = json.loads(out.strip().splitlines()[-1])
        row["t_epochs"] = ";".join(f"{t:.6f}" for t in row["t_epochs"])
        row["host"] = platform.node()
        pd.DataFrame([row]).to_csv(CSV, mode="a", header=not CSV.exists(), index=False)
        print(f"[{i}/{len(todo)}] {ds} mu={mu:g} rep={r}: t_e = {row['t_epoch']*1000:.1f} ms  "
              f"({row['freq_mhz']} MHz, {time.perf_counter()-t0:.0f} s)", flush=True)


def boot_ratio(p, q, n=10000, seed=0):
    import numpy as np
    rng = np.random.default_rng(seed)
    r = [np.median(rng.choice(p, len(p))) / np.median(rng.choice(q, len(q))) for _ in range(n)]
    return [float(np.percentile(r, 2.5)), float(np.percentile(r, 97.5))]


def c_tau(t_avg, t_prox, dataset, mu_star, epochs=2, frac=0.1):
    """C_tau = C · R_tau · E · t_e por par de sementes do bloco D (só pares não censurados)."""
    import numpy as np
    import pandas as pd
    import analysis
    f = HERE / "results" / ("blocoD_resumo.json" if dataset == "fmnist" else f"blocoD_{dataset}_resumo.json")
    if not f.exists():
        return None
    tau = json.loads(f.read_text())["tau"]
    from grid import T_LONG
    df = pd.concat([analysis.load(dataset, epochs, T, range(5, 15))
                    for T in sorted({100, *(t for (ds, _), t in T_LONG.items() if ds == dataset)})])
    df = df[[T_LONG.get((dataset, a), 100) == len(c) - 1 for a, c in zip(df.alpha, df.curve)]]
    df = df[(df.strategy == "fedavg") | np.isclose(df.mu.fillna(-1), mu_star)]
    df["R_tau"] = [analysis.r_tau(c, tau) for c in df.curve]
    out = []
    for alpha in sorted(df.alpha.unique()):
        g = df[df.alpha == alpha]
        avg = g[g.strategy == "fedavg"].set_index("seed")
        prox = g[g.strategy == "fedprox"].set_index("seed")
        seeds = [s for s in avg.index.intersection(prox.index) if avg.loc[s].host == prox.loc[s].host]
        ok = [s for s in seeds if avg.loc[s].R_tau is not None and not np.isnan(avg.loc[s].R_tau)
              and prox.loc[s].R_tau is not None and not np.isnan(prox.loc[s].R_tau)]
        ca = np.array([frac * avg.loc[s].R_tau * epochs * t_avg for s in ok])
        cp = np.array([frac * prox.loc[s].R_tau * epochs * t_prox for s in ok])
        out.append(dict(alpha=float(alpha), n_pairs=len(seeds), n_uncensored=len(ok),
                        R_tau_avg=float(np.mean([avg.loc[s].R_tau for s in ok])) if ok else None,
                        R_tau_prox=float(np.mean([prox.loc[s].R_tau for s in ok])) if ok else None,
                        C_tau_avg_s=float(ca.mean()) if ok else None,
                        C_tau_prox_s=float(cp.mean()) if ok else None,
                        ratio=float(cp.mean() / ca.mean()) if ok else None,
                        prox_cheaper_pairs=int((cp < ca).sum()), ties=int((cp == ca).sum())))
    return dict(tau=tau, mu_star=mu_star, t_avg_s=t_avg, t_prox_s=t_prox, by_alpha=out)


def analyze(a):
    import numpy as np
    import pandas as pd
    from scipy.stats import mannwhitneyu
    df = pd.read_csv(CSV)
    res = dict(host=sorted(df.host.unique()), cpu=sorted(int(c) for c in df.cpu.unique()),
               cpu_model=_cpu_model(), python=platform.python_version(), datasets={})
    for ds, g in df.groupby("dataset"):
        base = g[g.mu == 0]
        tb = base.t_epoch.to_numpy()
        rows = [dict(mu=0.0, n=len(tb), t_med_ms=1000 * float(np.median(tb)),
                     t_iqr_ms=[1000 * float(np.percentile(tb, 25)), 1000 * float(np.percentile(tb, 75))],
                     maxrss_mb=float(base.maxrss_kb.median() / 1024))]
        for mu, q in g[g.mu > 0].groupby("mu"):
            tp = q.t_epoch.to_numpy()
            rows.append(dict(mu=float(mu), n=len(tp), t_med_ms=1000 * float(np.median(tp)),
                             t_iqr_ms=[1000 * float(np.percentile(tp, 25)), 1000 * float(np.percentile(tp, 75))],
                             maxrss_mb=float(q.maxrss_kb.median() / 1024),
                             ratio=float(np.median(tp) / np.median(tb)), ratio_ci95=boot_ratio(tp, tb),
                             p_mw=float(mannwhitneyu(tp, tb, alternative="two-sided").pvalue),
                             p_mw_greater=float(mannwhitneyu(tp, tb, alternative="greater").pvalue)))
        prox = [r for r in rows if r["mu"] > 0]
        h4 = dict(prox_slower_all_mu=all(r["p_mw_greater"] < 0.05 for r in prox),
                  ratio_below_1_10_all_mu=all(r["ratio_ci95"][1] < 1.10 for r in prox))
        h4["epoch_part_holds"] = h4["prox_slower_all_mu"] and h4["ratio_below_1_10_all_mu"]
        star = {"fmnist": 0.01, "cifar10": 0.01}.get(ds)
        ct = None
        if star is not None and (g.mu == star).any():
            ct = c_tau(float(np.median(tb)), float(np.median(g[g.mu == star].t_epoch)), ds, star)
        res["datasets"][ds] = dict(samples=SAMPLES[ds], by_mu=rows, h4_epoch=h4, c_tau=ct)

        print(f"\n{ds} ({SAMPLES[ds]} amostras, lote 32):")
        for r in rows:
            extra = (f"  razão {r['ratio']:.3f} [{r['ratio_ci95'][0]:.3f}; {r['ratio_ci95'][1]:.3f}]"
                     f"  p_MW = {r['p_mw']:.2g} (unilateral {r['p_mw_greater']:.2g})") if r["mu"] > 0 else ""
            print(f"  mu = {r['mu']:<5g} n = {r['n']:2d}  t_e = {r['t_med_ms']:7.1f} ms  "
                  f"RSS {r['maxrss_mb']:.0f} MB{extra}")
        print(f"  H4 (por época): Prox mais lento em todo mu: {h4['prox_slower_all_mu']}; "
              f"razão < 1,10 (limite superior do IC) em todo mu: {h4['ratio_below_1_10_all_mu']}")
        if ct:
            print(f"  C_tau com mu* = {star:g} (bloco D, pares não censurados):")
            for r in ct["by_alpha"]:
                if r["n_uncensored"]:
                    print(f"    alpha = {r['alpha']:<5g} {r['n_uncensored']:2d}/{r['n_pairs']} pares  "
                          f"R_tau {r['R_tau_avg']:.1f} × {r['R_tau_prox']:.1f}  "
                          f"C_tau {r['C_tau_avg_s']:.2f} s × {r['C_tau_prox_s']:.2f} s  razão {r['ratio']:.3f}  "
                          f"Prox mais barato em {r['prox_cheaper_pairs']} (empates {r['ties']})")
                else:
                    print(f"    alpha = {r['alpha']:<5g} nenhum par não censurado")
    OUT.write_text(json.dumps(res, indent=2))
    print(f"\n-> {OUT.relative_to(HERE)}")


def _cpu_model():
    for line in Path("/proc/cpuinfo").read_text().splitlines():
        if line.startswith("model name"):
            return line.split(":", 1)[1].strip()


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--datasets", nargs="+", default=["fmnist", "cifar10"])
    p.add_argument("--mus", nargs="+", type=float, default=[0.0, 0.01, 0.1, 1.0])
    p.add_argument("--reps", type=int, default=30)
    p.add_argument("--cpu", type=int, default=0, help="núcleo fixo (no i5-1235U, 0-3 são núcleos P)")
    p.add_argument("--warmup", type=int, default=1)
    p.add_argument("--epochs", type=int, default=5, help="épocas medidas por repetição (t_e = mediana)")
    p.add_argument("--force", action="store_true", help="descarta results/microbench.csv e recomeça")
    p.add_argument("--analyze", action="store_true", help="só a análise")
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    p.add_argument("--dataset", help=argparse.SUPPRESS)
    p.add_argument("--mu", type=float, help=argparse.SUPPRESS)
    p.add_argument("--rep", type=int, help=argparse.SUPPRESS)
    a = p.parse_args()
    if a.worker:
        return worker(a)
    if not a.analyze:
        collect(a)
    analyze(a)


if __name__ == "__main__":
    main()
