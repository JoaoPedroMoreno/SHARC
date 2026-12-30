# Auditoria do clutter espacial e da figura de percentis

Data: 17/11/2026. Nenhuma simulacao, configuracao, figura ou resultado bruto foi alterado. Este arquivo e somente um relatorio novo; os calculos foram feitos em memoria, por leitura dos outputs e chamadas pontuais das funcoes existentes.

## 1. Escopo e evidencia

- Conferidos os 136 manifests e YAMLs executados em D:/SHARC_outputs/07_TCC2_DC_MSS_to_FS.
- Os hashes SHA-256 atuais de propagation_clutter_loss.py, propagation_p619.py, propagation_path.py, propagation_free_space.py, support/geometry.py, station_factory.py e station_manager.py coincidem com os registrados nas 136 execucoes.
- Os 68 casos FS20 usam low/60; os 68 casos FS40 usam mid/10. Todos usam 2155 MHz no FS.
- A tabela FOZ_2155_200m.csv atual coincide com o hash registrado nas 136 execucoes: 2a465958655f6415ab900740365d6d4fd151eebf04f6d453dc309bd071fb3045.
- Auditoria empirica AMOSTRAL: snapshots 1 a 1000 de cada um dos oito HO5, antes e depois das trocas. Sao 8000 snapshots e 6.569.308 enlaces ativos por estado, nao 16.000 realizacoes independentes.
- Os estados iniciais coincidem com os baselines correspondentes: 1000/1000 secondary_seed, realization_sha256 e baseline_links_sha256 iguais em cada cenario, e diferenca zero no INR inicial dos resumos.
- Isto NAO e um censo dos 10.000 snapshots, dos outros limites HO, nem de todas as distancias PBO. As proporcoes abaixo descrevem somente o recorte lido. Os primeiros snapshots nao foram selecionados por uma amostragem aleatoria adicional.
- Percentuais de elevacao sao ponderados por numero de enlaces, nao por potencia, nem pela media das proporcoes de cada snapshot. Cada feixe ativo conta uma vez; varios podem pertencer ao mesmo satelite.
- Estados intermediarios e candidatos rejeitados nao foram contados como novas observacoes.

## 2. Caminho de calculo comprovado

1. O FS e criado com x=y=0 e z=geometry.height, 20 ou 40 m. A altitude geografica de referencia de 200 m e outro parametro, utilizado na geometria orbital e atmosfera.
2. PropagationPath mascara estacoes inativas e caminhos abaixo do horizonte (0 graus). P.619 declara needs_antenna_gains=True, portanto nao deduplica os feixes que compartilham a posicao de um satelite. A unidade de sorteio e o caminho FEIXE ATIVO -> FS, nao um sorteio unico por satelite ou pelo receptor.
3. P.619 calcula distancia obliqua e elevacao geometrica local vista pelo FS. A elevacao aparente corrigida e usada em outros termos; o clutter recebe a elevacao geometrica.
4. Como imt.interfered_with=False, utiliza single_entry=False. Esse ramo chama o clutter espacial, apesar de haver somente um receptor FS.
5. O gerador de propagacao e inicializado pela seed geral e persiste entre snapshots. Existem separadamente as seeds secundarias de realizacao geometrica. Nao ha consulta a P10/P50/P90 predefinidos.
6. Em cada chamada, p1 e uniforme em [0,1), um elemento por caminho mascarado. Tambem se sorteia p2, que nao e utilizado no ramo espacial, mas avanca o gerador.
7. A interface real recebe MHz e fracao: internamente frequency/1000 e loc_percentage*100. O docstring informa unidades diferentes. Entram f=2,155 GHz, elevacao, altura FS e categoria low/mid. A distancia determina a forma do vetor no wrapper, mas nao entra nas equacoes espaciais.
8. Primeiro sao calculadas todas as perdas condicionais; depois aplica-se a mascara below_rooftop.
9. P.619 soma o resultado ao FSPL e aos demais termos. Nao existe truncamento global em zero nem conversao para modulo.

Referencias:
- [Criacao do FS](/C:/GitHub/SHARC/sharc/station_factory.py:1237).
- [Sementes de propagacao](/C:/GitHub/SHARC/sharc/simulation.py:162).
- [P.619: sem deduplicacao](/C:/GitHub/SHARC/sharc/propagation/propagation_p619.py:62), [geometria](/C:/GitHub/SHARC/sharc/propagation/propagation_p619.py:386) e [soma de perdas](/C:/GitHub/SHARC/sharc/propagation/propagation_p619.py:550).
- [Mascara de caminhos](/C:/GitHub/SHARC/sharc/propagation/propagation_path.py:70).
- [Wrapper de clutter](/C:/GitHub/SHARC/sharc/propagation/propagation_clutter_loss.py:92).

Trechos relevantes do wrapper:
```python
p1 = self.random_number_gen.random_sample(d.shape)
# ... calculo do nucleo espacial ...
num_ones = int(np.round(mult_1.size * below_rooftop / 100))
indices = self.random_number_gen.choice(mult_1.size, size=num_ones, replace=False)
mult_1.flat[indices] = 1
loss *= mult_1
```

## 3. below_rooftop, percentis e snapshots

Para N caminhos elegiveis, escolhem-se K=round(N*b) indices distintos, com b=0,60 ou 0,10. Cada caminho tem probabilidade marginal K/N de selecao, mas as selecoes NAO sao Bernoulli independentes: a quantidade total e fixa. Tampouco se sorteia um unico estado rooftop para todo o FS.

A sequencia e: sortear percentis -> calcular perda condicional -> sortear indices -> zerar os demais caminhos.

L_aplicado,j = Z_j * L_condicional(f, elevacao_j, p_j, h, ambiente).

Nao selecionados recebem zero, mesmo quando o valor condicional era negativo. Selecionados preservam integralmente o valor, incluindo negativos. Os 60%/10% nao sao pLoS, pFcLoS, P60/P10 nem um fator multiplicativo aplicado a toda perda.

No HO cocanal, [cochannel_handover.py](/C:/GitHub/SHARC/sharc/cochannel_handover.py:284) restaura o RNG para comparar candidatos e verifica que a populacao de caminhos permanece constante. Dentro do snapshot, as tentativas reutilizam percentis e mascara por indice de enlace. A geometria alterada modifica a perda com os mesmos sorteios. Nao ha novo clutter independente em cada tentativa. Entre snapshots nao ha persistencia de um mapa fisico de obstrucoes nem correlacao espacial explicita entre os enlaces.

P10/P50/P90 da figura sao quantis de NAO EXCEDENCIA do nucleo, escolhidos para ilustracao. A campanha amostra o continuo de percentis. O [gerador da figura](/C:/GitHub/SHARC/tools/generate_tcc_clutter_statistics.py:92) chama diretamente get_spatial_clutter_loss, ANTES da mascara.

Para geometria fixa, a distribuicao marginal efetiva e:
F_eff(l) = (1-b_eff)*1(l>=0) + b_eff*F_cond(l), com b_eff=K/N.

Como ha valores negativos, os zeros nao ficam necessariamente na extremidade inferior. Um quantil efetivo nao se obtem multiplicando o quantil condicional por 0,60 ou 0,10.

## 4. Equacoes e valores negativos

O nucleo calcula pLoS(elevacao,h,ambiente) e pFcLoS(f,elevacao,h,ambiente), em porcentagem. Para p=100*p1:

- NLoS, p>pLoS: L=max(mu+sigma*Phi^-1((p-pLoS)/(100-pLoS)),6).
- Fresnel desobstruido, p<=pFcLoS: L=-3,542 exp(-155,1*r)-1,06 exp(-6,342*r), r=p/pFcLoS.
- Regiao intermediaria: L=6*(p-pFcLoS)/(pLoS-pFcLoS).

mu=8,54+17,57 ln(1+(90-elevacao)/90)+f^0,63.
sigma=0,056+6,32 ln(1+(90-elevacao)/90)+f^0,19.
f esta em GHz.

As tabelas e equacoes de pLoS/pFcLoS estao em [propagation_clutter_loss.py](/C:/GitHub/SHARC/sharc/propagation/propagation_clutter_loss.py:159); os tres ramos comecam na linha 223.

O ramo Fresnel-clear e negativo por construcao, com limite inferior -4,602 dB em p=0. Nao e arredondamento. Quando aplicado, reduz a perda total e aumenta a potencia recebida comparada a remover apenas esse termo. E uma correcao relativa de propagacao, nao uma alteracao do ganho da antena. Sua adequacao normativa exige a fonte exata; nao se deve impor max(L,0) sem revisar o modelo.

## 5. Revisao normativa: confirmado e pendente

O nucleo usa altura, categoria ambiental e tres regimes, identificados no metodo como P.2108-2, secao 3.3; nao e simplesmente a formula espacial antiga de 2021. Existem referencias conflitantes a P.2108-0/-1 em outros comentarios.

As tabelas e equacoes inspecionadas coincidem com cl_p2108_3 da implementacao publica do autor Ivica Stevanovic/OFCOM, identificada como draft P.2108-2 e com faixa 0,5 a 100 GHz. Isso sustenta a identificacao da familia do modelo e a inclusao de 2,155 GHz, mas nao certifica equivalencia integral com a Revisao 2 de junho de 2026:
- [Repositorio do autor](https://github.com/eeveetza/Py2108).
- [Codigo inspecionado](https://raw.githubusercontent.com/eeveetza/Py2108/main/src/Py2108/P2108.py).

A [pagina oficial SG3/41](https://www.itu.int/md/R23-SG03-C-0041/en) lista a Revisao 2 em 30/06/2026 e informa acesso TIES. Seu conteudo integral nao foi obtido nesta auditoria. A conformidade exata com esse documento permanece pendente. below_rooftop e uma camada externa do SHARC, nao o argumento p do nucleo.

## 6. Elevacoes realmente observadas

Reconstrucao usando os satelites registrados e a posicao FS executada:
elevacao_FS = atan2(z_sat-h_FS, sqrt(x_sat^2+y_sat^2)), em graus.

As distancias sqrt(x_sat^2+y_sat^2+(z_sat-h_FS)^2) coincidiram exatamente com slant_range_m em todos os enlaces analisados. Nao se confundiu service_elevation_deg nem rx_offaxis_deg com a elevacao no FS.

O [filtro de 5 graus](/C:/GitHub/SHARC/sharc/topology/topology_imt_mss_dc.py:200) usa a referencia geografica central, a 200 m. A elevacao interferente considera a antena FS a 20/40 m acima dessa referencia. As rotinas geometricas usadas tambem sao distintas. Os poucos registros abaixo de 5 graus ficaram entre 4,998623 e 5 graus; nao ha uma populacao observada entre 0 e 3 graus nesse recorte.

O limite de 32 graus e de atendimento na CELULA, nao um corte da propagacao ate o FS. Aproximadamente 85-90% dos enlaces amostrados estao entre 5 e 32 graus no receptor vitima.

## 7. Recuperacao do clutter aplicado e efeito na INR

Nao sao exportados clutter_loss_db, o percentil sorteado ou o bit below_rooftop. Entretanto, os HO possuem dados suficientes para a reconstrucao residual:

L_clutter = path_loss_db - FSPL(distancia,2155) - L_gases(media(elevacao_aparente)) - L_spreading(elevacao_FS).

Esta expressao e especifica aos YAMLs/codigo conferidos:
- FS outdoor: building entry multiplicado por zero.
- diffraction_loss=0; polarization_mismatch_loss interno da P.619=0.
- A polarizacao de 3 dB do YAML e adicionada fora de path_loss_db, no acoplamento; nao se subtrai novamente aqui.
- Gases avaliados na MEDIA das elevacoes aparentes, como no codigo, nao separadamente por enlace.
- Tabela atmosferica com hash coincidente; utilizadas diretamente as funcoes existentes de FSPL, refracao e espalhamento.
- Zero numerico: |L_clutter|<=1e-8 dB. Residuos dos zeros foram da ordem de 1e-14 dB.
- Nos 16.000 estados auditados, todos os totais nao nulos coincidiram com round(N*b), sem discrepancia.
- INR20 reconstruida das contribuicoes coincidiu com os resumos antes/depois: diferenca maxima inferior a 3e-14 dB.

Remocao algebraica do clutter, mantendo enlaces, ganhos, potencias e ruido:
i_sem_clutter,j = i_salvo,j * 10^(L_clutter,j/10).
INR_sem_clutter = 10 log10(sum_j i_sem_clutter,j) - N_FS,dBm.

Isto NAO e uma nova campanha sem clutter. No estado final HO, preserva as associacoes escolhidas COM clutter; nao informa quais reassociacoes seriam escolhidas sem esse termo.

Estado inicial:
- FS20: 1.313.843 zeros, 1.944.399 negativos e 26.412 positivos; positivos em 0,8041% dos enlaces.
- FS40: 2.956.171 zeros, 328.217 negativos e 266 positivos; positivos em 0,00810% dos enlaces.
- Extremos por enlace: aproximadamente -4,602 a +41,535 dB.
- Diferenca de INR20 (com menos sem clutter): -0,0292 a +0,1360 dB no estado inicial; -0,0292 a +0,1635 dB no final HO5.
- Diferencas por snapshot no estado inicial: aproximadamente -0,528 a +3,547 dB. Pequeno efeito no quantil agregado nao implica efeito nulo em todos os snapshots.

Exemplo proximo do criterio, SOMENTE neste recorte: 340 km/FS20/LF20 teve INR20=-5,967742 dB com clutter e -6,063921 dB removendo o termo. Isso nao redefine a conformidade da campanha completa nem seus ICs; evidencia que pequenas diferencas podem importar perto de -6 dB.

Baseline/PBO nao possuem os arquivos detalhados de links/usuarios anteriormente removidos ou desativados. O baseline inicial foi recuperado por equivalencia comprovada com HO5. Nao foi estabelecida aqui uma distribuicao empirica completa de PBO nem dos outros limites HO. CSVs agregados de perdas/INR, isoladamente, nao identificam o clutter de cada caminho.

## 8. Tabelas do recorte

Cada linha representa 1000 snapshots. Zero/negativo/positivo referem-se a perda aplicada DEPOIS da mascara. INR20 usa quantil 0,8 com interpolacao linear do NumPy. Nao foi executado bootstrap.

### Estado inicial: equivalente ao baseline verificado

| Altitude (km) | FS (m) | LF (%) | Enlaces | <5 graus (%) | 5 a 32 graus (%) | >32 graus (%) | Minimo (graus) | Maximo (graus) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 340 | 20 | 20 | 583.770 | 0,0067 | 90,1586 | 9,8347 | 4,999325 | 87,160234 |
| 340 | 20 | 50 | 1.462.436 | 0,0072 | 90,1501 | 9,8426 | 4,999325 | 87,160234 |
| 340 | 40 | 20 | 583.770 | 0,0067 | 90,1615 | 9,8318 | 4,998623 | 87,160067 |
| 340 | 40 | 50 | 1.462.436 | 0,0072 | 90,1522 | 9,8406 | 4,998623 | 87,160067 |
| 525 | 20 | 20 | 353.317 | 0,0079 | 84,8343 | 15,1578 | 4,999910 | 89,150561 |
| 525 | 20 | 50 | 885.131 | 0,0069 | 84,8957 | 15,0974 | 4,999910 | 89,150561 |
| 525 | 40 | 20 | 353.317 | 0,0079 | 84,8343 | 15,1578 | 4,999377 | 89,150528 |
| 525 | 40 | 50 | 885.131 | 0,0069 | 84,8957 | 15,0974 | 4,999377 | 89,150528 |

| Altitude (km) | FS (m) | LF (%) | Zero | Negativo | Positivo | Minimo (dB) | Maximo (dB) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 340 | 20 | 20 | 233.519 | 344.916 | 5.335 | -4,599 | 41,535 |
| 340 | 20 | 50 | 584.973 | 863.961 | 13.502 | -4,600 | 40,509 |
| 340 | 40 | 20 | 525.405 | 58.310 | 55 | -4,598 | 36,554 |
| 340 | 40 | 50 | 1.316.189 | 146.114 | 133 | -4,600 | 33,212 |
| 525 | 20 | 20 | 141.307 | 209.790 | 2.220 | -4,602 | 38,523 |
| 525 | 20 | 50 | 354.044 | 525.732 | 5.355 | -4,601 | 40,727 |
| 525 | 40 | 20 | 317.968 | 35.324 | 25 | -4,596 | 30,860 |
| 525 | 40 | 50 | 796.609 | 88.469 | 53 | -4,598 | 37,038 |

| Altitude (km) | FS (m) | LF (%) | INR20 aplicado (dB) | INR20 sem clutter, geometria fixa (dB) | Diferenca (dB) | Mediana da diferenca por snapshot (dB) |
|---:|---:|---:|---:|---:|---:|---:|
| 340 | 20 | 20 | -5,967742 | -6,063921 | 0,096180 | 0,082834 |
| 340 | 20 | 50 | 3,540138 | 3,404105 | 0,136033 | 0,083146 |
| 340 | 40 | 20 | -6,043873 | -6,061770 | 0,017897 | 0,011434 |
| 340 | 40 | 50 | 3,486968 | 3,401465 | 0,085503 | 0,012181 |
| 525 | 20 | 20 | -9,972494 | -10,062956 | 0,090462 | 0,092641 |
| 525 | 20 | 50 | 1,024725 | 1,006894 | 0,017831 | 0,082059 |
| 525 | 40 | 20 | -10,095936 | -10,066751 | -0,029186 | 0,010524 |
| 525 | 40 | 50 | 1,006852 | 1,005883 | 0,000970 | 0,009859 |

### Estado final: HO5

| Altitude (km) | FS (m) | LF (%) | Enlaces | <5 graus (%) | 5 a 32 graus (%) | >32 graus (%) | Minimo (graus) | Maximo (graus) |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 340 | 20 | 20 | 583.770 | 0,0067 | 90,1651 | 9,8282 | 4,999325 | 87,160234 |
| 340 | 20 | 50 | 1.462.436 | 0,0072 | 90,1678 | 9,8250 | 4,999325 | 87,160234 |
| 340 | 40 | 20 | 583.770 | 0,0067 | 90,1687 | 9,8246 | 4,998623 | 87,160067 |
| 340 | 40 | 50 | 1.462.436 | 0,0072 | 90,1697 | 9,8231 | 4,998623 | 87,160067 |
| 525 | 20 | 20 | 353.317 | 0,0079 | 84,8380 | 15,1541 | 4,999910 | 89,150561 |
| 525 | 20 | 50 | 885.131 | 0,0069 | 84,9010 | 15,0921 | 4,999910 | 89,150561 |
| 525 | 40 | 20 | 353.317 | 0,0079 | 84,8388 | 15,1532 | 4,999377 | 89,150528 |
| 525 | 40 | 50 | 885.131 | 0,0069 | 84,9012 | 15,0919 | 4,999377 | 89,150528 |

| Altitude (km) | FS (m) | LF (%) | Zero | Negativo | Positivo | Minimo (dB) | Maximo (dB) |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 340 | 20 | 20 | 233.519 | 344.916 | 5.335 | -4,599 | 41,535 |
| 340 | 20 | 50 | 584.973 | 863.963 | 13.500 | -4,600 | 40,509 |
| 340 | 40 | 20 | 525.405 | 58.310 | 55 | -4,598 | 36,554 |
| 340 | 40 | 50 | 1.316.189 | 146.114 | 133 | -4,600 | 33,212 |
| 525 | 20 | 20 | 141.307 | 209.790 | 2.220 | -4,602 | 38,523 |
| 525 | 20 | 50 | 354.044 | 525.732 | 5.355 | -4,601 | 40,727 |
| 525 | 40 | 20 | 317.968 | 35.324 | 25 | -4,596 | 30,860 |
| 525 | 40 | 50 | 796.609 | 88.469 | 53 | -4,598 | 37,038 |

| Altitude (km) | FS (m) | LF (%) | INR20 aplicado (dB) | INR20 sem clutter, geometria fixa (dB) | Diferenca (dB) | Mediana da diferenca por snapshot (dB) |
|---:|---:|---:|---:|---:|---:|---:|
| 340 | 20 | 20 | -6,391932 | -6,504006 | 0,112074 | 0,082231 |
| 340 | 20 | 50 | 3,161878 | 2,998386 | 0,163492 | 0,081416 |
| 340 | 40 | 20 | -6,356675 | -6,377728 | 0,021053 | 0,011413 |
| 340 | 40 | 50 | 3,017141 | 2,999225 | 0,017916 | 0,013399 |
| 525 | 20 | 20 | -9,972494 | -10,062956 | 0,090462 | 0,092641 |
| 525 | 20 | 50 | 0,493151 | 0,436862 | 0,056289 | 0,082108 |
| 525 | 40 | 20 | -10,095936 | -10,066751 | -0,029186 | 0,010524 |
| 525 | 40 | 50 | 0,448440 | 0,436580 | 0,011860 | 0,009792 |


## 9. Utilidade da figura e recomendacao

As curvas descrevem corretamente o nucleo condicional, mas sao potencialmente enganosas como evidencia da perda efetiva ou da relevancia do clutter na campanha.

Valores calculados diretamente pelo nucleo, SEM mascara:
| Perfil | Elevacao | P10 (dB) | P50 (dB) | P90 (dB) | Cauda adicional |
|---|---:|---:|---:|---:|---|
| 20 m / low | 5 graus | -0,538499 | -0,035867 | -0,002389 | P99=26,507774 dB |
| 40 m / mid | 5 graus | -0,560495 | -0,043816 | -0,003425 | P99,9=26,052185 dB |
| Ambos | 90 graus | -0,562182 | -0,044479 | -0,003519 | P99=-0,001989 dB |

Em 5 graus, pFcLoS=93,64495% para 20/low e 99,52844% para 40/mid. Portanto P10/P50/P90 ja estao no ramo negativo, embora exista cauda positiva. A probabilidade marginal teorica de perda positiva apos a mascara, desprezando apenas o pequeno arredondamento K/N, e 3,813% e 0,04716% nesse angulo fixo. Nao confundir com as proporcoes empiricas integradas sobre os angulos.

Em 32 graus, pFcLoS e aproximadamente 99,99856% e 99,99997%. As curvas quase planas nao significam que o calculo de clutter esteja desativado.

A regiao com P90 alto em 0-3 graus nao corresponde aos angulos observados. A comparacao entre os paineis muda simultaneamente altura, categoria e selecao de aplicacao; nao isola somente o efeito da altura.

Recomendacao principal para interpretar a campanha: substituir a figura atual por:
1. Probabilidade de clutter positivo apos a mascara versus elevacao, para os dois perfis.
2. Distribuicao empirica da perda aplicada, explicitando massa em zero, valores negativos e cauda positiva, por ECDF com detalhe da cauda ou histograma adequado.

A distribuicao empirica de elevacoes pode aparecer em um painel de apoio ou no texto. Uma figura baseada nesta leitura precisa identificar o recorte de 1000 snapshots/cenario e o estado inicial/final.

Alternativa para manter uma figura puramente teorica na fundamentacao: manter dois paineis do nucleo, usar 5-90 graus como faixa principal, acrescentar P99/P99,9 e identificar claramente "quantis condicionais antes de below_rooftop". O trecho 0-5 graus pode ser detalhe contextual. Nao remover negativos nem multiplicar curvas por 60%/10%.

Nao concluir que "o clutter e nulo acima de 5 graus", que "a campanha usa apenas P10/P50/P90", ou que "a perda aplicada e sempre positiva". Apenas ampliar os pequenos valores negativos nao resolve a falta de representacao da cauda.

## 10. Texto sugerido

"Os percentis por localizacao descrevem a distribuicao condicional do modelo espacial, antes da selecao de aplicacao de clutter. Na implementacao utilizada, essa selecao preserva o valor calculado em uma fracao parametrizada dos caminhos interferentes e atribui perda nula aos demais. O ramo associado a desobstrucao da zona de Fresnel pode produzir correcoes negativas, preservadas na composicao da perda total. Assim, quantis proximos de zero nao excluem perdas positivas na cauda da distribuicao, nem demonstram, isoladamente, efeito desprezivel sobre a interferencia agregada."

## 11. Outputs consultados

Raiz: D:/SHARC_outputs/07_TCC2_DC_MSS_to_FS.
Arquivos detalhados: tcc2_links.delta.jsonl.gz. Resumos/parametros: tcc2_snapshots.csv.gz, tcc2_manifest.json e tcc2_executed_config.yaml.
Tambem consultados os resumos dos baselines correspondentes e os manifests/configuracoes dos 136 casos.

- output_tcc2_SA_noPY_340km_FS20m_LF20_Azi90_HO5_2026-11-08_01
- output_tcc2_SA_noPY_340km_FS20m_LF50_Azi90_HO5_2026-11-08_01
- output_tcc2_SA_noPY_340km_FS40m_LF20_Azi90_HO5_2026-11-09_01
- output_tcc2_SA_noPY_340km_FS40m_LF50_Azi90_HO5_2026-11-10_01
- output_tcc2_SA_noPY_525km_FS20m_LF20_Azi90_HO5_2026-11-12_01
- output_tcc2_SA_noPY_525km_FS20m_LF50_Azi90_HO5_2026-11-13_01
- output_tcc2_SA_noPY_525km_FS40m_LF20_Azi90_HO5_2026-11-13_01
- output_tcc2_SA_noPY_525km_FS40m_LF50_Azi90_HO5_2026-11-14_01

