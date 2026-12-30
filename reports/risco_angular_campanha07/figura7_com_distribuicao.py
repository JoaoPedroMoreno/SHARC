"""Add observed angular frequencies without modifying previous analysis files."""
import logging
import sys
from pathlib import Path
import hashlib
import json

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / '.venv/Lib/site-packages'))
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import AutoMinorLocator

OUT = HERE / 'figura7_tcc_distribuicao'
COLORS = {20: '#0072B2', 50: '#D55E00'}
RATES = [('tpr', '#0072B2', 'Críticos detectados'),
         ('fpr', '#E69F00', 'Falsas ativações'),
         ('flagged', '#777777', 'Sinalizados (total)'),
         ('fnr', '#C43D32', 'Críticos não detectados')]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def style(ax):
    ax.grid(color='.88', lw=.65)
    ax.tick_params(which='both', direction='in', top=True, right=True)
    ax.xaxis.set_minor_locator(AutoMinorLocator(2))
    ax.yaxis.set_minor_locator(AutoMinorLocator(2))
    ax.set_xlim(5, 20)
    ax.set_xticks(np.arange(6, 21, 2))
    for spine in ax.spines.values():
        spine.set_linewidth(.9)


def main():
    OUT.mkdir(exist_ok=True)
    plt.rcParams.update({'font.family': 'serif', 'font.size': 12,
                         'axes.labelsize': 12, 'legend.fontsize': 10.5,
                         'xtick.labelsize': 11, 'ytick.labelsize': 11})
    observations_path = HERE / 'observacoes.csv'
    hashes = {str(observations_path): sha(observations_path)}
    observations = pd.read_csv(observations_path)
    observations = observations.loc[observations.partition.eq('evaluation')]
    checks = []
    for altitude in [340, 525]:
        source = HERE / 'figura7_tcc_faixas_1grau' / f'figura7_tcc_{altitude}km.csv'
        hashes[str(source)] = sha(source)
        data = pd.read_csv(source)
        risk = data.loc[data.panel.eq('a')].copy()
        rates = data.loc[data.panel.eq('b')].copy()
        frequency = risk.copy()
        frequency['panel'] = 'distribuicao_angular'
        frequency['frequency_pct'] = np.nan
        frequency['scenario_n'] = 5000
        for (height, lf), group in frequency.groupby(['fs_height_m', 'lf_pct']):
            group = group.sort_values('bin_id')
            raw = observations.loc[observations.altitude_km.eq(altitude)
                                   & observations.fs_height_m.eq(height)
                                   & observations.lf_pct.eq(lf)]
            counts, _ = np.histogram(raw.min_rx_active_deg, bins=np.arange(5, 21))
            np.testing.assert_array_equal(counts, group.n_snapshots)
            assert len(raw) == counts.sum() == 5000
            frequency.loc[group.index, 'frequency_pct'] = 100*counts/len(raw)
            checks.append(dict(altitude_km=altitude, fs_height_m=int(height), lf_pct=int(lf),
                               n=int(counts.sum()), frequency_sum_pct=float(100*counts.sum()/len(raw)),
                               zero_bins=int((counts == 0).sum())))
        frequency['x_deg'] = (frequency.bin_left_deg + frequency.bin_right_deg)/2
        # Conditional risk remains missing in empty bins; only occurrence is zero.
        assert frequency.loc[frequency.n_snapshots.eq(0), 'frequency_pct'].eq(0).all()
        assert risk.loc[risk.n_snapshots.eq(0), 'risk'].isna().all()
        combined = pd.concat([data, frequency], ignore_index=True)
        basename = f'figura7_tcc_{altitude}km_distribuicao'
        combined.to_csv(OUT / f'{basename}.csv', index=False, encoding='utf-8-sig')
        fig, axes = plt.subplots(2, 2, figsize=(14, 9.6),
                                 gridspec_kw={'width_ratios': [1, 1.1], 'height_ratios': [1.2, 1]})
        fig.subplots_adjust(left=.075, right=.985, top=.94, bottom=.18, wspace=.27, hspace=.32)
        risk_ax, freq_ax = axes[0, 0], axes[1, 0]
        maximum = float(risk.observed_angle_max_deg.max())
        for (lf, height), group in risk.groupby(['lf_pct', 'fs_height_m']):
            group = group.sort_values('bin_id')
            y = group.risk.to_numpy()*100
            err = np.stack([y-group.ci95_low.to_numpy()*100, group.ci95_high.to_numpy()*100-y])
            risk_ax.errorbar(group.x_deg, y, yerr=err, color=COLORS[int(lf)],
                             ls='-' if height == 20 else '--', marker='o' if height == 20 else 's',
                             mfc=COLORS[int(lf)] if height == 20 else 'white', ms=4,
                             lw=1.5 if height == 20 else 1.0, capsize=2.5, elinewidth=.8)
        risk_ax.axvspan(maximum, 20, color='.94', zorder=0)
        risk_ax.text((maximum+20)/2, 50, 'Não estimável', rotation=90,
                     ha='center', va='center', color='.4', fontsize=10)
        risk_ax.axvline(maximum, color='.55', ls=':', lw=1)
        risk_ax.set_ylim(-2, 102)
        risk_ax.set_ylabel('Criticidade dentro da faixa [%]')
        risk_ax.set_xlabel(r'$\psi_{\mathrm{RX,min}}$ [graus]')
        risk_ax.set_title(f'(a) Risco condicional e IC95% ({altitude} km)', loc='left', fontsize=12)
        for (lf, height), group in frequency.groupby(['lf_pct', 'fs_height_m']):
            group = group.sort_values('bin_id')
            freq_ax.stairs(group.frequency_pct, np.arange(5, 21), baseline=None,
                           color=COLORS[int(lf)], ls='-' if height == 20 else '--',
                           lw=1.8 if height == 20 else 1.0)
        empty = frequency.groupby('bin_id').n_snapshots.sum().eq(0)
        empty_ids = empty.index[empty]
        positions = frequency.drop_duplicates('bin_id').set_index('bin_id').loc[empty_ids, 'x_deg']
        freq_ax.scatter(positions, np.zeros(len(positions)), color='.2', s=16, zorder=4)
        freq_ax.annotate('0% observado', xy=(float(positions.iloc[-1]), 0),
                         xytext=(19.8, 4), ha='right', fontsize=10,
                         arrowprops=dict(arrowstyle='->', color='.3', lw=.8))
        freq_ax.set_ylim(-1, max(10, float(frequency.frequency_pct.max())*1.23))
        freq_ax.set_ylabel('Snapshots na faixa / total [%]')
        freq_ax.set_xlabel(r'Faixa de $\psi_{\mathrm{RX,min}}$ [graus]')
        freq_ax.set_title('(b) Distribuição observada (faixas de 1°)', loc='left', fontsize=12)
        freq_ax.text(.025, .94, 'N = 5.000 por cenário', transform=freq_ax.transAxes, va='top', fontsize=10)
        handles = [Line2D([0], [0], color=COLORS[lf], ls='-' if height == 20 else '--',
                           label=f'LF = {lf}%, FS = {height} m')
                   for lf in [20, 50] for height in [20, 40]]
        freq_ax.legend(handles=handles, loc='upper center', bbox_to_anchor=(.5, -.24),
                        ncol=2, frameon=False, columnspacing=1)
        threshold = float(data.candidate_threshold_deg.iloc[0])
        sense = data.candidate_direction.iloc[0]
        for axis, lf, letter in zip(axes[:, 1], [20, 50], ['c', 'd']):
            for height in [20, 40]:
                group = rates.loc[rates.fs_height_m.eq(height)&rates.lf_pct.eq(lf)].sort_values('x_deg')
                for metric, color, _ in RATES:
                    axis.plot(group.x_deg, group[metric]*100, color=color,
                              ls='-' if height == 20 else '--', lw=1.8 if height == 20 else 1)
            axis.axvline(threshold, color='.2', ls=':', lw=1.3)
            axis.set_ylim(-2, 102)
            axis.set_ylabel('Taxa [%]')
            axis.set_xlabel(r'Limiar candidato $\psi_{\mathrm{th}}$ [graus]')
            value = f'{threshold:.1f}'.replace('.', '{,}')
            axis.set_title(fr'({letter}) LF = {lf}%: $\psi_{{\mathrm{{RX,min}}}} {sense} {value}^\circ$',
                           loc='left', fontsize=12)
        handles = [Line2D([0], [0], color=color, lw=2, label=label) for _, color, label in RATES]
        axes[1, 1].legend(handles=handles, loc='upper center', bbox_to_anchor=(.5, -.24),
                          ncol=2, frameon=False, columnspacing=1)
        axes[1, 1].text(.5, -.49, 'FS20: contínua; FS40: tracejada',
                        transform=axes[1, 1].transAxes, ha='center', fontsize=10)
        for axis in axes.flat:
            style(axis)
        fig.savefig(OUT / f'{basename}.png', dpi=400, bbox_inches='tight', facecolor='white')
        plt.close(fig)
    for filename, original in hashes.items():
        assert sha(Path(filename)) == original
    (OUT / 'validacao.json').write_text(json.dumps(dict(sources_sha256=hashes, checks=checks,
        unchanged_sources=True, bootstrap='Existing conditional-risk estimates retained, not recomputed',
        frequency='100*n_in_bin/5000, independently checked against evaluation observations',
        empty_bins='frequency_pct=0, conditional risk remains missing'), indent=2), encoding='utf-8')
    print(OUT)


if __name__ == '__main__':
    main()
