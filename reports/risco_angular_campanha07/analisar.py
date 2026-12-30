"""ROC audit of initial active-link RX minimum angle; no SHARC execution."""
import logging
import sys
from pathlib import Path
import json
import hashlib
import gzip
import argparse

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / '.venv/Lib/site-packages'))
import numpy as np
import pandas as pd
from scipy.stats import rankdata
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import AutoMinorLocator, PercentFormatter

OUT = Path(__file__).resolve().parent
CACHE = ROOT / 'sharc/campaigns/07_TCC2_DC_MSS_to_FS/plots/sintese_artigo/cache'
PARTITION_SEED = 20261120
BOOTSTRAP_SEED = 20260727
B = 10000
GRID = np.arange(1801) / 10
GROUPS = [(20,20),(40,20),(20,50),(40,50)]


def auc_roc(x, y, direction):
    score = -x if direction == '<' else x
    order = np.argsort(-score, kind='stable')
    score, target = score[order], y[order]
    ends = np.r_[np.flatnonzero(np.diff(score)), len(score)-1]
    tp = np.r_[0, np.cumsum(target)[ends]]
    fp = np.r_[0, np.cumsum(~target)[ends]]
    tpr, fpr = tp / y.sum(), fp / (~y).sum()
    area = float(np.trapz(tpr,fpr))
    u = (rankdata(-x if direction=='<' else x)[y].sum()-y.sum()*(y.sum()+1)/2)/(y.sum()*(~y).sum())
    assert abs(area-u)<1e-12
    limits = -score[ends] if direction=='<' else score[ends]
    limits = np.nextafter(limits, np.inf if direction=='<' else -np.inf)
    limits = np.r_[-np.inf if direction=='<' else np.inf,limits]
    return area, pd.DataFrame(dict(threshold_deg=limits,fpr=fpr,tpr=tpr))


def metrics(x,y,direction,threshold):
    flag = x < threshold if direction=='<' else x > threshold
    tp,fp,fn,tn = [int(v) for v in ((flag&y).sum(),(flag&~y).sum(),(~flag&y).sum(),(~flag&~y).sum())]
    return dict(n=len(y),critical=int(y.sum()),prevalence=float(y.mean()),tp=tp,fp=fp,fn=fn,tn=tn,
                tpr=tp/(tp+fn),fpr=fp/(fp+tn),flagged=float(flag.mean()),
                ppv=tp/(tp+fp) if tp+fp else np.nan,fnr=fn/(tp+fn),
                youden=tp/(tp+fn)-fp/(fp+tn))


def threshold_rates(x,y,direction):
    pos,neg=np.sort(x[y]),np.sort(x[~y])
    if direction=='<':
        tpr=np.searchsorted(pos,GRID,side='left')/len(pos)
        fpr=np.searchsorted(neg,GRID,side='left')/len(neg)
    else:
        tpr=1-np.searchsorted(pos,GRID,side='right')/len(pos)
        fpr=1-np.searchsorted(neg,GRID,side='right')/len(neg)
    return tpr,fpr


def bootstrap(x,y,direction,threshold):
    """Resample complete snapshot IDs; fixed threshold, ties retained in AUC."""
    rng=np.random.default_rng(BOOTSTRAP_SEED)
    _,bins=np.unique(x,return_inverse=True)
    width=int(bins.max()+1);n=len(x)
    flag=x<threshold if direction=='<' else x>threshold
    values=[]
    for first in range(0,B,100):
        size=min(100,B-first)
        idx=rng.integers(0,n,size=(size,n))
        yy,ff=y[idx],flag[idx]
        grouped=bins[idx]+np.arange(size)[:,None]*width
        pos=np.bincount(grouped[yy],minlength=size*width).reshape(size,width)
        neg=np.bincount(grouped[~yy],minlength=size*width).reshape(size,width)
        np_=yy.sum(axis=1);nn=n-np_
        low=(pos*(nn[:,None]-neg.cumsum(axis=1)+.5*neg)).sum(axis=1)/(np_*nn)
        tp=(yy&ff).sum(axis=1);fp=(~yy&ff).sum(axis=1)
        values.append(np.column_stack((low,tp/np_,fp/nn,ff.mean(axis=1),tp/ff.sum(axis=1))))
    return np.concatenate(values)


def sources():
    frames=[]; provenance=[]
    for alt in [340,525]:
        for h,lf in GROUPS:
            stem=f'initial_{alt}_{h}_{lf}'
            meta=json.loads((CACHE/f'{stem}.json').read_text())
            path=CACHE/f'{stem}.csv'
            assert hashlib.sha256(path.read_bytes()).hexdigest()==meta['csv_sha256']
            for raw,stat in meta['sources'].items():
                p=Path(raw)
                assert p.stat().st_size==stat['bytes'] and p.stat().st_mtime_ns==stat['mtime_ns']
            frame=pd.read_csv(path).sort_values('secondary_seed').reset_index(drop=True)
            folder=Path(next(iter(meta['sources']))).parent
            with gzip.open(folder/'tcc2_snapshots.csv.gz','rt') as f:
                snap=pd.read_csv(f).set_index('snapshot_id').loc[frame.snapshot_id]
            np.testing.assert_array_equal(frame.secondary_seed,snap.secondary_seed)
            np.testing.assert_allclose(frame.inr_before_db,snap.inr_before_db,atol=1e-10,rtol=0)
            assert len(frame)==10000 and frame.secondary_seed.is_unique
            assert frame.active_beams.gt(0).all() and np.isfinite(frame.min_rx_active_deg).all()
            assert frame.reconstructed_inr_error_db.max()<1e-7
            frame['altitude_km']=alt;frame['fs_height_m']=h;frame['lf_pct']=lf
            frame['critical']=frame.inr_before_db.gt(-6)
            frames.append(frame)
            provenance.append(dict(scenario=[alt,h,lf],cache=str(path),**meta))
    seeds=frames[0].secondary_seed.to_numpy()
    for frame in frames:
        np.testing.assert_array_equal(frame.secondary_seed,seeds)
    train=set(np.random.default_rng(PARTITION_SEED).permutation(seeds)[:5000])
    data=pd.concat(frames,ignore_index=True)
    data['partition']=np.where(data.secondary_seed.isin(train),'selection','evaluation')
    data.to_csv(OUT/'observacoes.csv',index=False,encoding='utf-8-sig')
    data[['snapshot_id','secondary_seed','partition']].drop_duplicates().to_csv(OUT/'particao_snapshots.csv',index=False)
    (OUT/'fontes.json').write_text(json.dumps(provenance,indent=2),encoding='utf-8')
    return data


def analyze():
    data=sources();choices=[];search=[]
    for alt in [340,525]:
        g=data.loc[(data.altitude_km==alt)&data.partition.eq('selection')]
        options=[]
        for direction in ['<','>']:
            rates=[threshold_rates(v.min_rx_active_deg.to_numpy(),v.critical.to_numpy(),direction)
                   for _,v in g.groupby(['fs_height_m','lf_pct'])]
            tp=np.mean([r[0] for r in rates],axis=0);fp=np.mean([r[1] for r in rates],axis=0)
            curve=pd.DataFrame(dict(altitude_km=alt,direction=direction,threshold_deg=GRID,tpr_macro=tp,fpr_macro=fp,youden_macro=tp-fp))
            search.append(curve)
            options.append(curve.sort_values(['youden_macro','fpr_macro','threshold_deg'],ascending=[False,True,True]).iloc[0])
        choice=pd.DataFrame(options).sort_values(['youden_macro','fpr_macro','threshold_deg'],ascending=[False,True,True]).iloc[0].to_dict()
        choices.append(choice)
        print('SELECTED',choice,flush=True)
    choice_table=pd.DataFrame(choices);choice_table.to_csv(OUT/'limiares_candidatos.csv',index=False)
    pd.concat(search).to_csv(OUT/'busca_limiar_selecao.csv',index=False)
    records=[];rocs=[];curves=[];boot_all={}
    for (alt,h,lf),g in data.groupby(['altitude_km','fs_height_m','lf_pct']):
        chosen=choice_table.loc[choice_table.altitude_km.eq(alt)].iloc[0]
        direction=chosen.direction;threshold=float(chosen.threshold_deg)
        for part in ['all','selection','evaluation']:
            sub=g if part=='all' else g.loc[g.partition.eq(part)]
            x=sub.min_rx_active_deg.to_numpy();y=sub.critical.to_numpy()
            low,rl=auc_roc(x,y,'<');high,rh=auc_roc(x,y,'>')
            assert abs(low+high-1)<1e-12
            key=dict(altitude_km=alt,fs_height_m=h,lf_pct=lf,partition=part)
            row=dict(**key,direction=direction,threshold_deg=threshold,auc_lt=low,auc_gt=high,
                     auc_selected=low if direction=='<' else high,**metrics(x,y,direction,threshold))
            if part in ['all','evaluation']:
                for sense,roc in [('<',rl),('>',rh)]:
                    rocs.append(roc.assign(**key,direction=sense))
            if part=='evaluation':
                boot=bootstrap(x,y,direction,threshold);boot_all[alt,h,lf]=boot
                for i,field in enumerate(['auc_lt','tpr','fpr','flagged','ppv']):
                    row[field+'_ci_low'],row[field+'_ci_high']=np.quantile(boot[:,i],[.025,.975])
                row['auc_gt_ci_low']=1-row['auc_lt_ci_high'];row['auc_gt_ci_high']=1-row['auc_lt_ci_low']
                for bound in ['low','high']:
                    row['auc_selected_ci_'+bound]=row[('auc_lt' if direction=='<' else 'auc_gt')+'_ci_'+bound]
                tp,fp=threshold_rates(x,y,direction)
                curves.append(pd.DataFrame(dict(**key,direction=direction,threshold_deg=GRID,tpr=tp,fpr=fp,
                                                flagged=tp*y.mean()+fp*(1-y.mean()))))
                print('EVALUATED',alt,h,lf,'AUC',row['auc_selected'],'TPR',row['tpr'],'FPR',row['fpr'],flush=True)
            records.append(row)
    results=pd.DataFrame(records);results.to_csv(OUT/'metricas_por_cenario.csv',index=False,encoding='utf-8-sig')
    roc_data=pd.concat(rocs,ignore_index=True);roc_data.to_csv(OUT/'roc_todos.csv',index=False)
    for alt in [340,525]:
        roc_data.loc[roc_data.altitude_km.eq(alt)&roc_data.partition.eq('evaluation')].to_csv(OUT/f'roc_{alt}km.csv',index=False)
    pd.concat(curves).to_csv(OUT/'sensibilidade_limiar.csv',index=False)
    results.loc[results.partition.eq('evaluation')].to_csv(OUT/'comparacao_limiares.csv',index=False)
    macro=[]
    for alt in [340,525]:
        subset=results.loc[results.altitude_km.eq(alt)&results.partition.eq('evaluation')]
        boots=np.stack([boot_all[alt,h,lf] for h,lf in GROUPS]).mean(axis=0)
        row=dict(altitude_km=alt)
        for i,name in [(1,'tpr'),(2,'fpr'),(3,'flagged'),(4,'ppv')]:
            row[name]=float(subset[name].mean());row[name+'_low'],row[name+'_high']=np.quantile(boots[:,i],[.025,.975])
        row['youden']=row['tpr']-row['fpr'];row['youden_low'],row['youden_high']=np.quantile(boots[:,1]-boots[:,2],[.025,.975])
        macro.append(row)
    pd.DataFrame(macro).to_csv(OUT/'medias_macro_avaliacao.csv',index=False)
    info=dict(split_seed=PARTITION_SEED,bootstrap_seed=BOOTSTRAP_SEED,bootstrap_resamples=B,
              independent_seed_groups=10000,selection_seed_groups=5000,evaluation_seed_groups=5000,
              rows=80000,threshold_grid_step_deg=.1,criterion='max equal-scenario macro(TPR-FPR) on selection only',
              bootstrap='resample evaluation snapshots; shared seed draws across scenarios; fixed selected threshold',
              warning='Internal exploratory holdout, not external operational validation')
    (OUT/'metodo.json').write_text(json.dumps(info,indent=2),encoding='utf-8')


def save(fig,name):
    for suffix in ['png','pdf']:
        fig.savefig(OUT/f'{name}.{suffix}',dpi=400,bbox_inches='tight',facecolor='white')
    plt.close(fig)


def style():
    plt.rcParams.update({'font.family':'serif','font.size':11,'axes.labelsize':12,'axes.titlesize':12,
        'legend.fontsize':10,'xtick.direction':'in','ytick.direction':'in','xtick.top':True,'ytick.right':True,
        'axes.spines.top':True,'axes.spines.right':True,'pdf.fonttype':42,'ps.fonttype':42})


def numerical_checks():
    global B
    tests=[(np.arange(6.),np.array([1,1,1,0,0,0],bool)),
           (np.array([1.,1.,2.,2.,3.,3.]),np.array([1,0,1,0,1,0],bool))]
    for x,y in tests:
        low,_=auc_roc(x,y,'<');high,_=auc_roc(x,y,'>')
        assert abs(low+high-1)<1e-12
    assert auc_roc(*tests[0],'<')[0]==1
    assert auc_roc(*tests[1],'<')[0]==.5
    x=np.repeat(np.arange(10.),10);y=np.tile(np.array([0,1],bool),50)
    old=B;B=100
    try:
        estimates=bootstrap(x,y,'>',4.5)
    finally:
        B=old
    indices=np.random.default_rng(BOOTSTRAP_SEED).integers(0,len(x),size=(100,len(x)))
    for i,idx in enumerate(indices):
        area,_=auc_roc(x[idx],y[idx],'<');r=metrics(x[idx],y[idx],'>',4.5)
        np.testing.assert_allclose(estimates[i],[area,r['tpr'],r['fpr'],r['flagged'],r['ppv']],atol=1e-12,rtol=0)
    (OUT/'verificacao_numerica.json').write_text(json.dumps(dict(perfect_auc=1,tied_auc=.5,
        bootstrap_replicates_cross_checked=100,absolute_tolerance=1e-12)),encoding='utf-8')


def decorate(ax):
    ax.grid(alpha=.2,lw=.6);ax.xaxis.set_minor_locator(AutoMinorLocator(2));ax.yaxis.set_minor_locator(AutoMinorLocator(2))
    ax.tick_params(which='both',direction='in',top=True,right=True)


def figures():
    style();m=pd.read_csv(OUT/'metricas_por_cenario.csv');v=m.loc[m.partition.eq('evaluation')]
    for alt in [340,525]:
        r=pd.read_csv(OUT/f'roc_{alt}km.csv')
        fig,axes=plt.subplots(2,2,figsize=(10,8.3),sharex=True,sharey=True)
        for ax,(h,lf) in zip(axes.flat,GROUPS):
            sub=r.loc[r.fs_height_m.eq(h)&r.lf_pct.eq(lf)]
            row=v.loc[v.altitude_km.eq(alt)&v.fs_height_m.eq(h)&v.lf_pct.eq(lf)].iloc[0]
            for sense,color,ls in [('<','#0072B2','-'),('>','#C44E52','--')]:
                c=sub.loc[sub.direction.eq(sense)]
                auc=row.auc_lt if sense=='<' else row.auc_gt
                label=fr'$\psi_{{\mathrm{{RX,min}}}} {sense} \psi_{{\mathrm{{th}}}}$'
                ax.plot(c.fpr,c.tpr,color=color,ls=ls,lw=1.7,label=label)
                ax.text(.035,.96 if sense=='<' else .88,f'AUC ({sense}) = {auc:.3f}',
                        color=color,transform=ax.transAxes,va='top',fontsize=10)
            ax.plot([0,1],[0,1],':',color='.5',lw=1)
            ax.plot(row.fpr,row.tpr,'o',color='black',ms=6,label=f'Limiar candidato: {row.threshold_deg:.1f}°')
            ax.set(title=f'{alt} km | FS = {h} m | LF = {lf}%',xlim=(0,1),ylim=(0,1))
            ax.xaxis.set_major_formatter(PercentFormatter(1));ax.yaxis.set_major_formatter(PercentFormatter(1));decorate(ax)
        for ax in axes[1]:ax.set_xlabel('Taxa de falsas ativações')
        for ax in axes[:,0]:ax.set_ylabel('Taxa de detecção')
        handles,labels=axes[0,0].get_legend_handles_labels()
        fig.legend(handles,labels,loc='lower center',ncol=3,frameon=False)
        fig.tight_layout(pad=1.5,rect=(0,.055,1,1));save(fig,f'roc_{alt}km')
    curves=pd.read_csv(OUT/'sensibilidade_limiar.csv')
    choices=pd.read_csv(OUT/'limiares_candidatos.csv')
    fig,axes=plt.subplots(2,2,figsize=(11,7.8),sharex=True,sharey=True)
    for i,alt in enumerate([340,525]):
        choice=choices.loc[choices.altitude_km.eq(alt)].iloc[0]
        for j,(field,label) in enumerate([('tpr','Detecção'),('fpr','Falsas ativações')]):
            ax=axes[i,j]
            for h,lf in GROUPS:
                c=curves.loc[curves.altitude_km.eq(alt)&curves.fs_height_m.eq(h)&curves.lf_pct.eq(lf)]
                ax.plot(c.threshold_deg,100*c[field],color='#0072B2' if lf==20 else '#D55E00',
                        ls='-' if h==20 else '--',lw=1.7,label=f'FS = {h} m, LF = {lf}%')
            ax.axvline(choice.threshold_deg,color='black',ls=':',lw=1.2)
            ax.text(choice.threshold_deg+.25,5,f'{choice.threshold_deg:.1f}°',fontsize=11,
                    bbox=dict(facecolor='white',edgecolor='none',alpha=.85,pad=1))
            ax.set(title=f'{alt} km | {label} | sinaliza se ψ {choice.direction} limiar',xlim=(4,19),ylim=(0,100))
            ax.yaxis.set_major_formatter(PercentFormatter(100));decorate(ax)
    for ax in axes[1]:ax.set_xlabel('Limiar angular (°)')
    for ax in axes[:,0]:ax.set_ylabel('Proporção (%)')
    handles,labels=axes[0,0].get_legend_handles_labels()
    fig.legend(handles,labels,loc='lower center',ncol=4,frameon=False)
    fig.tight_layout(rect=(0,.07,1,1));save(fig,'sensibilidade_limiar')
    fig,axes=plt.subplots(1,2,figsize=(11,4.8),sharey=True)
    for ax,alt in zip(axes,[340,525]):
        sub=v.loc[v.altitude_km.eq(alt)].set_index(['fs_height_m','lf_pct']).loc[GROUPS]
        xx=np.arange(4)
        for off,field,color,label in [(-.24,'tpr','#0072B2','Detecção'),(0,'fpr','#D55E00','Falsas ativações'),(.24,'flagged','#666666','Sinalizados')]:
            yy=sub[field].to_numpy();err=np.vstack([yy-sub[field+'_ci_low'],sub[field+'_ci_high']-yy])
            ax.bar(xx+off,100*yy,.23,color=color,label=label,yerr=100*err,capsize=2,error_kw=dict(lw=.8))
        ax.set(title=f'{alt} km',xticks=xx,xticklabels=[f'FS{h}\nLF{lf}%' for h,lf in GROUPS],ylim=(0,100))
        ax.yaxis.set_major_formatter(PercentFormatter(100));decorate(ax)
    axes[0].set_ylabel('Proporção (%)')
    handles,labels=axes[0].get_legend_handles_labels();fig.legend(handles,labels,loc='lower center',ncol=3,frameon=False)
    fig.tight_layout(rect=(0,.08,1,1));save(fig,'comparacao_limiares')


def report():
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,PageBreak,Image
    from reportlab.lib.styles import getSampleStyleSheet,ParagraphStyle
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.enums import TA_CENTER
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from matplotlib.font_manager import findfont, FontProperties
    for name,weight in [('ReportSans','normal'),('ReportSansBold','bold')]:
        pdfmetrics.registerFont(TTFont(name,findfont(FontProperties(family='Arial',weight=weight))))
    pdfmetrics.registerFontFamily('ReportSans',normal='ReportSans',bold='ReportSansBold',
                                  italic='ReportSans',boldItalic='ReportSansBold')
    m=pd.read_csv(OUT/'metricas_por_cenario.csv');v=m.loc[m.partition.eq('evaluation')]
    observations=pd.read_csv(OUT/'observacoes.csv')
    stability=[]
    for (alt,height),g in observations.groupby(['altitude_km','fs_height_m']):
        lo=g.loc[g.lf_pct.eq(20)].set_index('secondary_seed').sort_index()
        hi=g.loc[g.lf_pct.eq(50)].set_index('secondary_seed').sort_index()
        delta=(lo.min_rx_active_deg-hi.min_rx_active_deg).abs()
        stability.append(dict(altitude_km=alt,fs_height_m=height,snapshots=len(delta),
                              identical=int(delta.eq(0).sum()),identical_pct=100*delta.eq(0).mean(),
                              median_absolute_difference_deg=delta.median(),max_absolute_difference_deg=delta.max()))
    pd.DataFrame(stability).to_csv(OUT/'invariancia_angular_entre_lf.csv',index=False)
    c=pd.read_csv(OUT/'limiares_candidatos.csv');styles=getSampleStyleSheet()
    styles.add(ParagraphStyle(name='BodyCustom',fontName='ReportSans',fontSize=10.2,leading=14,spaceAfter=7))
    styles.add(ParagraphStyle(name='SmallCustom',fontName='ReportSans',fontSize=8.5,leading=11,spaceAfter=5))
    styles.add(ParagraphStyle(name='CellCustom',fontName='ReportSans',fontSize=8,leading=10))
    styles['Title'].fontName='ReportSansBold';styles['Title'].fontSize=19;styles['Title'].leading=23
    styles['Heading2'].fontName='ReportSansBold'
    styles['Heading2'].fontSize=12;styles['Heading2'].leading=15;styles['Heading2'].textColor=colors.HexColor('#164B6B')
    story=[];width=A4[0]-96
    def p(t,small=False):story.append(Paragraph(t,styles['SmallCustom' if small else 'BodyCustom']))
    def h(t):story.append(Paragraph(t,styles['Heading2']))
    def table(rows,widths):
        cells=[[Paragraph(str(x),styles['CellCustom']) for x in row] for row in rows]
        t=Table(cells,colWidths=widths,repeatRows=1,hAlign='LEFT')
        t.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#E7EFF4')),
            ('LINEBELOW',(0,0),(-1,0),.8,colors.HexColor('#335568')),
            ('LINEBELOW',(0,1),(-1,-1),.25,colors.HexColor('#CCD4D8')),
            ('TOPPADDING',(0,0),(-1,-1),5),('BOTTOMPADDING',(0,0),(-1,-1),5),('VALIGN',(0,0),(-1,-1),'TOP')]))
        story.append(t);story.append(Spacer(1,10))
    def key(r):return f'{int(r.altitude_km)} / {int(r.fs_height_m)} / {int(r.lf_pct)}'
    def rate(x):return f'{100*x:.1f}%'
    def interval(r,name):return f'{100*r[name]:.1f} [{100*r[name+"_ci_low"]:.1f}; {100*r[name+"_ci_high"]:.1f}]'
    story.append(Paragraph('Risco angular antes do handover',styles['Title']))
    p('Campanha 07 • DC-MSS-IMT × FS • análise exploratória das saídas existentes',True)
    h('Resultado principal')
    p('O indicador tem utilidade dependente do cenário. Em 340 km ele discrimina bem mais no LF50% do que no LF20%. Em 525 km, a discriminação é fraca e o sentido de maior risco é invertido. Nenhum limiar comum por constelação deve ser tratado como regra operacional validada para todos os cenários.')
    h('Indicador e população')
    p('ψ<sub>RX,min</sub> é o mínimo do ângulo fora do eixo da antena receptora FS entre os feixes ativos no estado inicial. Não é elevação, ângulo TX ou necessariamente o ângulo do maior contribuinte. O alvo é INR inicial &gt; −6 dB. Foram usados 10.000 snapshots em cada um dos oito cenários, sem duplicação pelas variantes de HO.')
    h('Seleção e avaliação separadas')
    p('Uma partição por semente secundária reservou 5.000 snapshots para seleção e 5.000 para avaliação por cenário. A mesma realização permaneceu no mesmo conjunto em todas as combinações. Testaram-se os sentidos &lt; e &gt;, em uma grade de 0,1° entre 0° e 180°. Escolheu-se, apenas na seleção, o maior J médio = TPR − FPR, com peso igual para as quatro combinações LF/altura de cada constelação. Empates priorizam menor FPR e depois menor limiar.')
    for r in c.itertuples():p(f'<b>{int(r.altitude_km)} km:</b> sinalizar se ψ<sub>RX,min</sub> {"&lt;" if r.direction=="<" else "&gt;"} <b>{r.threshold_deg:.1f}°</b>. J médio na seleção: {r.youden_macro:.3f}.')
    h('Resultados nos snapshots reservados')
    table([['km / FS m / LF %','AUC*','Detecção','Falsas ativações','Sinalizados','PPV']]+[
        [key(r),f'{r.auc_selected:.3f}',rate(r.tpr),rate(r.fpr),rate(r.flagged),rate(r.ppv)] for r in v.itertuples()],
        [102,52,80,93,85,width-412])
    p('* AUC no sentido escolhido por constelação. TPR = TP/(TP+FN); FPR = FP/(FP+TN); sinalizados = (TP+FP)/N; PPV = TP/(TP+FP). FPR não é a fração de falsos entre os sinalizados.',True)
    story.append(PageBreak())
    h('Incerteza e os dois sentidos da ROC')
    p('IC de 95%: 10.000 reamostragens com reposição dos snapshots de avaliação, com limiares fixados na seleção. As mesmas amostragens de seeds foram usadas entre cenários, preservando a dependência entre condições. AUC e taxas foram recalculadas; os limites são os percentis 2,5 e 97,5. Os intervalos são condicionais à partição e ao limiar escolhido, sem incorporar sua incerteza de seleção.')
    table([['km / FS / LF','AUC (&lt;), IC95%','AUC (&gt;), IC95%','AUC (&lt;), todos']]+[
        [key(r),f'{r.auc_lt:.3f} [{r.auc_lt_ci_low:.3f}; {r.auc_lt_ci_high:.3f}]',
         f'{r.auc_gt:.3f} [{r.auc_gt_ci_low:.3f}; {r.auc_gt_ci_high:.3f}]',
         f'{m.loc[(m.altitude_km==r.altitude_km)&(m.fs_height_m==r.fs_height_m)&(m.lf_pct==r.lf_pct)&(m.partition=="all"),"auc_lt"].iloc[0]:.3f}'] for r in v.itertuples()],
        [100,142,142,width-384])
    p('As AUC dos sentidos opostos somam 1, incluindo o tratamento de empates. AUC em todos os dados é descritiva; a avaliação do limiar utiliza apenas os snapshots reservados.',True)
    h('Contagens observadas e intervalos das taxas')
    table([['km / FS / LF','Críticos / N','TP / FN','FP / TN','TPR [%], IC95%','FPR [%], IC95%']]+[
        [key(r),f'{r.critical} / {r.n}',f'{r.tp} / {r.fn}',f'{r.fp} / {r.tn}',interval(r._asdict(),'tpr'),interval(r._asdict(),'fpr')] for r in v.itertuples()],
        [83,69,68,68,105,width-393])
    h('Como interpretar uma etapa de triagem')
    p('Um snapshot não sinalizado ainda pode ser crítico. Com estes limiares, cerca de 38% a 41% dos críticos ficam fora da triagem. O ganho de custo computacional não foi medido. Se a triagem bloquear a avaliação de INR/HO dos não sinalizados, esses falsos negativos precisam ser explicitamente reconhecidos.')
    p('Os oito cenários não formam 80.000 realizações independentes: compartilham 10.000 seeds. Por isso, a seleção equilibra cenários, mas não trata suas linhas como replicações independentes. A proporção de críticos e a PPV também dependem do LF.',True)
    story.append(PageBreak())
    h('340 km: discriminação dependente do fator de carga')
    story.append(Image(str(OUT/'roc_340km.png'),width=width,height=width*8.3/10))
    p('Figura 1. ROC na avaliação interna, com os dois sentidos do limiar. O marcador indica o candidato de 8,5°. Linha diagonal: discriminação aleatória. Todas as curvas usam INR inicial e o mínimo angular dos feixes ativos.',True)
    p('No LF50%, o indicador separa razoavelmente os dois grupos, com FPR baixa no ponto escolhido. No LF20%, detecção e falsas ativações ficam próximas: a triagem sinaliza muitos snapshots que já estavam abaixo do limiar de interferência. A altura FS produz diferenças pequenas frente à mudança de LF.')
    p('Em 340 km, o mínimo angular foi exatamente igual entre LF20% e LF50% nos 10.000 snapshots pareados, para ambas as alturas. Assim, o mesmo indicador e o mesmo limiar sinalizam as mesmas realizações, embora a condição de criticidade mude. Essa constatação ajuda a interpretar a diferença de FPR entre os fatores de carga.',True)
    p('A PPV alta em LF50% deve ser interpretada à luz de sua prevalência elevada de snapshots críticos. Ela não demonstra, isoladamente, boa triagem para os demais cenários.')
    story.append(PageBreak())
    h('525 km: sentido invertido e separação fraca')
    story.append(Image(str(OUT/'roc_525km.png'),width=width,height=width*8.3/10))
    p('Figura 2. ROC na avaliação interna. O candidato de 11,0° sinaliza valores maiores, e não menores. Isso descreve esta amostra e não estabelece uma lei física de crescimento da interferência com o ângulo.',True)
    p('O mínimo angular considera um único extremo geométrico, sem ponderar potência, ganho TX, perdas ou o número de feixes. Portanto, não é equivalente ao alinhamento do maior contribuinte. A inversão empírica não identifica, por si só, sua causa física.')
    p('Em 525 km, o mínimo angular também permaneceu idêntico entre os dois fatores de carga em 9.887 dos 10.000 snapshots pareados (98,87%), para ambas as alturas.',True)
    p('Com aproximadamente metade dos snapshots sinalizados, a detecção permanece perto de 59% e as falsas ativações entre 43% e 48%. O resultado sustenta apenas uma associação fraca, não uma regra confiável de acionamento.')
    story.append(PageBreak())
    h('Sensibilidade ao limiar e limites da conclusão')
    story.append(Image(str(OUT/'sensibilidade_limiar.png'),width=width,height=width*7.8/11))
    p('Figura 3. Taxas no conjunto de avaliação ao variar o limiar; linhas verticais: candidatos escolhidos previamente. Curvas sobrepostas indicam comportamento semelhante, não dados ausentes. Esta figura é descritiva e não foi usada para reajustar os candidatos.',True)
    p('<b>Conclusão:</b> um limiar por constelação é um candidato exploratório. Em 340 km ele pode ser informativo no LF50%, mas não generaliza bem ao LF20%. Em 525 km sua capacidade discriminante é limitada. Não recomendar seu uso como bloqueio obrigatório da verificação de INR sem validação adicional.')
    p('<b>Limitações:</b> avaliação interna em uma única partição; custos de falsos negativos e positivos não definidos; intervalos condicionais ao limiar fixado; resultados restritos à configuração FS, antenas, potência, frequência, geometria e atividade desta campanha. AUC não mede redução de INR, desempenho de HO ou economia de processamento.')
    h('Rastreabilidade e arquivos')
    p('Fontes: oito estados iniciais HO5 de D:/SHARC_outputs/07_TCC2_DC_MSS_to_FS, extraídos anteriormente de tcc2_links.delta.jsonl.gz. Foram conferidos SHA256 dos CSVs extraídos, tamanho/data dos arquivos originais, seeds, INR inicial nos snapshots brutos e erro de reconstrução do agregado inferior a 10<super>−7</super> dB. Nenhuma fonte original foi escrita.',True)
    p(f'Semente de partição: {PARTITION_SEED}. Semente bootstrap: {BOOTSTRAP_SEED}. Reamostragens: {B}. AUC verificada por integração da ROC e estatística de postos com empates. Fontes completas: fontes.json. Valores: metricas_por_cenario.csv, limiares_candidatos.csv e medias_macro_avaliacao.csv. Cada PNG possui CSV homônimo. Reprodução: analisar.py; --render-only usa as tabelas derivadas.',True)
    def footer(canvas,doc):
        canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#666666'))
        canvas.drawString(48,28,'TCC | Campanha 07 | Auditoria geométrica exploratória')
        canvas.drawRightString(A4[0]-48,28,str(doc.page))
    SimpleDocTemplate(str(OUT/'relatorio_risco_angular.pdf'),pagesize=A4,rightMargin=48,leftMargin=48,
        topMargin=42,bottomMargin=45,title='Risco angular antes do handover',author='Elaboração própria').build(story,onFirstPage=footer,onLaterPages=footer)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--render-only',action='store_true');args=parser.parse_args()
    numerical_checks()
    if not args.render_only:analyze()
    figures();report();print('FINISHED',OUT,flush=True)
