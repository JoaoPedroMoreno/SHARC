"""Build the campaign-07 beam concentration report from audited extracts."""
from pathlib import Path
import logging
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / '.venv/Lib/site-packages'))
import json
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Patch
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT

OUT = Path(__file__).resolve().parent


def fmt(value, digits=2):
    return f'{value:.{digits}f}'.replace('.', ',')


def label(row):
    return f'{int(row.altitude_km)} / {int(row.fs_height_m)} / {int(row.lf_pct)}'


def table(doc, headers, rows, widths):
    t = doc.add_table(rows=1, cols=len(headers))
    t.autofit = False
    for c, width in zip(t.columns, widths):
        c.width = Inches(width)
    for cell, title in zip(t.rows[0].cells, headers):
        cell.text = title
    repeat = OxmlElement('w:tblHeader')
    t.rows[0]._tr.get_or_add_trPr().append(repeat)
    for row in rows:
        for cell, text in zip(t.add_row().cells, row):
            cell.text = str(text)
    for ri, row in enumerate(t.rows):
        for cell, width in zip(row.cells, widths):
            cell.width = Inches(width)
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            props = cell._tc.get_or_add_tcPr()
            borders = OxmlElement('w:tcBorders')
            for edge in ['top', 'left', 'bottom', 'right']:
                e = OxmlElement('w:'+edge)
                for key, val in [('val', 'single'), ('sz', '4'), ('color', 'D9D9D9')]:
                    e.set(qn('w:'+key), val)
                borders.append(e)
            props.append(borders)
            shade = OxmlElement('w:shd')
            shade.set(qn('w:fill'), 'E6EDF2' if ri == 0 else 'FFFFFF')
            props.append(shade)
            margins = OxmlElement('w:tcMar')
            for edge in ['top', 'bottom', 'left', 'right']:
                e = OxmlElement('w:'+edge)
                e.set(qn('w:w'), '70')
                e.set(qn('w:type'), 'dxa')
                margins.append(e)
            props.append(margins)
            for p in cell.paragraphs:
                p.alignment = 1
                p.paragraph_format.space_after = Pt(0)
                p.paragraph_format.line_spacing = 1.05
                for r in p.runs:
                    r.font.size = Pt(9.5)
                    r.bold = ri == 0
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def main():
    data = pd.read_csv(OUT/'snapshots_criticos.csv')
    summary = pd.read_csv(OUT/'resumo.csv')
    assert len(summary) == 8 and not data.duplicated(['altitude_km','fs_height_m','lf_pct','snapshot_id']).any()
    plt.rcParams.update({'font.family':'DejaVu Serif', 'font.size':11,
        'xtick.direction':'in','ytick.direction':'in','xtick.top':True,'ytick.right':True})
    fig, axes = plt.subplots(2, 1, figsize=(8.4, 5.6), sharex=True)
    for ax, alt in zip(axes, [340, 525]):
        groups = [(20,20),(20,50),(40,20),(40,50)]
        for offset, col, color in [(-.16, 'top1_pct','#21618C'),(.16,'top1_3_pct','#A43D40')]:
            values = [data.loc[(data.altitude_km==alt)&(data.fs_height_m==h)&(data.lf_pct==lf),col].values for h,lf in groups]
            bp = ax.boxplot(values, positions=np.arange(4)+offset, widths=.24,
                whis=(5,95), showfliers=False, patch_artist=True,
                medianprops={'color':'black','linewidth':1.3})
            for patch in bp['boxes']:
                patch.set_facecolor(color)
                patch.set_alpha(.55)
                if col == 'top1_3_pct':
                    patch.set_hatch('//')
        ax.set_ylim(0,100)
        ax.set_ylabel('Participação (%)')
        ax.text(.02,.06,f'{alt} km',transform=ax.transAxes,ha='left')
        ax.grid(axis='y',alpha=.18)
        ax.set_xticks(range(4),[f'FS {h} m\nLF {lf}%' for h,lf in groups])
    fig.legend(handles=[Patch(facecolor='#21618C',alpha=.55,label='Top 1'),Patch(facecolor='#A43D40',alpha=.55,hatch='//',label='Top 1 a 3')],loc='upper center',ncol=2,frameon=False)
    fig.tight_layout(rect=(0,0,1,.94))
    fig.savefig(OUT/'participacao_top1_top3.png',dpi=350)
    plt.close(fig)

    doc = Document()
    doc.core_properties.title = 'Participação dos maiores feixes interferentes na campanha 07'
    doc.core_properties.subject = 'Top 1 e top 1 a 3 nos snapshots críticos antes do handover'
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Inches(8.5), Inches(11)
    sec.top_margin = sec.bottom_margin = Inches(.7)
    sec.left_margin = sec.right_margin = Inches(.75)
    normal = doc.styles['Normal']
    normal.font.name = 'Calibri'
    normal.font.size = Pt(11)
    normal.paragraph_format.space_after = Pt(7)
    normal.paragraph_format.line_spacing = 1.1
    for name in ['Title','Heading 1','Heading 2']:
        doc.styles[name].font.color.rgb = RGBColor(0,0,0)
    doc.styles['Title'].font.size = Pt(23)
    doc.styles['Heading 1'].font.size = Pt(15)
    doc.styles['Heading 1'].paragraph_format.space_before = Pt(12)
    doc.styles['Caption'].font.color.rgb = RGBColor(0,0,0)
    doc.styles['Caption'].font.bold = False
    doc.styles['Caption'].font.size = Pt(9.5)
    for border in list(doc.styles['Title'].element.iter(qn('w:pBdr'))):
        border.getparent().remove(border)
    foot = sec.footer.paragraphs[0]
    foot.alignment = 2
    foot.add_run('Campanha 07 | ')
    field = OxmlElement('w:fldSimple')
    field.set(qn('w:instr'), 'PAGE')
    foot._p.append(field)

    doc.add_paragraph('Participação dos maiores feixes interferentes', 'Title')
    doc.add_paragraph('Campanha 07 do TCC | Análise dos snapshots críticos anteriores ao handover')
    doc.add_heading('Síntese dos resultados',1)
    lo1,hi1 = summary.top1_pct_p50.min(), summary.top1_pct_p50.max()
    lo3,hi3 = summary.top1_3_pct_p50.min(), summary.top1_3_pct_p50.max()
    doc.add_paragraph(f'Foram analisados {len(data):,} snapshots críticos, identificados entre 80.000 realizações de oito cenários físicos. Antes de qualquer troca, a participação mediana do maior feixe varia de {fmt(lo1)}% a {fmt(hi1)}% entre os cenários. Os três maiores feixes, em conjunto, representam medianas de {fmt(lo3)}% a {fmt(hi3)}% da potência interferente agregada recebida pelo FS.'.replace(f'{len(data):,}',f'{len(data):,}'.replace(',','.')))
    doc.add_paragraph('Essas participações quantificam a concentração da interferência. Elas não representam a redução efetiva obtida pelo handover: uma reassociação preserva a célula atendida e substitui sua contribuição por outra, normalmente não nula.')
    doc.add_heading('Participações por cenário',1)
    doc.add_paragraph('Cenário = altitude orbital em km / altura FS em m / LF em %. Todas as médias e medianas abaixo atribuem o mesmo peso a cada snapshot crítico, e não a cada feixe.')
    headers = ['Cenário\nkm / m / %','N crítico','Top 1\nmédia %','Top 1\nmediana %','Top 1 a 3\nmédia %','Top 1 a 3\nmediana %']
    table(doc,headers,[[label(r),int(r.n_critical),fmt(r.top1_pct_mean),fmt(r.top1_pct_p50),fmt(r.top1_3_pct_mean),fmt(r.top1_3_pct_p50)] for r in summary.itertuples()],[1.35,.75,1.15,1.15,1.3,1.3])
    doc.add_paragraph('Top 1 significa o maior feixe interferente; top 1 a 3 significa a soma dos três maiores, e não somente o terceiro colocado. Feixes distintos podem pertencer ao mesmo satélite.')
    low = summary.query('altitude_km == 340 and fs_height_m == 20 and lf_pct == 20').iloc[0]
    high = summary.query('altitude_km == 340 and fs_height_m == 20 and lf_pct == 50').iloc[0]
    doc.add_paragraph(f'Em 340 km e FS de 20 m, o conjunto crítico com LF de 20% tem mediana top 1 a 3 de {fmt(low.top1_3_pct_p50)}%; com LF de 50%, de {fmt(high.top1_3_pct_p50)}%. Neste último grupo, a realização típica apresenta interferência mais distribuída entre feixes. A comparação é descritiva: os conjuntos selecionados como críticos são diferentes, portanto não isola um efeito causal do LF.')
    doc.add_heading('Como ler os números',1)
    doc.add_paragraph('Uma participação de 30%, por exemplo, significa que aquele conjunto de feixes responde por 30% da potência interferente total do snapshot, em mW. Não significa 30% da INR em dB nem uma redução de 30% na estatística INR20%. O ranqueamento é refeito separadamente para cada realização inicial.')

    doc.add_heading('Dispersão entre os snapshots críticos',1).paragraph_format.page_break_before = True
    doc.add_picture(str(OUT/'participacao_top1_top3.png'),width=Inches(6.9))
    doc.add_paragraph('Caixas: percentis 25 e 75; linha interna: mediana; hastes: percentis 5 e 95. Valores fora das hastes não são mostrados. São percentis da distribuição das participações, não intervalos de confiança bootstrap.',style='Caption')
    doc.add_heading('Quando poucos feixes dominam a interferência',1)
    table(doc,['Cenário\nkm / m / %','Top 1 > 50%\ndos mW totais','Top 1 a 3 > 50%\ndos mW totais','Feixes ativos\nmediana'],[[label(r),fmt(r.top1_pct_over50)+'%',fmt(r.top1_3_pct_over50)+'%',fmt(r.active_beams_median,0)] for r in summary.itertuples()],[1.55,1.8,2.1,1.55])
    doc.add_paragraph('As duas colunas centrais indicam a porcentagem dos snapshots críticos em que a participação ultrapassa metade da potência total. Uma mediana baixa não exclui realizações dominadas por poucos feixes; por isso, a distribuição e as frequências de dominância complementam a média.')

    doc.add_heading('Procedimento e validação',1).paragraph_format.page_break_before = True
    for text in [
        'Seleção: estado inicial step = 0 dos arquivos HO5, um por cenário físico. Foram verificados 10.000 snapshots em cada um dos oito cenários. A condição crítica é INR inicial estritamente maior que −6 dB. Snapshots inicialmente protegidos não entram nas estatísticas de participação deste documento.',
        'População: somente feixes ativos entram no somatório. Incluem-se todos os snapshots críticos, mesmo quando o HO5 não aceitou nenhuma reassociação ou não recuperou a proteção. Não se restringiu a análise às trocas bem-sucedidas.',
        'Cálculo: ordenar as contribuições individuais i em mW, da maior para a menor. A participação top 1 é 100 vezes a maior contribuição dividida pela soma de todas. A participação top 1 a 3 é 100 vezes a soma das três maiores dividida pela mesma soma total. As potências não são somadas em dBm.',
        f'Conferências: IDs e sementes coincidem com os registros de snapshots; cada estado inicial aparece uma única vez. A soma linear, convertida para INR com o ruído FS registrado na auditoria anterior, reproduz a INR inicial com erro máximo de {data.reconstructed_inr_error_db.max():.2e} dB. A participação top 1 também coincide com o resumo anterior, com tolerância absoluta de 10⁻¹² na fração.',
        'Integridade: tamanho e data de modificação das fontes foram conferidos antes e depois da leitura. Os extratos derivados têm hash SHA256; não foi recalculado o hash de todos os arquivos brutos. Não foram executadas simulações nem modificados outputs brutos.',
    ]:
        doc.add_paragraph(text)
    doc.add_heading('Interpretação e limites',1)
    high525 = summary.query('altitude_km == 525 and fs_height_m == 20 and lf_pct == 50').iloc[0]
    doc.add_paragraph(f'Com LF de 50% e FS de 20 m, a mediana top 1 a 3 é {fmt(high.top1_3_pct_p50)}% em 340 km e {fmt(high525.top1_3_pct_p50)}% em 525 km. Portanto, a hipótese de interferência amplamente distribuída não pode ser generalizada para todos os cenários de LF elevado. As distribuições são condicionadas à ocorrência de INR inicial acima de −6 dB.')
    doc.add_paragraph('O resultado permite discutir quanto da interferência inicial está concentrado nos primeiros candidatos ao handover. Uma participação elevada aumenta a parcela potencialmente influenciada por poucas trocas, mas não garante alternativa elegível, capacidade disponível ou grande redução ao trocar o satélite. Uma participação pequena indica que os demais feixes conservam parcela importante da interferência.')
    doc.add_paragraph('Uma concentração elevada nos snapshots críticos também não implica grande deslocamento da INR20%. A concentração descreve potências dentro de uma realização; a INR20% é um quantil entre realizações. A eficácia das trocas depende das contribuições substitutas e de quais realizações são deslocadas na distribuição.')
    doc.add_paragraph('Não foi calculado aqui o ganho causal de cada reassociação, a participação dos três maiores satélites nem a contribuição dos três primeiros feixes após as trocas. Também não se inferiu desempenho dos usuários. Os dados são anteriores à mitigação nos arquivos HO5; as distribuições não devem ser apresentadas como seis amostras independentes de HO5 a HO30.')
    doc.add_heading('Arquivos para reprodução',1)
    doc.add_paragraph('Origem: D:/SHARC_outputs/07_TCC2_DC_MSS_to_FS, nas oito pastas HO5. Foram lidos tcc2_links.delta.jsonl.gz e tcc2_snapshots.csv.gz. Os arquivos criticos_*.json registram os caminhos e as verificações das fontes.')
    doc.add_paragraph('Reprodução: analisar.py e gerar_documento.py. Dados: snapshots_criticos.csv e resumo.csv. Os percentis descritivos usam interpolação linear do pandas; não substituem o estimador de INR20% nem o bootstrap dos gráficos de margem.')
    doc.save(OUT/'contribuicao_top1_top3_campanha07.docx')
    print(OUT/'contribuicao_top1_top3_campanha07.docx')


if __name__ == '__main__':
    main()
