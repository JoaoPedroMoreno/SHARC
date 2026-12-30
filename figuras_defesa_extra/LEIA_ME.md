# Defesa do TCC | Figuras G a M

Figuras para Beamer 4:3, com fundo branco, em PDF vetorial e PNG de 4.320 pixels de largura. Nos slides, prefira o PDF com largura e altura máximas e keepaspectratio. Não há resultados de novas simulações.

## Origem e critérios

- Interferência: campanha 07. As margens vieram do cruzamento final em reports/desempenho_campanha08/compromisso.csv (10.000 snapshots por configuração utilizada). A ROC usa reports/risco_angular_campanha07/observacoes.csv e metricas_por_cenario.csv.
- Desempenho: campanha 08, 1.000 snapshots por configuração. Caminhos de origem em reports/desempenho_campanha08/inventario.csv. Fontes: tcc2_performance_users.csv.gz e tcc2_snapshots.csv.gz em D:/SHARC_outputs. As estimativas de grupos variáveis são as de grupos_pareados/csvs/metricas_grupos_completas.csv. Estilo de plot_grupos_pareados.py.
- G a L: LF 50%. Coorte de usuários ativos e atendidos na referência FS20. Não se contam pessoas únicas: cada registro é um par usuário/snapshot. Mesmo snapshot, semente, hash de população, usuário, feixe, célula, satélite primário e distância ao centro; para HO também se conferiu o hash de desempenho inicial. A identidade do grupo fixo é mantida entre larguras, não entre diferentes snapshots. Todos os integrantes usados continuaram com atendimento válido; isso não implica ausência de outage.
- Outage: SINR < −6 dB, sem usar o sinalizador bruto de −10 dB. Quantis pela inversa da CDF empírica, sem interpolação. O P5 é agrupado por registro, não a média dos P5 por snapshot. Para G e J: bootstrap de 10.000 repetições, semente 20260727, reamostrando snapshots completos com os mesmos pesos nas comparações pareadas. IC95% pontuais pelos percentis 2,5 e 97,5; sem correção para múltiplas comparações.
- A validação é contra as tabelas finais do repositório e os números fornecidos no pedido, não uma revisão de um PDF do TCC. As análises adicionais não substituem os resultados originais.

## G. Outage e composição do grupo

A curva variável reproduz os afetados de cada largura; a fixa acompanha os registros do PBO10. O outage em PBO10 é 20,187% em 340 km e 24,155% em 525 km. Em PBO100:

| Altitude | Variável | Fixo | IC95% fixo | Primeira largura testada ≤ 5% (fixo) |
|---|---:|---:|---:|---:|
| 340 km | 8,8946% | 0,5142% | 0,328 a 0,714% | 50 km: 2,876% |
| 525 km | 14,7829% | 3,2499% | 2,535 a 3,981% | 80 km: 3,469% |

Os limites superiores do IC nessas primeiras larguras são 3,337% e 4,218%. Os grupos fixos têm 5.251 e 2.277 registros. A queda não é só composição: ocorre dentro de um grupo imutável. Mas os grupos das larguras maiores incluem novos afetados, que não tiveram a mesma recuperação. O limite não é atingido pelo conjunto variável até 100 km. Não se infere a largura exata entre pontos.

## H. Recuperação no grupo fixo

A variação máxima absoluta individual da SNR foi zero em todas as larguras. Reconstruiu-se I+N somando interferência e ruído em mW e verificando a identidade SINR = S − (I+N) em dB. A média das diferenças em dB entre PBO10 e PBO100 foi +3,4633 e +2,4362 dB para SINR e o oposto para I+N. Os dois valores solicitados correspondem a essa média, não a 10 log10 da razão entre médias em mW (−5,1924 e −3,7484 dB, coluna db_ratio_linear_means). O sinal desejado dos já afetados continua reduzido; a expansão reduz também potência interferente de outros feixes. Não se atribui a recuperação a um interferente específico.

## I. Cauda do PBO60

525 km, 15.697 registros afetados. P5 da SINR: −2,43489 para −10,96885 dB. P5 da eficiência: 0,52123 para 0 bit/s/Hz. Após PBO, 6,95037% ficaram abaixo de −10 dB e a mesma proporção apresentou eficiência zero. Como mais de 5% têm valor zero, o P5 é nulo. Outage a −6 dB: 0,17838% para 18,75518%. O limite do modelo e o de análise são diferentes.

## J. Reassociados no HO30

| Altitude | Registros | Mediana antes → depois (dB) | Outage antes → depois | Diferença em p.p. [IC95%] |
|---|---:|---:|---:|---:|
| 340 km | 19.043 | 4,82684 → 1,72244 | 0,13128% → 0,06827% | −0,06302 [−0,12250; −0,00521] |
| 525 km | 10.221 | 4,54240 → 1,89542 | 0,26416% → 0,09784% | −0,16632 [−0,27839; −0,06012] |

A queda de 3,1044 e 2,6470 dB é diferença entre medianas. O HO apresenta CDF menor em −6 dB, mas maior no trecho central. Não há dominância uniforme. Em 340 km a troca de ordem principal fica entre −5,0064 e −4,9996 dB, além de uma inversão no extremo inferior com pouquíssimos registros. Em 525 km ocorrem três inversões próximas entre −3,604 e −3,590 dB. J_cruzamentos.csv lista todos os pares de saltos observados com sinais opostos, ignorando igualdades, sem estimar raízes por interpolação. Os IC são da diferença pareada, não das curvas completas.

## K. Transições exploratórias

| Altitude | Fora em ambos | Saíram | Entraram | Em outage em ambos |
|---|---:|---:|---:|---:|
| 340 km | 19.007 (99,811%) | 23 (0,121%) | 11 (0,058%) | 2 (0,011%) |
| 525 km | 10.187 (99,667%) | 24 (0,235%) | 7 (0,068%) | 3 (0,029%) |

Medianas das variações individuais (HO30 menos referência); distância oblíqua derivada de desired_path_loss_db pela inversa da FSPL do SHARC: d[km] = 10^((L[dB]+27,55)/20) / 2155 / 1000. Ver sharc/propagation/propagation_free_space.py:94. Não é a distância ao centro da célula.

| km | Transição | Elevação (°) | Distância (km) | S (dB) | I (dB) | SNR (dB) | SINR (dB) |
|---|---|---:|---:|---:|---:|---:|---:|
|340|Saíram|−33,59|+144,89|+2,04|+0,02|+2,04|+1,57|
|340|Entraram|−21,34|+161,06|−1,30|+1,60|−1,30|−2,21|
|525|Saíram|−35,35|+242,36|+2,16|+0,01|+2,16|+2,16|
|525|Entraram|−15,09|+153,48|−0,62|+0,80|−0,62|−0,94|

Em todas as 47 saídas houve aumento do sinal desejado. Em 8/23 e 10/24 houve também redução da interferência; nenhuma recuperação veio só da redução de I. O ganho TX desejado aumentou em mediana 5,42 e 5,01 dB nas saídas, apesar do maior percurso. Nas 18 entradas houve aumento de I, combinado em 15 casos com ausência de melhora do sinal. Associação observacional em grupos muito pequenos, não uma regra geral nem efeito causal isolado. K_individuais.csv contém os registros, não apenas as medianas.

## L. Compromisso em 525 km

| km | M FS20 (dB) | M FS40 (dB) | P5 global | P5 afetados | Outage global (%) | Outage afetados (%) | Afetados (%) |
|---:|---:|---:|---:|---:|---:|---:|---:|
|50|−0,368706|−0,286499|0,438004|0|0,538903|19,692694|1,441143|
|60|+0,174371|+0,256379|0,435798|0|0,586241|18,755176|1,773410|
|70|+0,355719|+0,454579|0,433619|0|0,624766|17,487005|2,130080|
|100|+0,676687|+0,790251|0,427334|0|0,728932|14,782881|3,249575|

P5 em bit/s/Hz. Valores sem arredondamento de apresentação no CSV L. PBO60 é a primeira largura testada com o IC da margem inteiramente positivo nas duas alturas: [0,038; 0,309] e [0,138; 0,390] dB. As margens são da campanha 07; o desempenho PBO é comum às duas alturas, da campanha 08. Não há bootstrap conjunto entre campanhas.

No grupo fixo dos 15.697 afetados pelo PBO60, o outage cai de 18,755% para 16,003% em PBO70 e 7,925% em PBO100. O P5 passa de zero para zero e 0,19939 bit/s/Hz. O benefício para quem já tinha potência reduzida coexiste com a inclusão de novos afetados. A parcela afetada cresce e o P5 global cai; o outage global sobe. O P5 zero do grupo variável em PBO100 não se aplica ao grupo fixo do PBO60.

## M. ROC por cenário

Reutilização exclusiva da partição evaluation (5.000 snapshots por cenário). Evento: INR inicial > −6 dB. Indicador: mínimo de ψ_RX entre feixes ativos. Limiares mantidos: < 8,5° em 340 km e > 11° em 525 km. Não houve nova seleção. As oito AUCs e os pontos operacionais foram recalculados e confrontados com as tabelas finais. IC95% reutilizados da análise original, que reamostra snapshots com o sentido fixado. M_resumo.csv contém também contagens, FPR e TPR.

| LF | FS | 340 km: AUC [IC95%] | 525 km: AUC [IC95%] |
|---|---|---|---|
|20%|20 m|0,5417 [0,5206; 0,5620]|0,5811 [0,5583; 0,6033]|
|20%|40 m|0,5420 [0,5210; 0,5625]|0,5796 [0,5567; 0,6016]|
|50%|20 m|0,8124 [0,7994; 0,8253]|0,6105 [0,5939; 0,6263]|
|50%|40 m|0,8074 [0,7939; 0,8202]|0,6105 [0,5939; 0,6264]|

A discriminação é mais forte em 340 km/LF50%. As curvas por altura quase coincidem. Em 525 km o sentido inverso é empírico, não uma lei física. A análise não valida uma regra operacional universal.

## Reprodução

Na raiz do SHARC, com o ambiente do projeto, executar em ordem:

1. python -B figuras_defesa_extra/extrair.py
2. python -B figuras_defesa_extra/indicadores.py
3. python -B figuras_defesa_extra/figuras.py

A primeira etapa é a leitura dos brutos, sem simulação. A pasta pares é cache local gerado, dispensável se o objetivo for apenas redesenhar a partir dos CSVs (etapa 3). Os scripts usam as bibliotecas e rotinas originais de reports. Os arquivos individuais de cada curva estão em csvs; em G, outage é a série fixa, variable é a variável e n corresponde ao grupo fixo. Em M, os pontos de operação ficam em M_resumo e os extremos infinitos de threshold_deg representam os extremos matemáticos da ROC.
