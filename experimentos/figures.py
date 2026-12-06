"""Figuras do artigo a partir dos resultados e dos resumos das análises.

    python figures.py                    # F-MNIST
    python figures.py --dataset cifar10  # CIFAR-10 (depois de rodar as análises desse dataset)

Gera em ../figs/:
  curvas_alpha_<ds>.pdf  bloco D: acurácia global por rodada (FedAvg × FedProx mu*), média das
                         sementes 5-14, e a diferença pareada por rodada, um painel por alpha
  mapa_mu_<ds>.pdf       bloco A: Δ médio (FedProx mu − FedAvg) nas últimas 5 rodadas, alpha × mu
  deltas_<ds>.pdf        Δ de acurácia por alpha: FedProx mu* (bloco D, IC 95 %) contra as
                         correções no servidor (bloco B, mínimo-máximo), com a margem de equivalência

Lê os resumos results/blocoA_resumo.json, blocoB_resumo.json e blocoD_resumo.json (no CIFAR-10,
blocoA_cifar10_resumo.json etc., como gravados por analysis.py --name blocoA_cifar10,
analysis_bc.py --dataset cifar10 e analysis_d.py --name blocoD_cifar10). As curvas
vêm dos CSV, pareando FedAvg e FedProx da mesma semente e da mesma máquina. Figuras cujos
dados ainda não existem são puladas com aviso.
"""
import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm
from matplotlib.ticker import FuncFormatter

HERE = Path(__file__).parent
FIGS = HERE.parent / "figs"
ALPHAS = [0.05, 0.1, 0.5, 1, 100]

# paleta categórica validada para daltonismo (protan/deutan/tritan, ΔE >= 9); FedAvg em preto,
# como no piloto_curvas.pdf
C_AVG, C_PROX, C_AVGM, C_ADAM = "black", "#2a78c2", "#c26a12", "#b0328a"
INK, MUTED, GRID = "#222222", "#6b6b6b", "#e4e4e4"
# divergente: laranja (FedProx pior) → cinza neutro → azul (FedProx melhor)
DIVERGING = LinearSegmentedColormap.from_list("prox", ["#a85a0e", "#f0e2d2", "#efefef", "#d3e2f1", "#1f5fa8"])

plt.rcParams.update({
    "font.size": 8, "axes.titlesize": 8, "axes.labelsize": 8, "legend.fontsize": 7,
    "xtick.labelsize": 7, "ytick.labelsize": 7, "axes.edgecolor": MUTED, "axes.labelcolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.5, "axes.axisbelow": True,
    "pdf.fonttype": 42, "axes.formatter.use_locale": False,
})


# vírgula decimal nos eixos (o locale pt_BR pode não existir na máquina)
COMMA = FuncFormatter(lambda v, _: f"{v:g}".replace(".", ",").replace("-", "−"))


def comma(*axes):
    for ax in axes:
        ax.yaxis.set_major_formatter(COMMA)


def br(x, nd=2):
    """Número com vírgula decimal."""
    return f"{x:.{nd}f}".replace(".", ",").replace("-", "−")


def alpha_label(a):
    return f"α = {a:g}".replace(".", ",")


def resumo(name, dataset):
    f = HERE / "results" / (f"{name}_resumo.json" if dataset == "fmnist" else f"{name}_{dataset}_resumo.json")
    if not f.exists():
        print(f"[pula] {f.relative_to(HERE)} não existe")
        return None
    return json.loads(f.read_text())


def load_curves(dataset, mu_star, seeds, folder="results"):
    """Curvas (acurácia por rodada, %) do bloco D, em pares FedAvg/FedProx da mesma semente e máquina."""
    out = {}
    for alpha in ALPHAS:
        pairs = []
        for s in seeds:
            stem = f"{dataset}_dirichlet_a{alpha:g}_{{}}_E2_s{s}_T100"
            fa, fp = stem.format("fedavg"), stem.format(f"fedprox_mu{mu_star:g}")
            paths = [HERE / folder / f"{k}.{ext}" for k in (fa, fp) for ext in ("csv", "json")]
            if not all(p.exists() for p in paths):
                continue
            hosts = [json.loads(p.read_text())["env"].get("host") for p in paths[1::2]]
            if hosts[0] != hosts[1]:
                continue
            a = 100 * pd.read_csv(paths[0]).acc.to_numpy()
            b = 100 * pd.read_csv(paths[2]).acc.to_numpy()
            pairs.append((a, b))
        if pairs:
            out[alpha] = (np.array([p[0] for p in pairs]), np.array([p[1] for p in pairs]))
    return out


def fig_curvas(dataset, d):
    if d is None:
        return
    mu = d["mu_star"]
    cur = load_curves(dataset, mu, range(5, 15))
    if not cur:
        print("[pula] curvas: nenhum par do bloco D")
        return
    alphas = [a for a in ALPHAS if a in cur]
    fig, ax = plt.subplots(2, len(alphas), figsize=(7.0, 3.3), sharex=True, sharey="row",
                           gridspec_kw=dict(height_ratios=[2.2, 1], hspace=0.12, wspace=0.32))
    ax = np.atleast_2d(ax)
    for j, alpha in enumerate(alphas):
        A, P = cur[alpha]
        r = np.arange(A.shape[1])
        top, bot = ax[0, j], ax[1, j]
        for M, c, lab, lw in ((A, C_AVG, "FedAvg", 1.4), (P, C_PROX, f"FedProx μ* = {mu:g}".replace(".", ","), 0.9)):
            top.plot(r, M.mean(0), color=c, lw=lw, label=lab)
        top.fill_between(r, A.min(0), A.max(0), color=C_AVG, alpha=0.10, lw=0)
        top.set_title(alpha_label(alpha), color=INK)
        top.set_ylim(0, 100 if dataset == "fmnist" else None)
        D = P - A
        bot.axhline(0, color=MUTED, lw=0.6)
        bot.fill_between(r, D.min(0), D.max(0), color=C_PROX, alpha=0.18, lw=0)
        bot.plot(r, D.mean(0), color=C_PROX, lw=0.9)
        bot.set_xlabel("rodada")
        bot.set_xticks([0, 50, 100])
    lim = max(0.05, max(np.abs(cur[a][1] - cur[a][0])[:, 1:].max() for a in alphas) * 1.1)
    ax[1, 0].set_ylim(-lim, lim)
    comma(*ax.ravel())
    ax[0, 0].set_ylabel("acurácia global (%)")
    ax[1, 0].set_ylabel("Δ (p.p.)")
    h, l = ax[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=2, frameon=False, bbox_to_anchor=(0.5, 1.02))
    n = min(cur[a][0].shape[0] for a in alphas)
    fig.text(0.5, -0.06, f"Média de {n} sementes pareadas (5 a 14); faixa cinza: mínimo–máximo do FedAvg; "
             "faixa azul: mínimo–máximo de Δ = FedProx − FedAvg na mesma semente.",
             ha="center", color=MUTED, fontsize=6.5)
    out = FIGS / f"curvas_alpha_{dataset}.pdf"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print(f"[ok] {out.relative_to(HERE.parent)}")


def fig_mapa(dataset, a):
    if a is None:
        return
    sm = pd.DataFrame(a["summary"])
    sm = sm[sm.alg.str.startswith("mu=")].copy()
    sm["mu"] = sm.alg.str[3:].astype(float)
    mus = sorted(sm.mu.unique())
    alphas = [x for x in ALPHAS if x in set(sm.alpha)]
    M = np.full((len(mus), len(alphas)), np.nan)
    for _, r in sm.iterrows():
        if r.alpha in alphas:
            M[mus.index(r.mu), alphas.index(r.alpha)] = r.d_acc
    lim = np.nanmax(np.abs(M))
    fig, ax = plt.subplots(figsize=(3.4, 1.9))
    ax.grid(False)
    im = ax.imshow(M, cmap=DIVERGING, norm=TwoSlopeNorm(0, -lim, lim), aspect="auto")
    for i in range(len(mus)):
        for j in range(len(alphas)):
            v = M[i, j]
            if np.isnan(v):
                continue
            ink = "white" if abs(v) > 0.6 * lim else INK
            ax.text(j, i, br(v), ha="center", va="center", fontsize=7, color=ink)
    ax.set_xticks(range(len(alphas)), [f"{x:g}".replace(".", ",") for x in alphas])
    ax.set_yticks(range(len(mus)), [f"{m:g}".replace(".", ",") for m in mus])
    ax.set_xlabel("α (Dirichlet)")
    ax.set_ylabel("μ")
    for s in ax.spines.values():
        s.set_visible(False)
    ax.tick_params(length=0)
    # marca o mu* escolhido
    if a.get("mu_star") in mus:
        i = mus.index(a["mu_star"])
        ax.add_patch(plt.Rectangle((-0.5, i - 0.5), len(alphas), 1, fill=False, ec=INK, lw=0.9))
    cb = fig.colorbar(im, ax=ax, fraction=0.05, pad=0.03)
    cb.set_label("Δ acurácia (p.p.)", color=INK)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=6.5, color=MUTED)
    comma(cb.ax)
    out = FIGS / f"mapa_mu_{dataset}.pdf"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print(f"[ok] {out.relative_to(HERE.parent)}")


def fig_deltas(dataset, b, d):
    if d is None:
        return
    delta = d.get("delta", 1.0)
    x = np.arange(len(ALPHAS))
    fig, ax = plt.subplots(figsize=(3.4, 2.3))
    ax.axhspan(-delta, delta, color="#ececec", lw=0, zorder=0)
    ax.axhline(0, color=MUTED, lw=0.6)
    ax.text(len(ALPHAS) - 0.55, delta, f"±δ = {br(delta, 0)} p.p.", ha="right", va="bottom",
            fontsize=6.5, color=MUTED)
    series = []
    if b is not None:
        bd = pd.DataFrame(b["deltas"])
        for strat, c, mk, lab, dx in (("fedavgm", C_AVGM, "s", "FedAvgM", -0.18), ("fedadam", C_ADAM, "D", "FedAdam", 0.18)):
            g = bd[bd.strategy == strat].set_index("alpha")
            idx = [i for i, a in enumerate(ALPHAS) if a in g.index]
            if not idx:
                continue
            gg = g.loc[[ALPHAS[i] for i in idx]]
            series.append((x[idx] + dx, gg.d_acc.to_numpy(), gg.d_acc_min.to_numpy(), gg.d_acc_max.to_numpy(),
                           c, mk, f"{lab} (bloco B, {int(gg.n_pairs.min())} sementes; mín.–máx.)"))
    dd = pd.DataFrame(d["results"]).set_index("alpha")
    idx = [i for i, a in enumerate(ALPHAS) if a in dd.index]
    gd = dd.loc[[ALPHAS[i] for i in idx]]
    lo = np.array([c[0] for c in gd.ci95]); hi = np.array([c[1] for c in gd.ci95])
    series.append((x[idx], gd.d_acc.to_numpy(), lo, hi, C_PROX, "o",
                   f"FedProx μ* = {d['mu_star']:g} (bloco D, {int(gd.n_pairs.min())} sementes; IC 95 %)".replace(".", ",", 1)))
    for xs, m, l, h, c, mk, lab in series:
        ax.errorbar(xs, m, yerr=[m - l, h - m], fmt=mk, ms=4, color=c, mec="white", mew=0.6,
                    elinewidth=1.0, capsize=0, label=lab, zorder=3)
    ax.set_xticks(x, [f"{a:g}".replace(".", ",") for a in ALPHAS])
    ax.set_xlim(-0.5, len(ALPHAS) - 0.5)
    ax.set_xlabel("α (Dirichlet)")
    ax.set_ylabel("Δ acurácia vs. FedAvg (p.p.)")
    comma(ax)
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.24), frameon=False, ncol=1, handletextpad=0.3)
    out = FIGS / f"deltas_{dataset}.pdf"
    fig.savefig(out, bbox_inches="tight")
    plt.close(fig)
    print(f"[ok] {out.relative_to(HERE.parent)}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dataset", default="fmnist", choices=["fmnist", "cifar10"])
    a = p.parse_args()
    FIGS.mkdir(exist_ok=True)
    A, B, D = (resumo(n, a.dataset) for n in ("blocoA", "blocoB", "blocoD"))
    fig_curvas(a.dataset, D)
    fig_mapa(a.dataset, A)
    fig_deltas(a.dataset, B, D)


if __name__ == "__main__":
    main()
