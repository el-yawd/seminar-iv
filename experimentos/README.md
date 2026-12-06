# Experimentos: FedAvg × FedProx sob heterogeneidade

Simulação com Flower + PyTorch: 100 clientes, 10 por rodada, sementes pareadas (na mesma
semente, todos os algoritmos têm a mesma partição, a mesma inicialização e os mesmos clientes
sorteados). O desenho está no capítulo de Metodologia (`elemtextuais/4-Metodologia.tex`);
o andamento, no de Desenvolvimento (`elemtextuais/5-Desenvolvimento.tex`).

## Situação dos blocos

| Bloco | O que é | Execuções | Situação | Máquina |
|---|---|---:|---|---|
| piloto | F-MNIST, semente 0, T = 20, sanidade μ = 0 | 10 | concluído | i5-1235U |
| G | gate da reformulação α × E (negativo, E = 2 mantido) | 18 | concluído | i5-1235U |
| A (F-MNIST) | (FedAvg + μ ∈ {0,01; 0,1; 1}) × 5 α × sementes 0–4 | 100 | concluído | `vostro-15-3515` |
| B (F-MNIST) | FedAvgM, FedAdam × 5 α × sementes 0–2 (SCAFFOLD não integrado) | 30 + 15 FedAvg | concluído e analisado (`analysis_bc.py`) | i5-1235U (`melchior`), em `results/blocoB/` |
| C (F-MNIST) | (FedAvg, FedProx μ*) × patológica/quantidade × sementes 5–14 | 40 | concluído e analisado (`analysis_bc.py`): equivalência nos dois tipos | `vostro-15-3515` |
| D (F-MNIST) | (FedAvg, FedProx μ*) × 5 α × sementes 5–14 | 100 | concluído e analisado (26/11) | `vostro-15-3515` |
| A–D (CIFAR-10) | os mesmos blocos com `--dataset cifar10` | 285 (B com FedAvg refeito) | a executar: `kaggle.ipynb` | Kaggle (T4) |
| microbench | custo do termo proximal, CPU de 1 *thread*, 30 repetições × 4 μ × 2 datasets (H4) | 240 | concluído e analisado (30/11): razão 1,07 no F-MNIST e 1,11 no CIFAR-10 | i5-1235U (`melchior`), CPU 0 |

**μ\* do F-MNIST = 0.01** (regra da Metodologia: o μ com maior acurácia média do FedProx
no bloco A). Foi 78,99 %, contra 78,96 % com μ = 0,1 e 78,35 % com μ = 1: empate prático com 0,1,
mas a regra foi aplicada como definida. Ver `results/blocoA_resumo.json` (`mu_star`, `mu_mean_acc`).

Os blocos `A2`, `D2` e `cifar` do `grid.py` são da reformulação descartada (`docs/plano-reformulacao.md`)
e não devem ser usados.

## Regra obrigatória: sementes inteiras por máquina

Os resultados **não são bit a bit iguais entre máquinas**: até 0,13 p.p. na mesma configuração
(Intel i5-1235U com Python 3.12 × AMD Ryzen 7 3700U com Python 3.13). Isso é da ordem das
diferenças que se quer medir. Na mesma máquina, a execução é determinística (FedProx com μ = 0
reproduz o FedAvg bit a bit). Portanto:

- todas as execuções de uma mesma semente (FedAvg e as variantes que serão comparadas com ele)
  rodam na **mesma máquina**;
- para dividir um bloco entre máquinas, use `--shard i/n`, que divide **por semente**;
- cada JSON registra a máquina (`env.host`, `env.cpu_model`), e o `analysis.py` só pareia
  execuções do mesmo `host`.

Consequência para o bloco B: ele é comparado ao FedAvg das sementes 0–2, e o do bloco A rodou na
`vostro-15-3515`. Como o B roda em outra máquina, ela refaz também esse FedAvg (15 execuções),
numa pasta separada para não sobrescrever o do bloco A:

```bash
../.venv/bin/python grid.py --block B --out results/blocoB   # 45 execuções: FedAvg, FedAvgM, FedAdam
```

Na pasta padrão (`results/`), o mesmo comando pula o FedAvg, que já existe, e roda só as 30 do B.

Feito em 25/11 no i5-1235U (`melchior`): as 45 execuções estão em `results/blocoB/`. As 30 de
FedAvgM e FedAdam foram feitas com o código de 18/11, que não grava `env.host` nem `env.cpu_model`;
as mudanças seguintes no código foram só nos metadados, no `--out` e no tipo dos índices da partição
patológica, sem efeito no cálculo da Dirichlet (uma delas, refeita com o código atual, reproduziu a
original bit a bit). Na análise do B, o pareamento é feito dentro de `results/blocoB/`, onde tudo vem
da mesma máquina: o `analysis_bc.py` atribui essas 30 ao `melchior` (`--b-host-missing`). O FedAvg
refeito no i5 ficou a até 0,01 p.p. do bloco A na `vostro-15-3515` (média das 5 últimas rodadas, por α).
Os blocos C e D usam sementes novas (5–14) e podem rodar em qualquer máquina, desde que cada
semente fique inteira em uma só.

## Ambiente

Python 3.12 ou 3.13.

```bash
python3 -m venv .venv
.venv/bin/pip install -r experimentos/requirements-cpu.txt --extra-index-url https://download.pytorch.org/whl/cpu
# GPU fora do Kaggle: pip install -r experimentos/requirements-gpu.txt (no Kaggle, o notebook usa o torch da imagem)
```

O dataset é baixado na primeira execução para `experimentos/data/` (fora do Git). Antes de
rodar um bloco numa máquina nova, vale repetir o teste de sanidade, que precisa dar resultado
bit a bit igual entre as duas execuções:

```bash
cd experimentos
../.venv/bin/python run.py --alpha 100 --strategy fedavg --seed 0 --rounds 20 --force
../.venv/bin/python run.py --alpha 100 --strategy fedprox --mu 0 --seed 0 --rounds 20 --force
# compare as colunas acc, loss e pids dos dois CSV em results/; depois: git checkout -- results/
```

## Como rodar

```bash
cd experimentos
../.venv/bin/python grid.py --block A                          # retomável: pula o que já tem JSON
../.venv/bin/python grid.py --block D --mu-star 0.01         # blocos C e D usam o mu*
../.venv/bin/python grid.py --block D --mu-star 0.01 --shard 0/2   # sementes 5, 7, 9, 11, 13
../.venv/bin/python grid.py --block A --dataset cifar10        # CIFAR-10
../.venv/bin/python run.py --help                              # uma execução isolada
```

Execuções longas: rode desacoplado do terminal e sem suspender a máquina, por exemplo
`setsid nohup systemd-inhibit --what=sleep:idle ../.venv/bin/python grid.py --block D --mu-star 0.01 >> ~/blocoD.log 2>&1 &`.
Uma execução interrompida não grava o JSON e é refeita na próxima chamada.

Tempo por execução (F-MNIST, T = 100, E = 2): ~14 min no Ryzen 7 3700U; o i5-1235U é ~1,45×
mais rápido. Tempo na T4 ainda não medido: `kaggle.ipynb` faz a sanidade na GPU e mede uma
execução.

## Resultados e análise

Cada execução grava, em `results/`, `<chave>.csv` (uma linha por rodada: acurácia, perda,
tempos, bytes, clientes sorteados) e `<chave>.json` (argumentos, métricas finais, acurácia local
por cliente, ambiente). A chave tem a forma
`fmnist_dirichlet_a0.1_fedprox_mu0.1_E2_s3_T100`.

```bash
../.venv/bin/python analysis.py                      # bloco A do F-MNIST → results/blocoA_resumo.json
../.venv/bin/python analysis.py --dataset cifar10 --name blocoA_cifar10
../.venv/bin/python analysis_bc.py                   # blocos B e C → results/blocoB_resumo.json, blocoC_resumo.json
../.venv/bin/python analysis_d.py                    # bloco D (H1) → results/blocoD_resumo.json
../.venv/bin/python microbench.py                    # custo (H4): coleta retomável + análise → results/microbench.csv, microbench_resumo.json
../.venv/bin/python microbench.py --analyze          # só a análise (recalcula o C_tau quando houver bloco D do CIFAR-10)
```

O `analysis.py` calcula as métricas da Metodologia (acurácia das últimas 5 rodadas,
instabilidade, P10 e DP locais, R_τ com censura), as diferenças pareadas com IC por *bootstrap*,
o μ*, a avaliação descritiva de H2 e a regra de ampliar T. A opção `--results` lê outra pasta
(por exemplo, `results/blocoB`). O `analysis_bc.py` analisa os blocos B
(descritivo, contra o FedAvg da mesma máquina em `results/blocoB`) e C (Wilcoxon pareado e TOST com
δ = 1 p.p.) e grava `results/blocoB_resumo.json` e `results/blocoC_resumo.json`. O `analysis_d.py`
analisa o bloco D (H1: Wilcoxon com Holm sobre os 5 α, TOST com δ = 1 p.p. e classificação de cada α
pela regra `eq:mapa` da Proposta) e grava `results/blocoD_resumo.json`. O `microbench.py` mede o tempo por época e a memória de pico com o `client.train` das simulações, em
1 *thread* e afinidade fixa em um núcleo P (`--cpu`, padrão 0; no i5-1235U, as CPUs 0–3 são núcleos P e
as 4–11, E), um processo por repetição e ordem embaralhada; compara com Mann-Whitney e razão das medianas
e calcula o C_τ com os R_τ do bloco D (o do CIFAR-10 espera `results/blocoD_cifar10_resumo.json`).
Rode com a máquina ociosa.

O `figures.py` gera, em `../figs/`, as figuras de um dataset a partir dos resumos e dos CSV:
`curvas_alpha_<ds>.pdf` (bloco D: curvas de FedAvg e FedProx μ* e Δ pareado por rodada, um painel por α),
`mapa_mu_<ds>.pdf` (bloco A: Δ médio α × μ, com o μ* marcado) e `deltas_<ds>.pdf` (Δ por α do FedProx μ*,
bloco D, contra FedAvgM e FedAdam, bloco B, com a margem ±δ do TOST).

```bash
../.venv/bin/python figures.py                    # F-MNIST
../.venv/bin/python figures.py --dataset cifar10  # depois das análises do CIFAR-10
```

No CIFAR-10, os resumos levam o dataset no nome (`blocoA_cifar10_resumo.json` etc.); o `analysis_bc.py`
faz isso sozinho quando `--dataset` não é `fmnist`, para não sobrescrever os resumos do F-MNIST.

## CIFAR-10 no Kaggle

`kaggle.ipynb` roda tudo do CIFAR-10 na T4 em sessões de até 12 h: validação μ = 0 ≡ FedAvg na GPU,
estimativa de tempo, bloco A (μ* e regra de T), D, C e B, análises e figuras. Cada sessão restaura o
`resultados_kaggle.zip` da sessão anterior (adicionada como entrada do notebook) e continua de onde parou.
Como cada sessão é uma máquina diferente, o notebook só inicia uma semente se ela couber no tempo que resta,
e o `kaggle_tools.py prune` apaga, no início da sessão, as sementes que ficaram pela metade ou com mais de uma
máquina (nunca roda no F-MNIST). `kaggle_tools.py status` mostra a situação por semente, e `budget --minutes X`
estima o tempo dos blocos. Para trazer os resultados: `unzip -n resultados_kaggle.zip -d experimentos/`.

Os demais scripts: `gate.py` (avaliação do bloco G), `analysis_piloto.py` e `fill_tables.py`
(piloto), `partition_stats.py` e `min_size_check.py` (verificação das partições).
