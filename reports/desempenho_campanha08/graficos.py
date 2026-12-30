"""Plot only derived campaign-08 tables from analisar.py; no raw data writes."""
from analisar import OUT, ROOT, save_csv
import json
import sys
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

PREVIEW = '--preview' in sys.argv
PNG = OUT / ('qa_previa' if PREVIEW else 'pngs')
CSV = PNG / 'csvs'
BLUE, ORANGE, GREEN, RED = '#0072B2', '#D55E00', '#009E73', '#CC3311'
HEIGHT = {20: BLUE, 40: ORANGE}
METRICS = pd.read_csv(OUT / 'metricas.csv')
CURVES = (pd.concat([pd.read_csv(p) for p in (OUT/'cache').glob('*.curves.csv')],ignore_index=True)
          if PREVIEW else pd.read_csv(OUT / 'curvas.csv'))
EFFECTS = pd.read_csv(OUT / 'impactos.csv')
TRADE = pd.read_csv(OUT / 'compromisso.csv')


def setup():
    PNG.mkdir(parents=True, exist_ok=True)
    CSV.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({'font.family': 'serif', 'font.serif': ['Times New Roman', 'DejaVu Serif'],
                         'mathtext.fontset': 'stix', 'font.size': 14, 'axes.labelsize': 15,
                         'axes.titlesize': 14, 'legend.fontsize': 13, 'xtick.labelsize': 12,
                         'ytick.labelsize': 12, 'xtick.direction': 'in', 'ytick.direction': 'in',
                         'xtick.top': True, 'ytick.right': True, 'axes.spines.top': True,
                         'axes.spines.right': True, 'axes.linewidth': 1, 'savefig.facecolor': 'white'})


def tidy(ax):
    ax.minorticks_on()
    ax.tick_params(which='both', direction='in', top=True, right=True)
    ax.grid(alpha=.18)


def export(fig, name, data, handles=None, ncol=2, bottom=.17):
    if handles:
        fig.legend(handles=handles, loc='lower center', bbox_to_anchor=(.5, .01),
                   ncol=ncol, frameon=False, columnspacing=1.5)
    fig.tight_layout(rect=(0, bottom if handles else .01, 1, 1))
    fig.savefig(PNG / (name+'.png'), dpi=400, bbox_inches='tight', pad_inches=.08)
    save_csv(CSV / (name+'.csv'), data)
    plt.close(fig)
    print(name, flush=True)


def row_for(a, h, lf, mode):
    # FS40 reference/PBO performance is shared, not a duplicated simulation.
    source_h = h if mode.startswith('HO') else 20
    d = METRICS[(METRICS.altitude_km == a) & (METRICS.fs_height_m == source_h) &
                (METRICS.lf_pct == lf) & (METRICS['mode'] == mode)]
    return None if len(d) != 1 else d.iloc[0]


def select_curve(a, h, lf, mode, metric, group='todos'):
    source_h = h if mode.startswith('HO') else 20
    result = CURVES[(CURVES.altitude_km == a) & (CURVES.fs_height_m == source_h) &
                    (CURVES.lf_pct == lf) & (CURVES['mode'] == mode) &
                    (CURVES.metric == metric) & (CURVES.group == group)].sort_values('value').copy()
    if len(result) and result.iloc[0].cdf_pct > 0:
        # A point mass (e.g. zero delta SNR) must appear as a vertical CDF jump.
        anchor = result.iloc[[0]].copy()
        anchor['value'] -= max(1e-8, abs(float(anchor.iloc[0].value))*1e-10)
        anchor['cdf_pct'] = 0
        result = pd.concat([anchor, result], ignore_index=True)
    return result


def cdfs(zoom=False):
    for h in [20, 40]:
        for metric in ['sinr', 'snr']:
            modes = [('BASELINE', 'Refer\u00eancia', '#222222', '-'),
                     ('PBO100km', 'PBO 100 km', ORANGE, '-'),
                     ('HO5', 'HO5', GREEN, '--'), ('HO30', 'HO30', BLUE, '-')]
            fig, axes = plt.subplots(2, 2, figsize=(11, 7.5), sharey=True)
            rows = []
            handles = [Line2D([], [], color=c, ls=ls, lw=1.8, label=l) for m,l,c,ls in modes]
            handles += [Line2D([], [], color='gray', ls=':', label='P5: CDF = 5%; barras horizontais: IC95%')]
            for ax, (a, lf) in zip(axes.flat, [(340,20),(525,20),(340,50),(525,50)]):
                limits=[]
                for mode, label, color, ls in modes:
                    cv = select_curve(a, h, lf, mode, metric)
                    r = row_for(a, h, lf, mode)
                    if cv.empty or r is None:
                        continue
                    key = 'p5_'+metric+'_db'
                    ax.step(cv.value, cv.cdf_pct, where='post', color=color, ls=ls, lw=1.65)
                    ax.hlines(5, r[key+'_low'], r[key+'_high'], colors=color, lw=3, alpha=.8)
                    ax.plot(r[key], 5, 'o', color=color, ms=4)
                    cc = cv.copy()
                    cc['display_fs_height_m'] = h
                    cc['p5'] = r[key]
                    cc['p5_low'] = r[key+'_low']
                    cc['p5_high'] = r[key+'_high']
                    rows.append(cc)
                    tail=cv[(cv.cdf_pct>=1)&(cv.cdf_pct<=10)]
                    if len(tail): limits.extend([tail.value.min(),tail.value.max()])
                ax.axhline(5, color='gray', ls=':', lw=1)
                ax.set(title=f'{a} km | LF = {lf}% | FS = {h} m', xlabel=metric.upper()+' (dB)', ylim=(0,100))
                ax.set_ylabel('Probabilidade acumulada (%)')
                if zoom and limits:
                    span=max(limits)-min(limits)
                    ax.set_xlim(min(limits)-.08*span,max(limits)+.08*span)
                    ax.set_ylim(0,12)
                tidy(ax)
            export(fig, f'cdf_{metric}_'+('P5_' if zoom else '')+f'FS{h}', pd.concat(rows), handles, ncol=3, bottom=.16)


def all_cdfs():
    # Supplementary families retain every simulated setting without overcrowding main comparisons.
    for tech in ['PBO', 'HO']:
        for h in ([20] if tech == 'PBO' else [20, 40]):
            settings = list(range(10,101,10)) if tech == 'PBO' else list(range(5,31,5))
            for metric in ['sinr', 'snr']:
                fig, axes = plt.subplots(2,2,figsize=(11,7.7),sharey=True)
                rows=[]
                handles=[Line2D([],[],color='black',label='Refer\u00eancia',lw=1.8)]
                cmap=plt.get_cmap('viridis')
                for i,x in enumerate(settings):
                    handles.append(Line2D([],[],color=cmap(.12+.75*i/(len(settings)-1)),label=f'{tech} {x}'+(' km' if tech=='PBO' else ''),lw=1.5))
                for ax,(a,lf) in zip(axes.flat,[(340,20),(525,20),(340,50),(525,50)]):
                    for i,x in enumerate([0]+settings):
                        mode='BASELINE' if x==0 else f'{tech}{x}'+('km' if tech=='PBO' else '')
                        cv=select_curve(a,h,lf,mode,metric)
                        if cv.empty: continue
                        color='black' if x==0 else cmap(.12+.75*(i-1)/(len(settings)-1))
                        ax.step(cv.value,cv.cdf_pct,where='post',lw=1.5,color=color)
                        r=row_for(a,h,lf,mode)
                        k='p5_'+metric+'_db'
                        ax.plot(r[k],5,'o',color=color,ms=3)
                        rows.append(cv.assign(p5=r[k],p5_low=r[k+'_low'],p5_high=r[k+'_high']))
                    ax.axhline(5,color='gray',ls=':',lw=1)
                    ax.set(title=f'{a} km | LF = {lf}%'+(f' | FS = {h} m' if tech=='HO' else ''),
                           xlabel=metric.upper()+' (dB)',ylabel='Probabilidade acumulada (%)',ylim=(0,100))
                    tidy(ax)
                export(fig,f'cdf_{metric}_{tech}_varredura_FS{h}',pd.concat(rows),handles,ncol=4,bottom=.19)


def seq(a, h, lf, tech):
    settings = range(10,101,10) if tech == 'PBO' else range(5,31,5)
    records = []
    for x in [0]+list(settings):
        mode = 'BASELINE' if x == 0 else tech+str(x)+('km' if tech == 'PBO' else '')
        r = row_for(a,h,lf,mode)
        if r is not None:
            rr = r.to_dict()
            rr.update(x=x, display_fs_height_m=h)
            records.append(rr)
    return pd.DataFrame(records)


def bands(ax, x, y, lo, hi, color, ls, marker):
    ax.fill_between(x,lo,hi,color=color,alpha=.12,lw=0)
    ax.plot(x,y,color=color,ls=ls,marker=marker,ms=4,lw=1.6)


def series(tech):
    return [(h,lf) for h in ([20,40] if tech=='HO' else [20]) for lf in [20,50]]


def series_style(tech,h,lf):
    return (HEIGHT[h] if tech=='HO' else {20:BLUE,50:ORANGE}[lf], '-' if lf==20 else '--', 'o' if h==20 else 's')


def series_handles(tech):
    result=[]
    for h,lf in series(tech):
        c,ls,m=series_style(tech,h,lf)
        result.append(Line2D([],[],color=c,ls=ls,marker=m,ms=4,
                             label=(f'FS = {h} m, ' if tech=='HO' else '')+f'LF = {lf}%'))
    return result


def sweep_figures():
    for tech in ['PBO','HO']:
        xlabel='Largura da faixa de PBO (km)' if tech=='PBO' else 'Limite de reassocia\u00e7\u00f5es por snapshot'
        for delta in [False,True]:
            fig,axes=plt.subplots(2,2,figsize=(11,7.3))
            rows=[]
            for j,a in enumerate([340,525]):
                for i,metric in enumerate(['p5_se_bps_hz','median_se_bps_hz']):
                    ax=axes[i,j]
                    key=('delta_' if delta else '')+metric
                    for h,lf in series(tech):
                        d=seq(a,h,lf,tech)
                        if d.empty:continue
                        c,ls,m=series_style(tech,h,lf)
                        bands(ax,d.x,d[key],d[key+'_low'],d[key+'_high'],c,ls,m)
                        if not delta:
                            ax.axhline(d.iloc[0][key],color=c,ls=':',lw=.8,alpha=.8)
                        rows.append(d.assign(plotted_metric=key))
                    ylabel=('$\\Delta$' if delta else '')+('P5' if i==0 else 'P50')+' de EE (bit/s/Hz)'
                    ax.set(title=f'{a} km',xlabel=xlabel,ylabel=ylabel)
                    if delta:ax.axhline(0,color='gray',ls=':',lw=1)
                    tidy(ax)
            handles=series_handles(tech)+[Line2D([],[],color='gray',lw=6,alpha=.3,label='Faixas: IC95% (bootstrap)')]
            export(fig,('variacao_' if delta else '')+f'eficiencia_espectral_{tech}',pd.concat(rows).drop_duplicates(),handles,ncol=3,bottom=.16)
        fig,axes=plt.subplots(2,2,figsize=(11,7.3),sharex='col')
        rows=[]
        for j,a in enumerate([340,525]):
            ymax=0
            for h,lf in series(tech):
                d=seq(a,h,lf,tech)
                if d.empty: continue
                c,ls,m=series_style(tech,h,lf)
                for ax in axes[:,j]:
                    bands(ax,d.x,d.outage_pct,d.outage_pct_low,d.outage_pct_high,c,ls,m)
                ymax=max(ymax,float(d.outage_pct_high.max()))
                rows.append(d)
            axes[0,j].axhline(5,color=RED,ls=':',lw=1.4)
            axes[0,j].set_ylim(-.1,max(5.6,1.15*ymax))
            axes[1,j].set_ylim(-.02*max(ymax,.01),max(ymax*1.15,.01))
            for i,ax in enumerate(axes[:,j]):
                ax.set(title=f'{a} km'+(' | amplia\u00e7\u00e3o' if i else ''),
                       xlabel=xlabel,ylabel='Outage: SINR < $-6$ dB (%)')
                tidy(ax)
        handles=series_handles(tech)+[Line2D([],[],color=RED,ls=':',label='Limite de 5%')]
        export(fig,f'outage_{tech}',pd.concat(rows),handles,ncol=3,bottom=.16)


def impacts():
    for h in [20,40]:
        for metric in ['delta_sinr','delta_snr']:
            fig,axes=plt.subplots(2,2,figsize=(11,7.4),sharey=True)
            rows=[]
            settings=[('PBO100km','afetados',ORANGE,'-','PBO100: afetados'),
                      ('PBO100km','nao_afetados',ORANGE,'--','PBO100: n\u00e3o afetados'),
                      ('HO30','afetados',BLUE,'-','HO30: reassociados'),
                      ('HO30','nao_afetados',BLUE,'--','HO30: n\u00e3o reassociados')]
            for ax,(a,lf) in zip(axes.flat,[(340,20),(525,20),(340,50),(525,50)]):
                for mode,group,c,ls,label in settings:
                    cv=select_curve(a,h,lf,mode,metric,group)
                    if cv.empty: continue
                    ax.step(cv.value,cv.cdf_pct,where='post',color=c,ls=ls,lw=1.65)
                    rows.append(cv.assign(display_fs_height_m=h))
                ax.axvline(0,color='gray',ls=':',lw=1)
                ax.set(title=f'{a} km | LF = {lf}% | FS = {h} m',xlabel='$\\Delta$'+metric[6:].upper()+' (dB)',
                       ylabel='Probabilidade acumulada (%)',ylim=(0,100))
                tidy(ax)
            handles=[Line2D([],[],color=c,ls=ls,label=label,lw=1.7) for mode,group,c,ls,label in settings]
            export(fig,f'impacto_{metric}_FS{h}',pd.concat(rows),handles,ncol=2,bottom=.16)
    for tech in ['PBO','HO']:
        for h in ([20] if tech=='PBO' else [20,40]):
            fig,axes=plt.subplots(2,2,figsize=(11,7.3))
            rows=[]
            handles=[]
            for lf in [20,50]:
                for group in ['afetados','nao_afetados']:
                    c={20:BLUE,50:ORANGE}[lf]
                    ls='-' if group=='afetados' else '--'
                    handles.append(Line2D([],[],color=c,ls=ls,label=f'LF {lf}%: '+('afetados' if group=='afetados' else 'n\u00e3o afetados')))
                    for j,a in enumerate([340,525]):
                        for i,metric in enumerate(['delta_sinr','delta_snr']):
                            ax=axes[i,j]
                            d=EFFECTS[(EFFECTS.altitude_km==a)&(EFFECTS.fs_height_m==h)&(EFFECTS.lf_pct==lf)&
                                      (EFFECTS['mode'].str.startswith(tech))&(EFFECTS.group==group)&(EFFECTS.metric==metric)].copy()
                            d['x']=d['mode'].str.extract(r'(\d+)')[0].astype(int)
                            d=d.sort_values('x')
                            if d.empty:continue
                            bands(ax,d.x,d['mean'],d.mean_low,d.mean_high,c,ls,'o')
                            rows.append(d)
                            ax.axhline(0,color='gray',ls=':',lw=.8)
                            ax.set(title=f'{a} km'+(f' | FS = {h} m' if tech=='HO' else ''),
                                   xlabel='Faixa de PBO (km)' if tech=='PBO' else 'Limite de reassocia\u00e7\u00f5es por snapshot',
                                   ylabel='$\\Delta$'+metric[6:].upper()+' m\u00e9dia (dB)')
                            tidy(ax)
            export(fig,f'impacto_medio_{tech}_FS{h}',pd.concat(rows),handles,ncol=2,bottom=.16)


def tradeoff():
    for h in [20,40]:
        fig,axes=plt.subplots(1,2,figsize=(11,5.4))
        rows=[]
        handles=[]
        for tech in ['PBO','HO']:
            for lf in [20,50]:
                c=ORANGE if tech=='PBO' else BLUE
                ls='-' if lf==20 else '--'
                marker='s' if tech=='PBO' else 'o'
                handles.append(Line2D([],[],color=c,ls=ls,marker=marker,label=f'{tech}, LF = {lf}%'))
                for ax,a in zip(axes,[340,525]):
                    d=TRADE[(TRADE.altitude_km==a)&(TRADE.fs_height_m==h)&(TRADE.lf_pct==lf)&
                            TRADE['mode'].str.startswith(tech)&TRADE.tradeoff_valid].copy()
                    # FS40 PBO performance is explicitly shared after configuration validation.
                    if d.empty:continue
                    d['setting']=d['mode'].str.extract(r'(\d+)')[0].astype(int)
                    d=d.sort_values('setting')
                    # Keep a break only where a setting lacks validated data.
                    grid=list(range(10,101,10)) if tech=='PBO' else list(range(5,31,5))
                    path=d.set_index('setting').reindex(grid)
                    ax.plot(path.margin_db,path.delta_p5_se_bps_hz,color=c,ls=ls,marker=marker,ms=4,lw=1.4)
                    ax.hlines(d.delta_p5_se_bps_hz,d.margin_low,d.margin_high,color=c,lw=.65,alpha=.55)
                    ax.vlines(d.margin_db,d.delta_p5_se_bps_hz_low,d.delta_p5_se_bps_hz_high,color=c,lw=.65,alpha=.55)
                    for _,r in d.iloc[[0,-1]].iterrows():
                        ax.annotate(str(int(r.setting))+(' km' if tech=='PBO' else ''),(r.margin_db,r.delta_p5_se_bps_hz),
                                    xytext=(5,5 if lf==20 else -13),textcoords='offset points',fontsize=10,color=c)
                    rows.append(d)
        for ax,a in zip(axes,[340,525]):
            for lf in [20,50]:
                # FS40 reference uses its own campaign-07 protection, with shared UE performance.
                d=TRADE[(TRADE.altitude_km==a)&(TRADE.fs_height_m==h)&(TRADE.lf_pct==lf)&
                        (TRADE['mode']=='BASELINE')&TRADE.tradeoff_valid]
                if len(d):
                    ax.scatter(d.margin_db,[0]*len(d),color='black',marker='D',s=30,zorder=5)
                    rows.append(d)
            ax.axvline(0,color='gray',ls=':',lw=1)
            ax.axhline(0,color='gray',ls=':',lw=1)
            ax.set(title=f'{a} km | FS = {h} m',xlabel='Margem de prote\u00e7\u00e3o do FS (dB)',
                   ylabel='$\\Delta$P5 de EE (bit/s/Hz)')
            tidy(ax)
        used=handles+[Line2D([],[],color='black',marker='D',ls='none',label='Refer\u00eancia')]
        export(fig,f'compromisso_protecao_desempenho_FS{h}',pd.concat(rows),used,ncol=3,bottom=.22)


def report():
    inv=pd.read_csv(OUT/'inventario.csv')
    short=[]
    for _,r in METRICS[METRICS['mode'].isin(['HO30','PBO100km'])].iterrows():
        base=row_for(r.altitude_km,20,r.lf_pct,'BASELINE')
        short.append(dict(altitude_km=r.altitude_km,fs_height_m=r.fs_height_m,lf_pct=r.lf_pct,
                          mode=r['mode'],relative_delta_p5_pct=100*r.delta_p5_se_bps_hz/base.p5_se_bps_hz,
                          outage_pct=r.outage_pct,outage_ci95_high=r.outage_pct_high,
                          directly_affected_pct=r.directly_affected_pct))
    short=pd.DataFrame(short)
    save_csv(OUT/'resumo_maximos.csv',short)
    highlights=[]
    for mode in ['HO30','PBO100km']:
        t=short[short['mode']==mode]
        highlights.append(f'- {mode}: variacao relativa do P5 de EE entre {t.relative_delta_p5_pct.min():.3f}% e {t.relative_delta_p5_pct.max():.3f}%; outage entre {t.outage_pct.min():.4f}% e {t.outage_pct.max():.4f}%; usuarios diretamente afetados entre {t.directly_affected_pct.min():.3f}% e {t.directly_affected_pct.max():.3f}%.')
    lines=['DESEMPENHO DOS USUARIOS DC-MSS-IMT - RESULTADOS EXISTENTES',
           '',f'Configuracoes: {len(METRICS)} analisadas; {int(inv.complete.sum())} concluidas no inventario. Cada uma: 1000 snapshots.',
           'Nao foram executadas simulacoes nem modificados os outputs brutos.',
           '', 'PRINCIPAIS RESULTADOS', *highlights,
           f'- Maior outage observado entre todas as configuracoes: {METRICS.outage_pct.max():.4f}%; maior limite superior do IC95%: {METRICS.outage_pct_high.max():.4f}%.',
           '- A comparacao HO30/PBO100 usa os limites maximos avaliados, nao estrategias ajustadas para a mesma margem de protecao do FS. Nao generalizar a superioridade para qualquer largura de PBO ou qualquer indicador.',
           '', 'METODO E INTERPRETACAO',
           '- Populacao: usuarios ativos e atendidos na referencia; exclusao dos originalmente nao atendidos. Nenhum usuario e removido por entrar em outage apos mitigacao.',
           '- Pareamento: snapshot/seed, user_id, beam_id, cell_id, satelite primario, distancia do UE ao centro e hash da populacao. HO: hash do desempenho inicial tambem igual.',
           '- Referencia e PBO com FS20; HO com FS20 e FS40. A referencia FS20 e compartilhada na comparacao do HO40, verificada pelos hashes de desempenho inicial. Nao sao replicas independentes.',
           '- P5/P50 da distribuicao conjunta de registros usuario-snapshot, inversa da CDF empirica (sem interpolacao). Nao e media dos percentis de cada snapshot.',
           '- Delta P5 = P5(mitigacao) - P5(referencia), com IC da diferenca pareada. Isso e diferente do P5 das variacoes individuais, mostrado apenas nas tabelas de impactos.',
           '- IC95%: 10000 reamostragens de 1000 snapshots com reposicao, seed 20260727, preservando todos os usuarios de cada snapshot e os mesmos pesos na referencia e mitigacao. Limites: percentis 2.5/97.5. IC pontuais, nao simultaneos.',
           '- Outage solicitado: SINR < -6 dB. O campo sinr_outage do SHARC usa -10 dB e NAO foi utilizado para este indicador. Limite de referencia: 5%.',
           '- EE: spectral_efficiency_proxy_bps_hz exportada, conferida com o mapeamento SHARC. Nao e taxa medida de trafego. Seus limites SINR_min/max nao foram alterados para o limiar de outage -6 dB.',
           '- Nao afetados significa sem PBO direto ou sem reassociacao; ainda podem sofrer alteracao da interferencia intrassistemica.',
           '- Graficos de impacto principal: PBO100 e HO30; curvas completas e medias por intensidade permitem avaliar os demais casos. Grupos diretamente afetados por PBO/HO nao sao a mesma subpopulacao.',
           '- CDFs desenhadas com ate 2001 vertices amostrados, incluindo P5/P50. Estatisticas e bootstrap usam TODOS os registros. Marcadores de P5 e IC horizontais nas CDFs; faixas nas varreduras.',
           '- Compromisso: margem FS da campanha07 (numero de snapshots explicito no CSV), EE da campanha08 (1000). Configuracoes, sementes, hashes das contribuicoes iniciais e INR dos primeiros 1000 snapshots comparados. Ha diferencas no hash global de realizacao entre campanhas: NAO se presume identidade integral de todos os estados 07/08. Isso nao afeta o pareamento referencia/mitigacao dentro da campanha08. Barras marginais nao representam uma regiao conjunta de confianca.',
           '- Nao se deve interpretar IC degenerado de outage observado zero como prova de probabilidade populacional nula.',
           '', 'RESULTADOS POR CENARIO (EE em bit/s/Hz; outage em %; delta em relacao a referencia)', '']
    for a in [340,525]:
        for lf in [20,50]:
            for h in [20,40]:
                lines.append(f'{a} km / LF{lf}% / FS{h} m:')
                for mode in ['BASELINE','PBO10km','PBO50km','PBO100km','HO5','HO30']:
                    r=row_for(a,h,lf,mode)
                    if r is None:continue
                    shared=' (referencia/PBO FS20 compartilhado)' if h==40 and not mode.startswith('HO') else ''
                    lines.append(f'  {mode}{shared}: P5 EE={r.p5_se_bps_hz:.5f}; delta={r.delta_p5_se_bps_hz:+.5f} IC95% [{r.delta_p5_se_bps_hz_low:+.5f}, {r.delta_p5_se_bps_hz_high:+.5f}]; P50 EE={r.median_se_bps_hz:.5f}; outage={r.outage_pct:.4f}% [{r.outage_pct_low:.4f}, {r.outage_pct_high:.4f}]; afetados={r.directly_affected_pct:.3f}%.')
                lines.append('')
    lines += ['LIMITACOES E CONTROLE',f'- Perdas de atendimento registradas na coorte: {int(METRICS.cohort_service_lost.sum())} registros somados entre configuracoes (nao usuarios distintos).',
              f'- Casos com IC superior de outage abaixo de 5%: {int((METRICS.outage_pct_high<5).sum())}/{len(METRICS)}.',
              f'- Casos de compromisso validados: {int(TRADE.tradeoff_valid.sum())}/{len(TRADE)}. Incluem referencias/PBO FS40 com desempenho FS20 compartilhado e margem FS40 propria da campanha07; nao sao novas simulacoes de desempenho.',
              '- Os arquivos com mesmo nome em pngs/csvs contem os pontos das respectivas figuras. metricas.csv contem todos os indicadores/IC; impactos.csv, os grupos; inventario.csv, a proveniencia.',
              '- Ausencias e configuracoes incompletas constam de disponibilidade.json. Nenhum resultado parcial e apresentado como concluido.']
    missing = TRADE.loc[~TRADE.tradeoff_valid, ['altitude_km','fs_height_m','lf_pct','mode','margin_snapshots','margin_partial','physical_config_match','cross_campaign_paired','max_inr_difference_db']]
    if len(missing):
        lines += ['', 'PONTOS OMITIDOS DO COMPROMISSO (performance08 continua valida; protecao07 incompleta ou nao validada):', missing.to_string(index=False)]
    partial = TRADE.loc[TRADE.tradeoff_valid & TRADE.margin_partial,
                        ['altitude_km','fs_height_m','lf_pct','mode','margin_snapshots']]
    if len(partial):
        lines += ['', 'PONTOS INCLUIDOS COM MENOS DE 10000 SNAPSHOTS NA CAMPANHA07:',
                  'Margens e IC95% calculados com as amostras disponiveis; nao houve extrapolacao nem preenchimento.',
                  partial.to_string(index=False)]
    comparisons=[]
    for a in [340,525]:
        for lf in [20,50]:
            for h in [20,40]:
                ho=row_for(a,h,lf,'HO30')
                pb=row_for(a,20,lf,'PBO100km')
                if ho is None or pb is None: continue
                bh=np.load(OUT/'cache'/f'{a}_FS{h}_LF{lf}_HO30.npz')
                bp=np.load(OUT/'cache'/f'{a}_FS20_LF{lf}_PBO100km.npz')
                for metric in ['p5_se_bps_hz','median_se_bps_hz','outage_pct','p5_sinr_db','p5_snr_db']:
                    low,high=np.quantile(bh[metric]-bp[metric],[.025,.975])
                    comparisons.append(dict(altitude_km=a,fs_height_m=h,lf_pct=lf,metric=metric,
                                            comparison='HO30 minus PBO100km',difference=ho[metric]-pb[metric],
                                            ci95_low=low,ci95_high=high,paired_snapshot_bootstrap=True))
    save_csv(OUT/'comparacao_HO30_PBO100.csv',comparisons)
    comp=pd.DataFrame(comparisons)
    lines += ['', 'COMPARACAO PAREADA HO30 MENOS PBO100 (limites maximos, nao mesma protecao do FS)',
              comp[comp.metric.isin(['p5_se_bps_hz','outage_pct'])].to_string(index=False),
              'Para P5 EE, diferenca positiva favorece HO30; para outage, diferenca negativa favorece HO30. IC pontuais sem ajuste de comparacoes multiplas.']
    (OUT/'LEIA_ME_RESULTADOS.txt').write_text('\n'.join(lines),encoding='utf-8')
    index=['GUIA DOS GRAFICOS', '',
           'Todos os PNGs: mesma pasta pngs. Dados de cada figura: pngs/csvs, mesmo nome.',
           'Arquivos sem P5 no nome das CDFs mostram a distribuicao completa; com P5 mostram a ampliacao da cauda inferior.',
           'cdf_SINR/SNR_FS*: referencia, PBO100, HO5 e HO30 (nomes em minusculas).',
           'cdf_*_varredura*: todos os limites/distancias simulados.',
           'eficiencia_espectral_*: P5 e mediana; x=0 e referencia. Faixas sao IC95%.',
           'variacao_eficiencia_espectral_*: diferencas pareadas em relacao a referencia.',
           'outage_*: painel superior compara com 5%; inferior amplia os valores observados.',
           'impacto_delta_*: CDFs das variacoes individuais para PBO100 e HO30, separando afetados e nao afetados.',
           'impacto_medio_*: medias das variacoes individuais em toda a varredura, com IC95%.',
           'compromisso_*: margem FS da campanha07 versus delta P5 de EE da campanha08. Inclui quatro margens com menos de 10000 snapshots, usando seus IC existentes e numeros reais de snapshots no CSV.',
           '', 'Reproducao (Python com NumPy, pandas, PyYAML e Matplotlib; isal opcional):',
           '  python -B analisar.py', '  python -B graficos.py', '  python -B test_estatistica.py',
           'O cache e verificado contra tamanho/mtime dos arquivos de origem; remove-lo exige apenas recalcular o pos-processamento, nunca simular.',
           '', 'FIGURAS GERADAS:']+[p.name for p in sorted(PNG.glob('*.png'))]
    (OUT/'INDICE.txt').write_text('\n'.join(index),encoding='utf-8')


if __name__=='__main__':
    setup()
    cdfs()
    if PREVIEW:
        sweep_figures()
        raise SystemExit(0)
    cdfs(zoom=True)
    all_cdfs()
    sweep_figures()
    impacts()
    tradeoff()
    report()
