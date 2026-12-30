"""PIBIC-style two-panel figures; all source tables remain read-only."""
import logging
import sys
import json
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / '.venv/Lib/site-packages'))
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import AutoMinorLocator

OUT = HERE / 'figura7_ab_pibic'


def main():
    OUT.mkdir(exist_ok=True)
    paths = [HERE/'sensibilidade_limiar.csv', HERE/'limiares_candidatos.csv']
    for alt in [340, 525]:
        paths.extend([HERE/'painel_a_pibic'/f'figura7a_tcc_{alt}km.csv',
                      HERE/'painel_a_pibic'/f'figura7a_tcc_{alt}km_por_cenario.csv'])
    hashes = {str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    sweep = pd.read_csv(paths[0]); choices = pd.read_csv(paths[1])
    plt.rcParams.update({'font.family':'serif','font.size':12,'axes.labelsize':14,
                         'legend.fontsize':11,'xtick.labelsize':12,'ytick.labelsize':12})
    manifest = dict(sources_sha256=hashes, sample='5000 evaluation snapshots per scenario',
                    panel_a='Equal-weight mean of four LF/FS scenario risks, Q1-Q3 across scenarios, pointwise CP intervals adjusted alpha/4 as in PIBIC; not bootstrap',
                    panel_b='Equal-weight mean of four scenario rates at each threshold; candidates unchanged from selection sample',
                    limitation='Macro averages hide LF heterogeneity; descriptive figures, not operational validation',
                    tails=[])
    for alt in [340,525]:
        risk = pd.read_csv(HERE/'painel_a_pibic'/f'figura7a_tcc_{alt}km.csv')
        details = pd.read_csv(HERE/'painel_a_pibic'/f'figura7a_tcc_{alt}km_por_cenario.csv')
        subset = sweep.loc[sweep.altitude_km.eq(alt)]
        assert subset.groupby('threshold_deg').size().eq(4).all()
        rates = subset.groupby('threshold_deg',as_index=False)[['tpr','fpr','flagged']].mean()
        rates['fnr'] = 1-rates.tpr
        choice = choices.loc[choices.altitude_km.eq(alt)].iloc[0]
        risk['panel']='a';risk['altitude_km']=alt
        rates['panel']='b';rates['altitude_km']=alt
        rates['direction']=choice.direction
        rates['candidate_threshold_deg']=choice.threshold_deg
        basename=f'figura7_tcc_{alt}km'
        pd.concat([risk,rates],ignore_index=True).to_csv(OUT/f'{basename}.csv',index=False,encoding='utf-8-sig')
        fig, (left,right) = plt.subplots(1,2,figsize=(13.8,6.8))
        fig.subplots_adjust(left=.075,right=.985,bottom=.24,top=.91,wspace=.25)
        x=risk.angle_median_deg.to_numpy();y=risk.balanced_probability.to_numpy()*100
        band=left.fill_between(x,risk.scenario_q1.to_numpy()*100,risk.scenario_q3.to_numpy()*100,
                               color='.87',edgecolor='.8',alpha=.7,lw=1.1,label='faixa intercenários (Q1–Q3)')
        error=left.errorbar(x,y,yerr=np.stack([y-risk.ci95_low.to_numpy()*100,risk.ci95_high.to_numpy()*100-y]),
                           color='#009E73',marker='o',ms=7,lw=2.3,elinewidth=1.8,capsize=4.5,
                           label='média entre cenarios e barras de incerteza')
        left.set_ylabel('Probabilidade empírica de evento crítico [%]')
        left.set_xlabel(r'$\psi_{\mathrm{RX,min}}$ [graus]',labelpad=9)
        left.set_xlim(risk.bin_left_deg.min()-.5,risk.bin_right_deg.max()+.5)
        left.legend(handles=[band,error],loc='upper center',bbox_to_anchor=(.5,-.19),frameon=False,ncol=1)
        left.text(.96,.04,'n = 2000 por faixa',transform=left.transAxes,ha='right',color='.45',fontsize=11)
        specifications=[('tpr','#0072B2','eventos críticos detectados'),
                        ('fpr','#E69F00','falsas ativações'),
                        ('flagged','#777777','ativações totais'),
                        ('fnr','#C43D32','críticos não detectados')]
        for field,color,label in specifications:
            right.plot(rates.threshold_deg,rates[field]*100,color=color,lw=2,label=label)
        right.axvline(choice.threshold_deg,color='.25',ls='--',lw=1.5)
        value=f'{choice.threshold_deg:.1f}'.replace('.','{,}')
        right.text(.97,.95,fr'Candidato: $\psi_{{\mathrm{{RX,min}}}} {choice.direction} {value}^\circ$',
                   transform=right.transAxes,ha='right',va='top',fontsize=11,
                   bbox=dict(facecolor='white',edgecolor='none',alpha=.9,pad=3))
        right.set_ylabel('Taxa [%]')
        right.set_xlabel(r'Limiar candidato $\psi_{\mathrm{th}}$ [graus]',labelpad=9)
        right.set_xlim(5,20)
        right.legend(loc='upper center',bbox_to_anchor=(.5,-.19),ncol=2,frameon=False,columnspacing=1.2)
        for ax,letter in zip([left,right],['a','b']):
            ax.set_ylim(-1.5,102)
            ax.set_yticks(np.arange(0,101,20))
            ax.grid(color='.88',lw=.8)
            ax.tick_params(which='both',direction='in',top=True,right=True)
            ax.xaxis.set_minor_locator(AutoMinorLocator(2));ax.yaxis.set_minor_locator(AutoMinorLocator(2))
            ax.text(-.04,1.04,f'({letter})',transform=ax.transAxes,fontsize=18,fontweight='bold')
        fig.savefig(OUT/f'{basename}.png',dpi=400,bbox_inches='tight',facecolor='white')
        plt.close(fig)
        last=risk.iloc[-1];d=details.loc[details.bin_id.eq(last.bin_id)]
        assert d.n.sum()==last.n_total
        manifest['tails'].append(dict(altitude_km=alt,bin_left_deg=last.bin_left_deg,bin_right_deg=last.bin_right_deg,
                                     n=int(d.n.sum()),critical=int(d.critical.sum()),balanced_risk=float(last.balanced_probability)))
    assert hashes=={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    manifest['unchanged_sources']=True
    (OUT/'metodo_e_contagens.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(manifest['tails'],indent=2));print(OUT)


if __name__=='__main__':
    main()
