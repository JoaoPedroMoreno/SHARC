"""Scientific adaptation of PIBIC figure 7 using held-out campaign 07 data.

Only derived artifacts are written. No SHARC imports or simulation calls.
"""
import logging
import sys
from pathlib import Path
import hashlib
import json
import argparse

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / '.venv/Lib/site-packages'))
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import AutoMinorLocator

OUT = HERE / 'figura7_tcc'
B = 10000
SEED = 20260727
NBINS = 10
ONE_DEGREE = False
LF_COLORS = {20: '#0072B2', 50: '#D55E00'}
RATE_COLORS = {'tpr': '#0072B2', 'fpr': '#E69F00',
               'flagged': '#777777', 'fnr': '#C43D32'}
RATE_LABELS = {'tpr': 'Críticos detectados', 'fpr': 'Falsas ativações',
               'flagged': 'Sinalizados (total)', 'fnr': 'Críticos não detectados'}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def risk_bootstrap(x, y, edges):
    n_bins = len(edges)-1
    assert (x >= edges[0]).all() and (x < edges[-1]).all()
    bins = np.searchsorted(edges[1:-1], x, side='right')
    n = np.bincount(bins, minlength=n_bins)
    k = np.bincount(bins[y], minlength=n_bins)
    assert n.sum() == 5000
    # Resetting the seed preserves joint resampling across aligned scenarios.
    rng = np.random.default_rng(SEED)
    estimates = np.full((B, n_bins),np.nan)
    for start in range(0, B, 100):
        size = min(100, B-start)
        idx = rng.integers(0, len(x), size=(size, len(x)))
        bb = bins[idx] + n_bins*np.arange(size)[:, None]
        nn = np.bincount(bb.ravel(), minlength=size*n_bins).reshape(size, n_bins)
        kk = np.bincount(bb[y[idx]], minlength=size*n_bins).reshape(size, n_bins)
        estimates[start:start+size] = np.divide(kk,nn,out=np.full(nn.shape,np.nan),where=nn>0)
    lo=np.full(n_bins,np.nan);hi=lo.copy()
    lo[n>0], hi[n>0] = np.nanquantile(estimates[:,n>0], [.025, .975], axis=0)
    rows = []
    for j in range(n_bins):
        v = x[bins == j]
        rows.append(dict(panel='a',bin_id=j+1,bin_left_deg=edges[j],
                         bin_right_deg=edges[j+1],x_deg=float(np.median(v)) if n[j] else (edges[j]+edges[j+1])/2,
                         observed_angle_min_deg=v.min() if n[j] else np.nan,observed_angle_max_deg=v.max() if n[j] else np.nan,
                         n_snapshots=int(n[j]),critical_count=int(k[j]),
                         risk=k[j]/n[j] if n[j] else np.nan,ci95_low=lo[j],ci95_high=hi[j],
                         bootstrap_degenerate=bool(n[j]>0 and k[j] in (0,n[j]))))
    return rows


def calculate():
    files = [HERE/name for name in ['observacoes.csv','sensibilidade_limiar.csv',
                                     'limiares_candidatos.csv','metricas_por_cenario.csv']]
    hashes = {str(p): digest(p) for p in files}
    data = pd.read_csv(files[0])
    sweep = pd.read_csv(files[1])
    choices = pd.read_csv(files[2])
    metrics = pd.read_csv(files[3])
    provenance = dict(sources_sha256=hashes,bootstrap_seed=SEED,bootstrap_resamples=B,
        bin_method='10 pooled-angle quantiles within each altitude, selected on selection partition only; outer limits extended to infinity',
        population='initial active beams; one minimum RX off-axis angle per snapshot',
        critical='initial INR > -6 dB',partition='evaluation only (5000 snapshots per scenario)',
        confidence='pointwise percentile bootstrap 2.5/97.5, fixed bins; paired seed resampling across conditions',
        caveat='Conditional internal evaluation, not operational validation. Bins are not equal-width; joined medians are not a fitted continuous law. Zero/all-event percentile bootstrap intervals are degenerate, not evidence of zero uncertainty.',
        threshold_caveat='Candidates were fixed previously on disjoint selection snapshots. No candidate is adjusted here.',
        missing='No new Monte Carlo simulations, no inferred INR or angle values')
    if ONE_DEGREE:
        provenance['bin_method']='fixed one-degree bins [5,6), ... [19,20); no data outside this domain; empty bins have NaN risk, never zero'
        provenance['caveat']='Descriptive refinement after examining the previous figure. Pointwise bootstrap CIs, not simultaneous. Sparse tail bins have greater uncertainty. Thresholds and evaluation population unchanged.'
    for alt in [340,525]:
        all_alt = data.loc[data.altitude_km.eq(alt)]
        selection = all_alt.loc[all_alt.partition.eq('selection')]
        evaluation = all_alt.loc[all_alt.partition.eq('evaluation')]
        edges = np.arange(5.,21.) if ONE_DEGREE else np.quantile(selection.min_rx_active_deg, np.linspace(0,1,NBINS+1))
        assert (np.diff(edges)>0).all()
        if not ONE_DEGREE:edges[0],edges[-1] = -np.inf,np.inf
        risk=[];reference_seeds=None
        for (height,lf),g in evaluation.groupby(['fs_height_m','lf_pct']):
            g=g.sort_values('secondary_seed')
            seeds=g.secondary_seed.to_numpy()
            assert len(g)==5000 and g.secondary_seed.is_unique
            if reference_seeds is None:reference_seeds=seeds
            np.testing.assert_array_equal(reference_seeds,seeds)
            x=g.min_rx_active_deg.to_numpy();y=g.inr_before_db.to_numpy()>-6
            np.testing.assert_array_equal(y,g.critical)
            rows=risk_bootstrap(x,y,edges)
            for r in rows:r.update(altitude_km=alt,fs_height_m=height,lf_pct=lf,partition='evaluation')
            risk.extend(rows)
            print('BINS',alt,height,lf,'n range',min(r['n_snapshots'] for r in rows),max(r['n_snapshots'] for r in rows),flush=True)
        r=pd.DataFrame(risk)
        rates=sweep.loc[sweep.altitude_km.eq(alt)].copy()
        rates['fnr']=1-rates.tpr
        rates['panel']='b';rates['x_deg']=rates.threshold_deg
        choice=choices.loc[choices.altitude_km.eq(alt)].iloc[0]
        for (height,lf),g in rates.groupby(['fs_height_m','lf_pct']):
            base=metrics.loc[metrics.altitude_km.eq(alt)&metrics.fs_height_m.eq(height)&metrics.lf_pct.eq(lf)&metrics.partition.eq('evaluation')].iloc[0]
            fixed=g.loc[np.isclose(g.threshold_deg,choice.threshold_deg)].iloc[0]
            np.testing.assert_allclose(fixed[['tpr','fpr','flagged']].astype(float),base[['tpr','fpr','flagged']].astype(float),atol=1e-12)
            assert np.allclose(g.tpr+g.fnr,1)
        combined=pd.concat([r,rates],ignore_index=True)
        combined['candidate_threshold_deg']=choice.threshold_deg
        combined['candidate_direction']=choice.direction
        combined.to_csv(OUT/f'figura7_tcc_{alt}km.csv',index=False,encoding='utf-8-sig')
    assert hashes=={str(p):digest(p) for p in files}
    provenance['source_files_unchanged']=True
    (OUT/'metodo_e_validacao.json').write_text(json.dumps(provenance,ensure_ascii=False,indent=2),encoding='utf-8')


def axes_style(ax):
    ax.set_ylim(-2,102)
    ax.set_yticks(np.arange(0,101,20))
    ax.grid(color='.88',lw=.65,zorder=0)
    ax.tick_params(which='both',direction='in',top=True,right=True)
    ax.xaxis.set_minor_locator(AutoMinorLocator(2))
    ax.yaxis.set_minor_locator(AutoMinorLocator(2))
    for spine in ax.spines.values():spine.set_linewidth(.9)


def figures():
    plt.rcParams.update({'font.family':'serif','font.size':12,'axes.labelsize':13,
                        'legend.fontsize':10.5,'xtick.labelsize':11,'ytick.labelsize':11,
                        'axes.unicode_minus':True})
    for alt in [340,525]:
        df=pd.read_csv(OUT/f'figura7_tcc_{alt}km.csv')
        risk=df.loc[df.panel.eq('a')];rates=df.loc[df.panel.eq('b')]
        th=float(df.candidate_threshold_deg.iloc[0]);direction=df.candidate_direction.iloc[0]
        fig=plt.figure(figsize=(13.8,7.7),facecolor='white')
        grid=fig.add_gridspec(2,2,width_ratios=[1,1.1],wspace=.25,hspace=.24,
                             left=.075,right=.985,top=.925,bottom=.21)
        ax=fig.add_subplot(grid[:,0]);right=[fig.add_subplot(grid[0,1]),fig.add_subplot(grid[1,1])]
        for (lf,h),g in risk.groupby(['lf_pct','fs_height_m']):
            g=g.sort_values('bin_id');x=g.x_deg.to_numpy();y=100*g.risk.to_numpy()
            err=np.stack([y-100*g.ci95_low.to_numpy(),100*g.ci95_high.to_numpy()-y])
            ax.errorbar(x,y,yerr=err,color=LF_COLORS[int(lf)],ls='-' if h==20 else '--',
                        marker='o' if h==20 else 's',mfc=LF_COLORS[int(lf)] if h==20 else 'white',
                        ms=5 if h==20 else 4,lw=1.55 if h==20 else 1.1,elinewidth=.9,capsize=2.5,
                        label=f'LF = {int(lf)}%, FS = {int(h)} m',zorder=3)
        leftmin=float(risk.observed_angle_min_deg.min());leftmax=float(risk.observed_angle_max_deg.max())
        limits=(4.8,20) if ONE_DEGREE else (np.floor(leftmin)-.3,np.ceil(leftmax)+.3)
        ax.set_xlim(limits)
        if ONE_DEGREE:
            ax.axvspan(leftmax,20,color='.93',zorder=0)
            ax.axvline(leftmax,color='.55',ls=':',lw=1)
            ax.text((leftmax+20)/2,50,'Sem observações',rotation=90,ha='center',va='center',color='.4',fontsize=11)
        ax.set_xlabel(r'$\psi_{\mathrm{RX,min}}$ [graus]')
        ax.set_ylabel('Probabilidade de snapshot crítico [%]')
        axes_style(ax)
        ax.text(0,1.035,'(a)',transform=ax.transAxes,fontweight='bold',fontsize=16)
        ax.text(.97,.98,f'{alt} km',transform=ax.transAxes,ha='right',va='top',
                bbox=dict(facecolor='white',edgecolor='none',pad=3),fontsize=12)
        ax.legend(loc='upper center',bbox_to_anchor=(.5,-.115),ncol=2,frameon=False,columnspacing=1.0)
        nlo=int(risk.loc[risk.n_snapshots.gt(0),'n_snapshots'].min());nhi=int(risk.n_snapshots.max())
        bin_note='Faixas de 1°; ' if ONE_DEGREE else ''
        ax.text(.5,-.245,f'{bin_note}IC95% pontual; n = {nlo}–{nhi}',
                ha='center',transform=ax.transAxes,fontsize=10)
        for axis,lf in zip(right,[20,50]):
            for (h,metric),_ in [((h,m),None) for h in [20,40] for m in RATE_COLORS]:
                g=rates.loc[rates.fs_height_m.eq(h)&rates.lf_pct.eq(lf)].sort_values('x_deg')
                axis.plot(g.x_deg,100*g[metric],color=RATE_COLORS[metric],
                          ls='-' if h==20 else '--',lw=1.8 if h==20 else 1.0)
            axis.axvline(th,color='.2',ls=':',lw=1.3,zorder=4)
            axis.text(.025,.96,f'LF = {lf}%',transform=axis.transAxes,va='top',
                      bbox=dict(facecolor='white',edgecolor='none',pad=2),fontsize=11)
            axis.set_xlim(limits);axis.set_ylabel('Taxa [%]');axes_style(axis)
        right[0].text(0,1.08,'(b)',transform=right[0].transAxes,fontweight='bold',fontsize=16)
        threshold_label=f'{th:.1f}'.replace('.', '{,}')
        right[0].text(1,1.08,fr'Candidato: $\psi_{{\mathrm{{RX,min}}}} {direction} {threshold_label}^\circ$',
                      transform=right[0].transAxes,ha='right',fontsize=11)
        right[0].tick_params(labelbottom=False)
        right[1].set_xlabel(r'Limiar candidato $\psi_{\mathrm{th}}$ [graus]')
        handles=[Line2D([0],[0],color=RATE_COLORS[m],lw=2,label=RATE_LABELS[m]) for m in RATE_COLORS]
        right[1].legend(handles=handles,loc='upper center',bbox_to_anchor=(.5,-.26),ncol=2,
                        frameon=False,columnspacing=1.1,handlelength=2.0)
        right[1].text(.5,-.55,'FS = 20 m: contínua     FS = 40 m: tracejada',
                      ha='center',transform=right[1].transAxes,fontsize=10)
        fig.savefig(OUT/f'figura7_tcc_{alt}km.png',dpi=400,bbox_inches='tight',facecolor='white')
        plt.close(fig)


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--render-only',action='store_true')
    parser.add_argument('--one-degree-bins',action='store_true')
    args=parser.parse_args();ONE_DEGREE=args.one_degree_bins
    if ONE_DEGREE:OUT=HERE/'figura7_tcc_faixas_1grau'
    OUT.mkdir(exist_ok=True)
    if not args.render_only:calculate()
    figures()
    print('FINISHED',OUT,flush=True)
