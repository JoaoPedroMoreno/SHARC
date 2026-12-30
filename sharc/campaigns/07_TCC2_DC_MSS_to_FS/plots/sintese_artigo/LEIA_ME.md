# Campanha 07: figuras sinteticas

## Margens
- margem_handover_bootstrap: limite de HO, incluindo baseline em zero.
- margem_power_backoff_bootstrap: faixa geografica de PBO, baseline em zero.
Cada figura tem dois paineis (340/525 km), quatro curvas (FS20/40 x LF20/50)
e barras pontuais de IC95%. Linha continua LF20; tracejada LF50.
Bootstrap: 10000 reamostragens de snapshots com reposicao, tamanho N observado,
INR20 pela estatistica de ordem ceil(0.8*N), sem interpolacao. IC percentil
2.5/97.5%; M20=-6-INR20; extremos invertidos. Seed 20260727 por configuracao.
Reutilizados os caches validados contra SHA256 dos CSVs de snapshots.
Os quatro PBO parciais mantem N real no calculo/CSV, sem anotacao na figura.
ICs pontuais nao sao bandas simultaneas nem teste de diferenca entre curvas.

## Geometria do handover
- ho_custo_elevacao: elevacao antes menos depois, apenas trocas aceitas.
  Caixa Q1-Q3, mediana e hastes P5-P95; NAO intervalos de confianca.
- ho_mudanca_angulos: mediana da diferenca depois-antes em TX e RX, por troca aceita.
  Cada cenario e limite separados; quantis completos no CSV.
  Cada troca tem o mesmo peso; snapshots com mais trocas contribuem com
  mais eventos. Custo de elevacao e geometrico, nao perda medida de SINR UE.
- ho_geometria_snapshots_criticos: angulo minimo RX de interferentes ATIVOS,
  comparando INR inicial <= -6 e > -6. Caixas Q1-Q3, hastes P5-P95.
- ho_risco_angular_inicial: fracao com INR inicial > -6 por dez faixas
  aproximadamente equiprovaveis do angulo, separadas por cenario. Pontos no
  angulo mediano de cada faixa; ligacoes apenas guiam a leitura. IC95%
  Clopper-Pearson pontual disponivel no CSV, omitido na figura por legibilidade.
  Analise exploratoria, nao limiar operacional validado nem evidencia causal.

A analise inicial usa os 10000 estados anteriores a mitigacao de HO5 para
cada um dos oito cenarios, incluindo snapshots SEM HO. Nao mistura seis
limites para multiplicar amostras. Nao pressupoe pareamento com BASELINE.
O minimo inclui somente enlaces ativos registrados, nao todos os satelites
visiveis. Soma linear dos enlaces conferida contra INR inicial e ruido FS.

## Referencias de apresentacao
Margens: campanha 02, Script/plot_bootstrap_margin_figures.py.
Angulos: campanha PIBIC 04, analysis/final_figures/generate_final_figures.py
e figures/scripts/07_risk_features.py, lidos do commit anterior a a1a1a3e4.
Nao reutilizamos dados, limiares EESS, ajustes ROC ou conclusoes do PIBIC.

## Reproducao
Executar Scripts/plot_paper_results.py --stage all com Python, NumPy,
Matplotlib, pandas, SciPy e PyYAML. isal/orjson opcionais aceleram a leitura.
Para ajustes visuais posteriores, --stage render usa os CSVs derivados
ja validados, sem reler dados brutos nem recalcular o bootstrap.
Somente pos-processamento. Nenhuma simulacao, configuracao ou dado bruto alterado.
