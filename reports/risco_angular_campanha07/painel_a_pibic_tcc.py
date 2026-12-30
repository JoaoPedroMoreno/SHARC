"""Reproduce PIBIC panel (a), separately for each TCC constellation."""
import logging
import sys
import json
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / '.venv/Lib/site-packages'))
import numpy as np
import pandas as pd
from scipy.stats import beta
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import AutoMinorLocator

OUT = HERE / 'painel_a_pibic'


def cp(k, n, alpha):
    return (0. if k == 0 else beta.ppf(alpha/2, k, n-k+1),
            1. if k == n else beta.ppf(1-alpha/2, k+1, n-k))


def main():
    OUT.mkdir(exist_ok=True)
    source = HERE / 'observacoes.csv'
    before = hashlib.sha256(source.read_bytes()).hexdigest()
    data = pd.read_csv(source)
    data = data.loc[data.partition.eq('evaluation')].copy()
    plt.rcParams.update({'font.family': 'serif', 'font.size': 14,
                         'axes.labelsize': 16, 'legend.fontsize': 12,
                         'xtick.direction': 'in', 'ytick.direction': 'in'})
    for alt in [340, 525]:
        frame = data.loc[data.altitude_km.eq(alt)].copy()
        assert len(frame) == 20000
        edges = np.quantile(frame.min_rx_active_deg, np.linspace(0, 1, 11))
        assert (np.diff(edges) > 0).all()
        frame['bin'] = pd.cut(frame.min_rx_active_deg, edges, labels=False, include_lowest=True)
        assert frame.bin.notna().all()
        records = []; detailed = []
        for index, group in frame.groupby('bin', sort=True):
            probabilities = []; bounds = []; counts = []
            for (height, lf), sub in group.groupby(['fs_height_m', 'lf_pct']):
                n = len(sub); k = int(sub.inr_before_db.gt(-6).sum())
                low, high = cp(k, n, .05/4)
                probabilities.append(k/n); bounds.append([low, high]); counts.append(n)
                detailed.append(dict(bin_id=int(index)+1, altitude_km=alt,
                                     fs_height_m=height, lf_pct=lf, n=n, critical=k,
                                     probability=k/n, adjusted_cp_low=low, adjusted_cp_high=high))
            assert len(probabilities) == 4
            ci = np.mean(bounds, axis=0)
            q1, q3 = np.quantile(probabilities, [.25, .75])
            records.append(dict(bin_id=int(index)+1, bin_left_deg=edges[int(index)],
                                bin_right_deg=edges[int(index)+1],
                                angle_median_deg=group.min_rx_active_deg.median(),
                                balanced_probability=np.mean(probabilities),
                                ci95_low=ci[0], ci95_high=ci[1], scenario_q1=q1, scenario_q3=q3,
                                n_total=len(group), n_min_scenario=min(counts), n_max_scenario=max(counts)))
        table = pd.DataFrame(records)
        assert table.n_total.sum() == len(frame)
        stem = f'figura7a_tcc_{alt}km'
        table.to_csv(OUT / f'{stem}.csv', index=False, encoding='utf-8-sig')
        pd.DataFrame(detailed).to_csv(OUT / f'{stem}_por_cenario.csv', index=False, encoding='utf-8-sig')
        fig, ax = plt.subplots(figsize=(7.6, 6.4))
        x = table.angle_median_deg.to_numpy(); y = table.balanced_probability.to_numpy()*100
        band = ax.fill_between(x, table.scenario_q1.to_numpy()*100, table.scenario_q3.to_numpy()*100,
                               facecolor='.88', edgecolor='.8', lw=1.2, alpha=.7,
                               label='faixa intercenários (Q1–Q3)')
        bars = ax.errorbar(x, y, yerr=np.stack([y-table.ci95_low.to_numpy()*100,
                                              table.ci95_high.to_numpy()*100-y]),
                          color='#009E73', marker='o', ms=8, lw=2.3,
                          elinewidth=2, capsize=5, capthick=2,
                          label='estimativa balanceada e IC95%')
        ax.set_xlabel(r'$\psi_{\mathrm{RX,min}}$ [graus]', labelpad=12)
        ax.set_ylabel('Probabilidade empírica de evento crítico [%]', labelpad=12)
        ax.set_xlim(float(edges[0])-.6, float(edges[-1])+.6)
        ax.set_ylim(0, 100)
        ax.set_xticks(np.arange(6, np.ceil(edges[-1])+1, 2))
        ax.grid(color='.88', lw=.9)
        ax.tick_params(which='both', direction='in', top=True, right=True)
        ax.xaxis.set_minor_locator(AutoMinorLocator(2))
        ax.yaxis.set_minor_locator(AutoMinorLocator(2))
        ax.legend(handles=[band, bars], loc='upper right', frameon=False)
        n_min, n_max = table.n_total.min(), table.n_total.max()
        n_label = str(n_min) if n_min == n_max else f'{n_min}–{n_max}'
        ax.text(.97, .035, f'n = {n_label} por faixa', transform=ax.transAxes,
                ha='right', color='.45', fontsize=12)
        ax.text(-.1, 1.025, '(a)', transform=ax.transAxes, fontsize=19, fontweight='bold')
        fig.tight_layout()
        fig.savefig(OUT / f'{stem}.png', dpi=400, bbox_inches='tight', facecolor='white')
        plt.close(fig)
    assert hashlib.sha256(source.read_bytes()).hexdigest() == before
    (OUT / 'metodo.json').write_text(json.dumps(dict(
        source=str(source), sha256=before, source_unchanged=True,
        population='5000 evaluation snapshots per scenario; four LF/height scenarios per altitude',
        bins='10 descriptive pooled-angle quantile bins, separately per altitude',
        estimate='Equal-weight average of four within-bin scenario probabilities, critical means INR initial > -6 dB',
        grey_band='Q1-Q3 of four scenario probabilities, not confidence interval',
        intervals='Same construction as PIBIC: Clopper-Pearson per scenario, alpha=0.05/4, average endpoints. Pointwise across bins, not simultaneous across the whole curve. Not bootstrap.',
        caveat='Angular distribution and empty-bin risk are not plotted. No extrapolation or assumed zeros. This aggregated description masks LF-specific differences.'
    ), indent=2, ensure_ascii=False), encoding='utf-8')
    print(OUT)


if __name__ == '__main__':
    main()
