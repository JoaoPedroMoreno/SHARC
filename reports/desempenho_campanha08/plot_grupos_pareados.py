"""Exactly two subgroup figures and one existing-global-summary figure."""
from grupos_pareados import DEST, OUT, save_csv, fingerprint
import json
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

BLUE, ORANGE = '#0072B2', '#D55E00'


def tidy(ax):
    ax.minorticks_on()
    ax.tick_params(which='both', direction='in', top=True, right=True)
    ax.grid(alpha=.18)


def export(fig, name, data, handles):
    fig.legend(handles=handles, loc='lower center', ncol=2, frameon=False,
               bbox_to_anchor=(.5, .005), fontsize=12)
    fig.tight_layout(rect=(0, .105, 1, 1))
    fig.savefig(DEST/(name+'.png'), dpi=400, bbox_inches='tight', pad_inches=.08)
    save_csv(DEST/'csvs'/f'{name}.csv', data)
    plt.close(fig)


def group_figure(data, tech):
    d = data[(data.technique == tech) & (data.fs_height_m == 20)]
    fig, axes = plt.subplots(4, 2, figsize=(10.8, 12.4))
    for row, (alt, lf) in enumerate([(340,20), (340,50), (525,20), (525,50)]):
        for col, metric in enumerate(['p5_se_bps_hz', 'outage_pct']):
            ax = axes[row, col]
            s = d[(d.altitude_km == alt) & (d.lf_pct == lf) & (d.metric == metric)]
            for group, color in [('afetados', BLUE), ('nao_afetados', ORANGE)]:
                g = s[s.group == group].sort_values('setting')
                x = g.setting.to_numpy()
                for stage, ls, marker in [('before', ':', None), ('after', '-', 'o')]:
                    ax.plot(x, g[stage], color=color, ls=ls, marker=marker, ms=3.5, lw=1.6)
                    ax.fill_between(x, g[stage+'_low'].to_numpy(), g[stage+'_high'].to_numpy(),
                                    color=color, alpha=.10 if stage == 'before' else .17, lw=0)
            ax.set_title(f'{alt} km | LF = {lf}%' + (' | FS = 20 m' if tech == 'HO' else ''))
            ax.set_xlabel(r'$D_{\mathrm{border}}$ (km)' if tech == 'PBO' else 'Limite de reassocia\u00e7\u00f5es')
            ax.set_ylabel('P5 da efici\u00eancia espectral\n(bit/s/Hz)' if col == 0 else 'Outage: SINR < -6 dB (%)')
            ax.set_xticks([10,30,50,70,90,100] if tech == 'PBO' else [5,10,15,20,25,30])
            if col == 1:
                ax.set_ylim(bottom=0)
            tidy(ax)
    affected = 'Feixes com PBO' if tech == 'PBO' else 'Reassociados'
    unaffected = 'Feixes sem PBO' if tech == 'PBO' else 'N\u00e3o reassociados'
    handles = [Line2D([], [], color=c, ls=ls, label=f'{label}: {stage}')
               for c, label in [(BLUE, affected), (ORANGE, unaffected)]
               for ls, stage in [(':', 'mesmos UEs na refer\u00eancia'), ('-', 'ap\u00f3s mitiga\u00e7\u00e3o')]]
    handles.append(Patch(facecolor='gray', alpha=.2, label='IC95%: bootstrap pareado por snapshot'))
    # CSV retains all requested metrics and FS40, not only displayed series.
    export(fig, '01_grupos_PBO' if tech == 'PBO' else '02_grupos_HO',
           data[data.technique == tech].assign(displayed_fs20=data[data.technique == tech].fs_height_m == 20), handles)


def global_figure():
    data = pd.read_csv(OUT/'metricas.csv')
    fig, axes = plt.subplots(2, 2, figsize=(11.5, 8.5))
    records = []
    for col, tech in enumerate(['PBO', 'HO']):
        for alt, color in [(340, BLUE), (525, ORANGE)]:
            for lf, ls in [(20, '-'), (50, '--')]:
                d = data[(data.altitude_km == alt) & (data.lf_pct == lf) & (data.fs_height_m == 20) &
                         ((data['mode'] == 'BASELINE') | data['mode'].str.startswith(tech))].copy()
                d['setting'] = d['mode'].str.extract(r'(\d+)')[0].fillna('0').astype(int)
                d = d.sort_values('setting')
                records.append(d.assign(technique=tech))
                for row, metric in enumerate(['p5_se_bps_hz', 'outage_pct']):
                    ax = axes[row, col]
                    ax.plot(d.setting, d[metric], color=color, ls=ls, marker='o', ms=3.5, lw=1.6)
                    ax.fill_between(d.setting.to_numpy(), d[metric+'_low'].to_numpy(),
                                    d[metric+'_high'].to_numpy(), color=color, alpha=.12, lw=0)
                    ax.plot(0, d.iloc[0][metric], 'D', color='black', ms=4)
        for row in range(2):
            ax = axes[row, col]
            ax.set_title(tech+' | FS = 20 m')
            ax.set_xlabel(r'$D_{\mathrm{border}}$ (km)' if tech == 'PBO' else 'Limite de reassocia\u00e7\u00f5es')
            ax.set_ylabel('P5 da efici\u00eancia espectral (bit/s/Hz)' if row == 0 else 'Outage: SINR < -6 dB (%)')
            if row == 1:
                ax.axhline(5, color='#CC3311', ls=':', lw=1.2)
                ax.set_ylim(-.1,5.4)
            tidy(ax)
    handles = [Line2D([], [], color=c, ls=ls, label=f'{alt} km | LF = {lf}%')
               for alt,c in [(340,BLUE),(525,ORANGE)] for lf,ls in [(20,'-'),(50,'--')]]
    handles += [Line2D([], [], color='black', marker='D', ls='None', label='Refer\u00eancia'),
                Line2D([], [], color='#CC3311', ls=':', label='Limite de outage: 5%'),
                Patch(facecolor='gray', alpha=.2, label='IC95% por snapshot')]
    export(fig, '03_panorama_global', pd.concat(records), handles)


def validate_report(d):
    assert len(d) == 1232 and d.paired_verified.all()
    assert (d.valid_bootstraps == 10000).all()
    np.testing.assert_allclose(d.after-d.before, d.delta, atol=1e-12)
    assert (d.delta_low <= d.delta_high).all()
    groups = d.drop_duplicates(['altitude_km','lf_pct','fs_height_m','mode','group'])
    for _, g in groups.groupby(['altitude_km','lf_pct','fs_height_m','mode']):
        assert g.user_snapshot_records.sum() == g.cohort_records.iloc[0]
    for p in (DEST/'cache').glob('*.json'):
        c = json.loads(p.read_text())
        r = c['rows'][0]
        assert fingerprint(Path(r['source'])) == c['signature']['source']
        assert fingerprint(Path(r['baseline_source'])) == c['signature']['baseline']
    keys = ['altitude_km','lf_pct','mode','group','metric']
    ho = d[d.technique == 'HO']
    comp = ho[ho.fs_height_m == 20].merge(ho[ho.fs_height_m == 40], on=keys, suffixes=('_FS20','_FS40'))
    comp['difference_after_FS40_minus_FS20'] = comp.after_FS40-comp.after_FS20
    comp['difference_delta_FS40_minus_FS20'] = comp.delta_FS40-comp.delta_FS20
    save_csv(DEST/'csvs/comparacao_FS20_FS40.csv', comp)
    lines = ['ANALISE PAREADA DOS GRUPOS', '',
             '88 configuracoes de mitigacao completas, 1000 snapshots cada. Outputs originais preservados.',
             'Grupo definido em cada configuracao: reassigned para HO; power_backoff_db > 0 para PBO.',
             'Mesma mascara aplicada ao baseline e ao tratamento; somente UEs ativos e atendidos originalmente.',
             'Grupos variam entre configuracoes. Referencia pontilhada e especifica dos integrantes de cada grupo.',
             'Comparacao pareada ocorre dentro de cada ponto. Tendencias ao longo da varredura tambem refletem mudanca de composicao do grupo.',
             'Grupos afetados por PBO e HO sao diferentes; comparar suas taxas nao isola um efeito causal das estrategias sobre uma populacao identica.',
             'Nao ha grupo afetado em D_border=0/HO0; a referencia e mostrada em cada configuracao, nao como um grupo artificial em zero.',
             'Contagem e de registros usuario-snapshot; nao representa pessoas persistentes no tempo.',
             'P5 e mediana: inversa da CDF empirica agrupando registros. Outage: SINR < -6 dB.',
             'EE e a proxy exportada pelo SHARC, com seu proprio mapeamento e corte; esse mapeamento nao foi alterado para o limiar de outage -6 dB.',
             'P5 de EE igual a zero indica massa de pelo menos 5% em zero no modelo; nao implica que todos os integrantes perderam atendimento.',
             'Delta = estatistica depois menos estatistica antes nos mesmos integrantes; outage em pontos percentuais.',
             'IC95%: 10000 reamostragens dos 1000 snapshots com reposicao, seed 20260727; mesmos pesos antes/depois.',
             'Usuarios do snapshot preservados conjuntamente. Limites 2.5/97.5; IC pontuais, sem correcao multipla.',
             'Zero outages observados podem produzir IC bootstrap [0,0]; nao prova risco populacional nulo.',
             'FS40 usa baseline FS20 com populacao e desempenho inicial conferidos pelos hashes.',
             'Comparacao FS40/FS20 e descritiva: os conjuntos reassociados podem diferir; nao e efeito causal isolado da altura.',
             'Figura global reaproveita metricas e IC anteriores, somente FS20 para sintese; nao recalculada.', '',
             'DIFERENCAS FS40 MENOS FS20 (maior valor absoluto, grupos e limites HO):']
    for metric in ['p5_se_bps_hz','outage_pct','p5_sinr_db','median_se_bps_hz']:
        c = comp[comp.metric == metric]
        j = c.difference_after_FS40_minus_FS20.abs().idxmax()
        r = c.loc[j]
        lines.append(f'{metric}: {r.difference_after_FS40_minus_FS20:+.6f}; {r.altitude_km} km LF{r.lf_pct} {r["mode"]} {r.group}.')
    lines.append('Relevancia depende da escala e do contexto: diferencas acima sao descritivas, nao testes pareados de efeito FS40 vs FS20.')
    lines += ['', 'RESULTADOS DIRETAMENTE AFETADOS NOS LIMITES MAXIMOS:']
    s = d[(d.group == 'afetados') & (d.fs_height_m == 20) &
          d['mode'].isin(['HO30','PBO100km']) & d.metric.isin(['p5_se_bps_hz','outage_pct'])]
    lines.append(s[['altitude_km','lf_pct','mode','metric','user_snapshot_records','before','after','delta','delta_low','delta_high']].to_string(index=False))
    (DEST/'LEIA_ME.txt').write_text('\n'.join(lines), encoding='utf-8')
    (DEST/'validacao.json').write_text(json.dumps(dict(configurations=88, rows=len(d),
             paired_cohorts_verified=True, source_metadata_unchanged=True,
             bootstrap_replicates=10000, empty_bootstraps=int(d.empty_bootstraps.max())), indent=2))


if __name__ == '__main__':
    plt.rcParams.update({'font.family':'serif','font.serif':['Times New Roman','DejaVu Serif'],
                         'mathtext.fontset':'stix','font.size':13,'axes.labelsize':14,
                         'axes.titlesize':14,'xtick.labelsize':12,'ytick.labelsize':12,
                         'savefig.facecolor':'white'})
    data = pd.read_csv(DEST/'csvs/metricas_grupos_completas.csv')
    validate_report(data)
    group_figure(data, 'PBO')
    group_figure(data, 'HO')
    global_figure()
    print('DONE: exactly three figures; all subgroup CSVs and validation report', flush=True)
