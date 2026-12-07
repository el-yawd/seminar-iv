"""Gera as tabelas de resultados do artigo (LaTeX) a partir dos resumos das análises.

    python latex_tables.py                    # F-MNIST
    python latex_tables.py --dataset cifar10  # CIFAR-10

Grava em ../elemtextuais/tabelas/:
  resultados_D_<ds>.tex  bloco D: FedAvg × FedProx mu* por alpha (média ± DP, Δ com IC 95 %,
                         p de Holm e do TOST, R_tau e classificação pela regra eq:mapa)
  resultados_C_<ds>.tex  bloco C: as mesmas colunas nas partições patológica e de quantidade
O texto inclui as do CIFAR-10 com \\IfFileExists, então o artigo compila antes de elas existirem.
"""
import argparse
import json
from pathlib import Path

from analysis_d import classify

HERE = Path(__file__).parent
OUT = HERE.parent / "elemtextuais" / "tabelas"
NAMES = {"fmnist": "Fashion-MNIST", "cifar10": "CIFAR-10"}
CELL = {"equivalente": "equiv.", "FedProx compensa": "compensa", "ganho com custo": "ganho c/ custo",
        "FedProx prejudica": "prejudica", "inconclusivo": "inconcl.", "ganho, custo a medir": "ganho"}


def n(x, nd=2, sign=False):
    """Número para dentro de $...$, com vírgula decimal."""
    s = f"{x:+.{nd}f}" if sign else f"{x:.{nd}f}"
    if float(s) == 0:
        s = s.replace("-", "+") if sign else s.replace("-", "")
    return s.replace(".", "{,}")


def p(x):
    return "$<0{,}001$" if x < 0.001 else f"${n(x, 3)}$"


def resumo(block, ds):
    f = HERE / "results" / (f"{block}_resumo.json" if ds == "fmnist" else f"{block}_{ds}_resumo.json")
    return json.loads(f.read_text()) if f.exists() else None


def rtau(r):
    if r.get("R_tau_avg") is None:
        return "--"
    k = r["n_uncensored_pairs"] if "n_uncensored_pairs" in r else None
    s = f"{r['R_tau_avg']:.1f}/{r['R_tau_prox']:.1f}".replace(".", ",")
    return s + (f" ({k})" if k is not None and k < r["n_pairs"] else "")


def row(label, r):
    lo, hi = r["ci95"]
    cell = r.get("cell")
    return (f"        {label} & ${n(r['acc_avg'])} \\pm {n(r['acc_sd_avg'])}$ & "
            f"${n(r['acc_prox'])} \\pm {n(r['acc_sd_prox'])}$ & "
            f"${n(r['d_acc'], 3, True)}$ $[{n(lo, 3)}; {n(hi, 3)}]$ & {p(r['p_holm'])} & "
            f"{p(r['p_tost'])} & {rtau(r)}" + (f" & {CELL.get(cell, cell)}" if cell else "") + r" \\")


def table(ds, block, rows, mu_star, label, what, note=""):
    has_cell = any(r.get("cell") for _, r in rows)
    cols = "@{}lcccccc" + ("l" if has_cell else "") + "@{}"
    head = (r"        Célula & FedAvg & FedProx & $\bar\Delta$ [IC 95\%] & $p_{\text{Holm}}$ & $p_{\text{TOST}}$ & "
            r"$R_\tau$ (Avg/Prox)" + (" & Classe" if has_cell else "") + r" \\")
    mu = f"{mu_star:g}".replace(".", "{,}")
    body = "\n".join(row(lab, r) for lab, r in rows)
    return rf"""% gerado por experimentos/latex_tables.py a partir de results/{block}*_resumo.json; não editar à mão
\begin{{table*}}[t]
    \centering\scriptsize
    \caption{{FedAvg $\times$ FedProx ($\mu^* = {mu}$) no {NAMES[ds]}, {what}, sementes 5 a 14. Acurácia global (\%) nas
    últimas 5 rodadas, média $\pm$ desvio padrão; $\bar\Delta$: FedProx $-$ FedAvg na mesma semente (p.p.); $p_{{\text{{Holm}}}}$:
    Wilcoxon bilateral com correção de Holm; $p_{{\text{{TOST}}}}$: equivalência com $\delta = 1$~p.p.; $R_\tau$: rodadas até
    $\tau$, média nos pares em que os dois algoritmos atingem o alvo (entre parênteses, quantos, se não forem todos).{note}}}
    \label{{{label}}}
    \setlength{{\tabcolsep}}{{4pt}}
    \begin{{tabular}}{{{cols}}}
        \toprule
{head}
        \midrule
{body}
        \bottomrule
    \end{{tabular}}
\end{{table*}}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default="fmnist", choices=list(NAMES))
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    d = resumo("blocoD", a.dataset)
    if d:
        rows = [(f"$\\alpha = {r['alpha']:g}$".replace(".", "{,}"), r) for r in d["results"]]
        f = OUT / f"resultados_D_{a.dataset}.tex"
        f.write_text(table(a.dataset, "blocoD", rows, d["mu_star"], f"tab:resD_{a.dataset}",
                           "bloco D (partição de Dirichlet)",
                           " Com $\\alpha \\leq 0{,}1$, $T = 200$ rodadas (regra de $T$); nos demais, $T = 100$."
                           if a.dataset == "cifar10" else ""))
        print(f"[ok] {f.relative_to(HERE.parent)}")
    else:
        print(f"[pula] bloco D do {a.dataset} sem resumo")
    c = resumo("blocoC", a.dataset)
    if c:
        lab = {"pathological": "Patológica ($k = 2$)", "quantity": "Quantidade"}
        for r in c["results"]:  # o resumo do C é anterior à regra eq:mapa; mesma classificação do D
            r.setdefault("cell", classify(r))
        rows = [(lab[r["partition"]], r) for r in c["results"]]
        f = OUT / f"resultados_C_{a.dataset}.tex"
        f.write_text(table(a.dataset, "blocoC", rows, c["mu_star"], f"tab:resC_{a.dataset}",
                           "bloco C (tipo de heterogeneidade)"))
        print(f"[ok] {f.relative_to(HERE.parent)}")
    else:
        print(f"[pula] bloco C do {a.dataset} sem resumo")


if __name__ == "__main__":
    main()
