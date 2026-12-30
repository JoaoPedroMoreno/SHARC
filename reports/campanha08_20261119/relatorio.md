# Campanha 08: andamento e previa de desempenho

Data da analise: 19/11/2026. Horario local de Brasilia.

## Escopo e preservacao dos dados

Leitura exclusiva dos outputs existentes em `D:/SHARC_outputs/08_TCC2_DC_MSS_performance`.
Nao foram executadas simulacoes, alterados algoritmos, modificados inputs ou escritos arquivos nos outputs brutos.
O script de auditoria esta em `C:/GitHub/SHARC/tmp/performance_report_20261119.py`.
Os unicos arquivos novos sao o script de pos-processamento e os derivados nesta pasta de relatorio.

O inventario considera a fila atual do desktop: 46 configuracoes LF50, e nao a antiga matriz geral de 136 inputs descrita no README da campanha.
O andamento do notebook/LF20 nao foi verificado nesta leitura. Nao extrapolar a previsao do desktop para a conclusao dos dois computadores.

## Andamento e previsao

Leitura final: 19/11/2026, 13h50. Ha 13 configuracoes completas, 12 em andamento e 21 ainda na fila. Foram comprometidos 22.298 de 46.000 snapshots (48,47%).

**Previsao central de conclusao do desktop: sabado, 21/11, aproximadamente 9h30. Restam cerca de 44 horas.**

A sensibilidade a uma variacao de +/-20% na velocidade coloca o termino entre aproximadamente 2h e 20h de 21/11. Isso NAO e um intervalo de confianca estatistico nem uma garantia. Supoe funcionamento continuo, ausencia de erros e a mesma fila.

A estimativa considera 12 execucoes simultaneas e a ordem atual dos inputs. Usa o progresso dos casos de 340 km desde a leitura de 18/11 as 18h14 e os tempos observados de baseline/HO10 em 525 km. Para tratamentos de 525 km ainda nao iniciados, o custo do HO e extrapolado pela razao de velocidades observada em 340 km; este e o principal componente ainda nao medido.

- PBO50-90 de 340 km: aproximadamente 15h40-16h20 de hoje, 19/11.
- HO10 de 525 km: aproximadamente 20h de hoje.
- HO de 340 km/FS40: conclusoes escalonadas entre hoje a noite e amanha, 20/11, perto de 12h20.
- Os casos de 525 km que entram nas vagas liberadas determinam o final do lote.

## Disponibilidade por grupo

| Grupo LF50% | Disponivel no momento | Situacao nesta analise |
|---|---|---|
| 340 km / FS20 baseline | 1000 snapshots | Analisado integralmente |
| 340 km / FS20 HO5,10,15,20,25,30 | Todos com 1000 snapshots | HO5 e HO30 analisados; intermediarios disponiveis, mas nao processados nesta previa |
| 340 km / FS20 PBO10,20,30,40,100 | Todos com 1000 snapshots | PBO10,40,100 analisados; PBO20 e PBO30 disponiveis, mas nao processados nesta previa |
| 340 km / FS20 PBO50-90 | 935-950 snapshots por caso | Parciais; nao incluidos nas metricas desta previa |
| 340 km / FS40 HO5-30 | 539-837 snapshots por caso | Parciais; nao incluidos nas metricas desta previa |
| 525 km / FS20 baseline | 1000 snapshots | Primeiros 500 usados para a comparacao pareada com HO10 |
| 525 km / FS20 HO10 | 602 snapshots | Primeiros 500 analisados |
| 525 km / FS20 demais HO e todos PBO | Sem outputs iniciados | 15 configuracoes na fila |
| 525 km / FS40 HO5-30 | Sem outputs iniciados | 6 configuracoes na fila |
| LF20 / notebook | Nao observado neste diretorio | Sem conclusao de andamento ou desempenho nesta leitura |

Baseline e PBO com FS40 nao pertencem a esta fila reduzida do desktop; nao foram contabilizados como configuracoes pendentes. As contagens exatas no instante da leitura estao em `inventario.csv`.

## Resultados completos: 340 km / FS20 / LF50%

Mesmos 1000 snapshots e mesmos 1.462.436 registros usuario-snapshot ativos e originalmente atendidos em cada linha. Nao houve usuario ativo sem atendimento no baseline deste conjunto.

| Configuracao | P5 SINR (dB) | Mediana SINR (dB) | Eficiencia media (bit/s/Hz) | Variacao da eficiencia media | Outage observado |
|---|---:|---:|---:|---:|---:|
| Baseline | -3,0300 | 5,2048 | 1,75771 | Referencia | 0% |
| HO5 | -3,0327 | 5,1853 | 1,75508 | -0,1496% | 0% |
| HO30 | -3,0477 | 5,0967 | 1,74388 | -0,7866% | 0% |
| PBO10 km | -3,0571 | 5,1773 | 1,75402 | -0,2101% | 0,0278% |
| PBO40 km | -3,1332 | 5,0830 | 1,74246 | -0,8674% | 0,1022% |
| PBO100 km | -3,2520 | 4,8552 | 1,71808 | -2,2548% | 0,1506% |

No conjunto avaliado nao houve perda da condicao de atendimento geometrico em nenhum dos tratamentos. O outage do PBO decorre da SINR, e nao equivale a usuarios descartados do banco ou a feixes inativos por LF.

### Incerteza das diferencas

| Tratamento | Variacao relativa da eficiencia media: IC95% | Diferenca de outage: IC95% (pontos percentuais) |
|---|---:|---:|
| HO5 | [-0,1551%; -0,1441%] | Nenhum evento observado; bootstrap degenerado em zero |
| HO30 | [-0,8158%; -0,7573%] | Nenhum evento observado; bootstrap degenerado em zero |
| PBO10 km | [-0,2178%; -0,2025%] | [0,0252; 0,0306] |
| PBO40 km | [-0,8825%; -0,8519%] | [0,0970; 0,1072] |
| PBO100 km | [-2,2804%; -2,2293%] | [0,1442; 0,1571] |

Sao ICs pontuais de cada tratamento contra baseline; nao sao bandas simultaneas nem IC da diferenca HO versus PBO. As quedas medias sao pequenas, mas seus ICs ficam abaixo de zero.

### Concentracao do impacto nos usuarios

| Tratamento | Registros diretamente afetados | Variacao media SINR nesses registros | Variacao media SNR nesses registros |
|---|---:|---:|---:|
| HO5 | 0,2493% reassociados | -1,9438 dB | -0,8109 dB |
| HO30 | 1,3021% reassociados | -2,3854 dB | -0,8687 dB |
| PBO10 km | 0,3591% com back-off | -9,6119 dB | -10,0000 dB |
| PBO40 km | 1,5881% com back-off | -8,3074 dB | -10,0000 dB |
| PBO100 km | 4,7656% com back-off | -6,2553 dB | -10,0000 dB |

Essas colunas descrevem subconjuntos diferentes, selecionados por cada tratamento. Nao sao comparacoes pareadas entre os grupos de afetados por HO e PBO.

O PBO100 melhorou a SINR de 95,2344% dos registros e piorou a de 4,7656%; a penalidade mais forte fica concentrada nos usuarios cujo feixe sofreu reducao de potencia. A melhora dos demais e coerente com menor interferencia intrassistemica. O SNR dos diretamente afetados cai exatamente 10 dB, enquanto a SINR pode cair menos porque a interferencia tambem muda.

No HO30, 71,6794% dos registros tiveram SINR menor e 17,9081% maior (tolerancia de 1e-6 dB). A maioria nao foi reassociada: o custo medio sobre toda a populacao foi de apenas -0,0699 dB, enquanto o grupo diretamente reassociado perdeu em media 2,3854 dB. A alteracao do padrao de interferencia afeta tambem usuarios de outras celulas. Contar somente a proporcao que piorou, sem a magnitude, levaria a uma interpretacao incompleta.

HO5 realizou em media 3,646 trocas por snapshot; HO30, 19,043. O limite configurado nao e uma quantidade obrigatoria de trocas.

**Interpretacao:** neste cenario, HO30 tem menor penalidade no P5, na eficiencia media e no outage observado que PBO40/PBO100. Frente a PBO10, HO30 perde mais eficiencia media, mas preserva melhor o P5 e nao apresentou outage. Nao ha uma ordenacao universal independente da metrica e da intensidade da mitigacao.

## Previa parcial: 525 km / FS20 / LF50%

Primeiros 500 snapshots comuns, com 444.317 registros usuario-snapshot originalmente atendidos; o pareamento foi validado. A comparacao NAO utiliza os 1000 snapshots do baseline contra os 500 de HO10.

| Configuracao | P5 SINR (dB) | Eficiencia media (bit/s/Hz) | Variacao da eficiencia media | Outage observado |
|---|---:|---:|---:|---:|
| Baseline, mesmos 500 snapshots | -3,2230 | 1,62655 | Referencia | 0% |
| HO10 | -3,2262 | 1,62352 | -0,1857% | 0% |

IC95% da variacao da eficiencia media: [-0,2092%; -0,1628%]. O HO10 reassociou 0,3606% dos registros de usuarios, com media de 3,204 trocas por snapshot. Entre os reassociados, a queda media de SINR foi 1,7875 dB; na populacao inteira, 0,0154 dB. Nao houve perda de atendimento observada.

Ainda nao ha resultados locais de PBO em 525 km para comparar seu custo com HO. Tambem nao ha neste recorte conclusao sobre HO30 em 525 km nem sobre o efeito da altura FS40.

## Metodologia desta previa

- 340 km / FS20 m / LF50%: baseline, HO5, HO30, PBO10, PBO40 e PBO100, utilizando os 1000 snapshots completos de cada configuracao.
- 525 km / FS20 m / LF50%: primeiros 500 snapshots comuns de baseline e HO10. O baseline esta completo; HO10 continua em andamento.
- Populacao fixada pelos usuarios ativos e atendidos no baseline. Inativos nao sao demanda perdida; usuarios em outage apos mitigacao permanecem na analise.
- Pareamento conferido por snapshot, semente, hash da populacao, IDs de usuario/feixe/celula, satelite inicial e distancia do UE ao centro da celula. Para HO, tambem foi conferido o hash do desempenho inicial.
- Os registros representam observacoes usuario-snapshot, nao esse numero de usuarios fisicos independentes.
- P5 e o quantil empirico de ordem `ceil(0.05*N)` dos registros da populacao definida, sem interpolacao. Medias sao ponderadas por registro de usuario, nao por snapshot.
- Outage: flag exportada, com SINR menor que -10 dB ou indisponibilidade de atendimento. Perda de atendimento e contabilizada separadamente.
- Eficiencia espectral: proxy do SHARC, baseada em `0.8*log2(1+SINR_linear)`, com corte abaixo de -10 dB e saturacao acima de 30 dB. Taxa e a proxy multiplicada pela banda alocada, nao goodput nem medida de trafego de pacotes.
- IC95% da variacao relativa da eficiencia media e da diferenca de outage: bootstrap pareado por snapshots completos, 10000 reamostragens com reposicao, seed 20260727, percentis 2.5 e 97.5. Todos os usuarios de cada snapshot sao mantidos juntos.
- Nao foi calculado IC do P5 nesta previa. Um bootstrap degenerado de outage quando nao ha eventos nao prova que a probabilidade real seja zero.

## Arquivos de evidencia

- `status.json`: contagens e previsao da fila no horario da leitura.
- `inventario.csv`: todos os outputs encontrados, snapshots comprometidos, horarios e estimativa individual dos casos em andamento.
- `performance_340.csv` e `performance_340.json`: metricas e ICs dos casos completos selecionados de 340 km.
- `performance_525.csv` e `performance_525.json`: comparacao parcial com 500 snapshots em 525 km.

## Limites da conclusao

O estudo de desempenho e diferente do de protecao do FS. As reducoes de INR da campanha 07 nao se convertem diretamente em perdas de SINR dos UEs.
Comparar HO30 e PBO100 nao significa comparar mitigacoes com a mesma eficacia de protecao: PBO100 reduz muito mais a INR20 do FS nos cenarios criticos analisados anteriormente.
A leitura de hoje nao oferece conclusao para LF20, para todas as alturas FS ou para todos os limites de HO e distancias PBO. Os casos disponiveis mas nao analisados numericamente abaixo devem ser distinguidos dos casos ainda nao simulados.
Os registros finais nao permitem reconstruir uma trajetoria temporal de desempenho nem medir latencia, interrupcao temporal do handover, BLER ou perda de pacotes.
O funcionamento e nao temporal; os resultados sao relativos as realizacoes estatisticas e ao modelo implementado.
