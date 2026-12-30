"""Extract literal SHARC excerpts into a self-contained LaTeX appendix."""
import ast
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
TEX = OUT / 'apendice_implementacao_handover.tex'
V2 = 'sharc/interference_aware_handover_v2.py'
CO = 'sharc/cochannel_handover.py'
TO = 'sharc/topology/topology_imt_mss_dc.py'
SOURCE_PATHS = [V2, CO, TO, 'sharc/simulation_downlink.py',
                'sharc/campaigns/07_TCC2_DC_MSS_to_FS/Scripts/generate.py',
                'sharc/campaigns/07_TCC2_DC_MSS_to_FS/Scripts/base_input.yaml',
                'sharc/campaigns/08_TCC2_DC_MSS_performance/Scripts/base_input.yaml']


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def find_function(tree, qualified):
    scope = tree
    for name in qualified.split('.'):
        matches = [node for node in scope.body
                   if isinstance(node, (ast.ClassDef, ast.FunctionDef)) and node.name == name]
        assert len(matches) == 1, qualified
        scope = matches[0]
    assert isinstance(scope, ast.FunctionDef)
    return scope


sources = {p: (ROOT/p).read_text(encoding='utf-8').splitlines(keepends=True)
           for p in SOURCE_PATHS if p.endswith('.py')}
before = {p: sha(ROOT/p) for p in SOURCE_PATHS}
manifest = []
parts = []


def listing(path, function, caption, label, start=None, end=None):
    lines = sources[path]
    node = find_function(ast.parse(''.join(lines)), function)
    lo, hi = node.lineno, node.end_lineno
    if start:
        candidates = [i+1 for i in range(lo-1, hi) if lines[i].strip() == start]
        assert len(candidates) == 1, (function, start, candidates)
        lo = candidates[0]
    if end:
        candidates = [i+1 for i in range(lo-1, hi) if lines[i].strip() == end]
        assert len(candidates) == 1, (function, end, candidates)
        hi = candidates[0]
    text = ''.join(lines[lo-1:hi])
    assert text.isascii(), 'Listings are expected to contain ASCII source only'
    assert '\\end{lstlisting}' not in text
    parts.append('\n\\noindent\\textbf{Origem:} '
                 '\\texttt{\\detokenize{'+path+'}}.\\par\n'
                 '\\noindent\\textbf{Função:} '
                 '\\texttt{\\detokenize{'+function+'}}; linhas '
                 f'{lo}--{hi}.\\par\n'
                 '\\begin{lstlisting}[style=tccHandoverPython,firstnumber='
                 f'{lo},caption={{{caption}}},label={{{label}}}]\n'
                 +text+'\\end{lstlisting}\n')
    manifest.append(dict(path=path,function=function,first_line=lo,last_line=hi,
                         label=label,source_sha256=before[path],
                         excerpt_sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),text=text))


def prose(text):
    parts.append(text+'\n')


prose(r'''% Arquivo UTF-8 para UnBTeX/abnTeX2. Nao e um documento autonomo.
% Dependencia no PREAMBULO do documento principal (se ainda nao carregada):
%   \usepackage{listings}
% Nao requer minted, shell-escape, arquivos Python ou caminhos locais.
% Inclusao como PRIMEIRO apendice (a letra A e atribuida pela classe):
%   \begin{apendicesenv}
%   \partapendices
%   \include{apendice_implementacao_handover}
%   \end{apendicesenv}
% Se apendicesenv ja existir, adicionar apenas o include dentro dele.
% Nao incluir \appendix ou redefinir o contador chapter neste arquivo.
% Os numeros a esquerda sao as linhas ORIGINAIS dos arquivos Python.
% As quebras visuais de linhas longas nao alteram o codigo transcrito.

\chapter{Implementação do algoritmo de handover}
\label{ap:implementacao_handover}

\begingroup
\renewcommand{\lstlistingname}{Código}
\lstdefinestyle{tccHandoverPython}{
  language=Python,
  basicstyle=\ttfamily\footnotesize,
  keywordstyle=\bfseries,
  commentstyle=\itshape,
  stringstyle=\ttfamily,
  numbers=left,
  numberstyle=\tiny\ttfamily,
  stepnumber=1,
  numbersep=8pt,
  numberblanklines=true,
  columns=fullflexible,
  keepspaces=true,
  showstringspaces=false,
  showspaces=false,
  showtabs=false,
  tabsize=4,
  breaklines=true,
  breakatwhitespace=false,
  breakautoindent=true,
  breakindent=1em,
  frame=tb,
  framerule=0.3pt,
  framesep=5pt,
  xleftmargin=3em,
  framexleftmargin=0.3em,
  captionpos=t,
  aboveskip=0.8\baselineskip,
  belowskip=0.8\baselineskip,
  mathescape=false,
  texcl=false
}

Este apêndice apresenta os trechos essenciais da implementação do
\textit{handover} não temporal utilizada no modo cocanal
\texttt{COCHANNEL\_INR}. As transcrições preservam o código da cópia
consultada do SHARC, inclusive nomes, comentários e indentação. São
fragmentos de funções existentes, não um programa independente; os
trechos omitidos não são substituídos por pseudocódigo.

A entrada ocorre em
\texttt{\detokenize{SimulationDownlink.calculate_external_interference}},
no arquivo \texttt{\detokenize{sharc/simulation_downlink.py}}, que chama
\texttt{\detokenize{CochannelHandover.run}} para esse modo de avaliação.
Essa rotina obtém as contribuições iniciais com
\texttt{\detokenize{self.physical(advance_rng=True)}} e fornece ao
controlador \texttt{\detokenize{run_inr_handover}} os métodos
\texttt{evaluate}, \texttt{apply} e \texttt{record_step}.
O procedimento atua dentro de um único \textit{snapshot}, sem modelar
deslocamento temporal entre as reassociações.

\section{Identificação dos maiores interferentes e controle da busca}
\label{sec:ap-ho-selecao}

As contribuições individuais são armazenadas em potência linear (mW).
A ordenação é decrescente, com desempate pelo identificador do feixe.
O conjunto dos \texttt{top\_k} maiores contribuintes é fixado no estado
inicial. A cada iteração, a ordem dos integrantes ainda pendentes é
avaliada novamente com as potências atualizadas; novos feixes não são
adicionados ao conjunto inicial.''')

listing(V2,'select_triggered_links','Ordenação inicial dos maiores contribuintes.',
        'lst:ho-ranking',end='return ranked[:top_k]')
prose(r'''O gatilho cocanal é a INR agregada superior ao limiar configurado,
igual a $-6$~dB nos parâmetros-base consultados. O contador
\texttt{accepted} limita reassociações efetivamente aceitas, enquanto
\texttt{processed\_cells} impede uma segunda investigação da mesma
célula no \textit{snapshot}. A busca termina ao alcançar a proteção,
atingir o limite de trocas ou esgotar o conjunto pendente.''')
listing(V2,'run_inr_handover','Gatilho por INR, condições de parada e seleção da próxima célula.',
        'lst:ho-controle',start='powers = dict(link_powers)',end='attempts += bool(candidates)')
prose(r'''Nos geradores da campanha do TCC, \texttt{top\_k} e
\texttt{max\_handovers\_per\_snapshot} recebem o mesmo limite do caso
simulado (5, 10, 15, 20, 25 ou 30). Isso não obriga a execução desse
número de trocas. O contador \texttt{attempts} é incrementado quando a
célula possui ao menos um candidato efetivamente avaliado; ele não
equivale ao número de satélites percorridos no laço.''')

prose(r'''\section{Satélites candidatos e restrições de atendimento}
\label{sec:ap-ho-candidatos}

Durante a preparação geométrica do \texttt{SERVICE\_GRID}, a população
de candidatos combina a elegibilidade espacial da malha com a condição
\texttt{sat\_is\_active\_if}. Não se trata de admitir indiscriminadamente
todos os satélites da constelação.''')
listing(TO,'TopologyImtMssDc.get_satellite_pointing','Interseção das condições de elegibilidade dos satélites.',
        'lst:ho-populacao',start='# Handover targets must satisfy both existing notions of',
        end='candidate_elevations = all_elevations[:, candidate_mask]')
prose(r'''Para a célula examinada, o satélite servidor atual é excluído da
busca. Cada alternativa deve atender à elevação mínima de serviço
tanto no centro da célula quanto na posição do usuário, respeitar a
perda máxima de elevação permitida e, quando configurado, o limite de
feixes ativos por satélite. A associação direta entre índice do feixe e
índice do usuário corresponde à configuração validada com
\texttt{k=k\_m=1}.

Nos arquivos-base das campanhas 07 e 08 consultados,
\texttt{max\_active\_beams\_per\_satellite} é \texttt{null}, portanto
não há teto de capacidade ativo nessa verificação; a perda máxima
permitida de elevação é $90^\circ$. A existência dessas verificações no
código não significa que limites mais restritivos tenham sido aplicados
às simulações.''')
listing(CO,'CochannelHandover.evaluate','Verificação das restrições para cada satélite alternativo.',
        'lst:ho-elegibilidade',end='reason = "USER_SERVICE_ELEVATION"')

prose(r'''\section{Avaliação física das alternativas}
\label{sec:ap-ho-avaliacao}

O fragmento seguinte continua a mesma função após a preparação dos
campos de registro, omitida por não participar da decisão. Para cada
candidato elegível, o código realiza uma reassociação temporária,
atualiza a geometria e recalcula as potências interferentes. O bloco
\texttt{finally} restaura o servidor original mesmo se a avaliação
falhar. A previsão completa é guardada para conferir a aplicação
posterior da alternativa escolhida.''')
listing(CO,'CochannelHandover.evaluate','Avaliação temporária do candidato e restauração da associação original.',
        'lst:ho-tentativa',start='if reason == "EVALUATED":',end='return result')
prose(r'''O cálculo físico usa os modelos de acoplamento do próprio SHARC e
os pesos de sobreposição espectral. O estado do gerador aleatório de
propagação é reproduzido nas avaliações para manter o pareamento dos
sorteios com o estado inicial; isso não congela as perdas dependentes
da geometria. O código também verifica a preservação da população de
caminhos de propagação. A parte final expressa cada contribuição em mW.''')
listing(CO,'CochannelHandover.physical','Reavaliação do acoplamento e das contribuições interferentes.',
        'lst:ho-fisica')

prose(r'''\section{Escolha da alternativa de menor interferência}
\label{sec:ap-ho-escolha}

A função de seleção recebe apenas as alternativas avaliadas, repete
as verificações indicadas abaixo e escolhe a menor contribuição
interferente individual. O desempate utiliza o identificador do
satélite. A redução é calculada pela razão entre potências lineares,
convertida para dB. Nos parâmetros-base consultados,
\texttt{min\_reduction\_db=0.0}; por isso, o controlador acrescenta uma
verificação de redução estrita antes de confirmar a reassociação.''')
listing(V2,'choose_minimum_interference_target','Seleção do satélite com menor contribuição interferente prevista.',
        'lst:ho-minimo')
prose(r'''De volta ao controlador, a função anterior é chamada com os
valores do enlace atual e os candidatos retornados por \texttt{evaluate}.
Os registros intermediários documentam a decisão. A troca somente é
contabilizada depois de \texttt{apply} confirmar sua aplicação; se
essa função retornar \texttt{None}, a tentativa não incrementa o limite
de trocas aceitas.''')
listing(V2,'run_inr_handover','Decisão, exigência de redução estrita e contabilização da troca aceita.',
        'lst:ho-aceitacao',start='decision = choose_minimum_interference_target(',
        end='record_step(accepted, powers)')

prose(r'''\section{Atualização dos enlaces e preservação da célula}
\label{sec:ap-ho-atualizacao}

A confirmação exige que a previsão reduza a soma de todas as
contribuições, além da redução individual. Depois da mudança de
servidor, a interferência é recalculada e comparada numericamente à
previsão. Se a melhor alternativa individual não reduzir o agregado,
\texttt{apply} retorna \texttt{None}; nesta implementação, não há uma
segunda busca pelo próximo melhor candidato da mesma célula.''')
listing(CO,'CochannelHandover.apply','Aplicação da reassociação e conferência da redução agregada.',
        'lst:ho-aplicacao')
prose(r'''A função de topologia chamada tanto nos ensaios temporários
quanto na aplicação definitiva modifica somente os campos dependentes
do satélite servidor. O centro da célula é usado para recalcular o
apontamento do feixe; a identidade e as coordenadas da célula não são
alteradas.''')
listing(TO,'TopologyImtMssDc.reassign_service_grid_rows','Atualização do satélite servidor mantendo a célula de serviço.',
        'lst:ho-geometria')
prose(r'''A sincronização abaixo reconstrói as antenas e os caminhos até
o sistema vítima a partir da topologia atualizada. Ela não sorteia
novas posições de usuários nem uma nova atividade dos feixes.''')
listing(CO,'CochannelHandover.sync_geometry','Sincronização das antenas e dos caminhos após a mudança de servidor.',
        'lst:ho-sincronizacao')
prose(r'''Quando o cálculo de desempenho está habilitado,
\texttt{CochannelHandover.performance} chama
\texttt{update\_service\_links} para atualizar os enlaces do transmissor
alterado até os usuários e recalcular a SINR. Na campanha dedicada à
interferência, essa etapa pode estar desabilitada; a reavaliação da
interferência recebida pelo FS continua sendo executada.

\section{Consolidação do estado final}
\label{sec:ap-ho-final}

Após cada troca aceita, o controlador retorna ao início do laço
apresentado no Código~\ref{lst:ho-controle}, usando as potências
recalculadas para verificar a parada e escolher o próximo integrante
do conjunto inicial. Ao término, o trecho abaixo recompõe também os
arranjos físicos que possam ter sido modificados por avaliações
rejeitadas e grava no objeto do sistema a interferência, o ruído e a
INR finais.''')
listing(CO,'CochannelHandover.run','Consolidação da interferência e da INR no receptor vítima.',
        'lst:ho-final',start='# Restore final physical arrays after rejected trials as well.',
        end='s.system.inr = s.system.rx_interference - s.system.thermal_noise')
prose(r'''A rotina completa ainda compara identificadores das células,
posições e atividade dos usuários, atividade dos feixes e associações
feixe--usuário antes e depois do procedimento, lançando uma exceção se
esses elementos forem alterados. Esses registros e verificações de
auditoria, assim como a escrita dos arquivos de saída, foram omitidos
das transcrições por não constituírem a regra de seleção de satélites.

\endgroup
''')

commit = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
document = '% Extracao: 2026-11-21. HEAD de referencia: '+commit+'\n'+''.join(parts)
TEX.write_text(document,encoding='utf-8',newline='\n')

# Verify the delivered listings against the original source, not just the builder.
saved = TEX.read_text(encoding='utf-8')
blocks = re.findall(r'\\begin\{lstlisting\}\[[^\n]*\]\n(.*?)\\end\{lstlisting\}',saved,re.S)
assert len(blocks)==len(manifest)
for extracted,entry in zip(blocks,manifest):
    assert extracted==entry.pop('text')
    current=(ROOT/entry['path']).read_text(encoding='utf-8').splitlines(keepends=True)
    assert extracted==''.join(current[entry['first_line']-1:entry['last_line']])
    assert hashlib.sha256(extracted.encode('utf-8')).hexdigest()==entry['excerpt_sha256']
labels=re.findall(r'\\label\{([^}]+)\}|label=\{([^}]+)\}',saved)
label_values=[a or b for a,b in labels]
assert len(set(label_values))==len(label_values)
assert set(re.findall(r'\\ref\{([^}]+)\}',saved)) <= set(label_values)
assert saved.count('\\begingroup')==saved.count('\\endgroup')==1
assert all(sha(ROOT/p)==h for p,h in before.items())
validation=dict(reference_commit=commit,extraction_date='2026-11-21',
                original_files_unchanged=True,literal_listings_verified=True,
                listing_count=len(manifest),source_line_count=sum(e['last_line']-e['first_line']+1 for e in manifest),
                tex_sha256=sha(TEX),source_sha256=before,listings=manifest,
                latex_compilation='not performed: no local TeX engine available',
                integration='listings in document preamble; include as first chapter inside apendicesenv')
(OUT/'verificacao_extracao.json').write_text(json.dumps(validation,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps({k:v for k,v in validation.items() if k not in ('source_sha256','listings')},indent=2))
print(TEX)
