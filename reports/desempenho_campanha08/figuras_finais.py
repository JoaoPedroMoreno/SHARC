"""Three chapter-4 figures from validated derived tables; raw outputs untouched."""
from pathlib import Path
import logging
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / '.venv/Lib/site-packages'))
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch

HERE = Path(__file__).resolve().parent
DEST = HERE / 'figuras_finais_capitulo4'
DATA = pd.read_csv(HERE / 'metricas.csv')
COLORS = {20: '#0072B2', 50: '#D55E00'}


def style(ax):
    ax.minorticks_on()
    ax.tick_params(which='both', direction='in', top=True, right=True)
    ax.grid(alpha=.18)


def series(alt, lf, height, tech):
    settings = range(10, 101, 10) if tech == 'PBO' else range(5, 31, 5)
    rows = []
    for x in [0] + list(settings):
        mode = 'BASELINE' if x == 0 else f'{tech}{x}' + ('km' if tech == 'PBO' else '')
        source_height = height if mode.startswith('HO') else 20
        match = DATA[(DATA.altitude_km == alt) & (DATA.lf_pct == lf) &
                     (DATA.fs_height_m == source_height) & (DATA['mode'] == mode)]
        assert len(match) == 1 and bool(match.iloc[0]['complete'])
        row = match.iloc[0].to_dict()
        row.update(technique=tech, mitigation_setting=x,
                   display_fs_height_m=height,
                   baseline_shared_from_fs20=(source_height != height))
        rows.append(row)
    return pd.DataFrame(rows)


def draw(ax, frame, key, color, height):
    x = frame.mitigation_setting.to_numpy()
    y = frame[key].to_numpy()
    ax.fill_between(x, frame[key+'_low'].to_numpy(), frame[key+'_high'].to_numpy(),
                    color=color, alpha=.13, linewidth=0)
    ax.plot(x, y, color=color, ls='-' if height == 20 else '--',
            marker='o' if height == 20 else 's', ms=4, lw=1.6,
            markerfacecolor=color if height == 20 else 'white')


def make(name, key, ylabel, outage=False):
    fig, axes = plt.subplots(2, 2, figsize=(11, 8.5))
    records = []
    for row, alt in enumerate([340, 525]):
        for col, tech in enumerate(['PBO', 'HO']):
            ax = axes[row, col]
            inset = ax.inset_axes([.16, .32, .78, .42]) if outage else None
            for lf in [20, 50]:
                for height in ([20] if tech == 'PBO' else [20, 40]):
                    frame = series(alt, lf, height, tech)
                    draw(ax, frame, key, COLORS[lf], height)
                    if inset is not None:
                        draw(inset, frame, key, COLORS[lf], height)
                    records.append(frame.assign(plotted_metric=key,
                                               plotted_value=frame[key],
                                               ci95_low=frame[key+'_low'],
                                               ci95_high=frame[key+'_high']))
                baseline = frame.iloc[0][key]
                if not outage:
                    ax.axhline(baseline, color=COLORS[lf], ls=':', lw=1.1)
                ax.plot(0, baseline, 'D', color='black', ms=4, zorder=6)
            ax.set_title(f'{alt} km | ' + ('PBO' if tech == 'PBO' else 'Handover'))
            ax.set_xlabel('Largura da faixa de PBO (km)' if tech == 'PBO'
                          else 'Limite de reassocia\u00e7\u00f5es por snapshot')
            ax.set_ylabel(ylabel)
            ax.set_xticks(np.arange(0, 101, 20) if tech == 'PBO' else np.arange(0, 31, 5))
            style(ax)
            if outage:
                ax.axhline(5, color='#CC3311', ls=':', lw=1.4)
                ax.set_ylim(-.12, 5.5)
                inset.set_ylim(0, .8 if tech == 'PBO' else .3)
                inset.set_title('Amplia\u00e7\u00e3o', fontsize=10, pad=3)
                inset.tick_params(labelsize=9)
                style(inset)
    handles = [Line2D([], [], color=COLORS[lf], lw=2, label=f'LF = {lf}%') for lf in [20, 50]]
    handles += [Line2D([], [], color='black', ls='-', marker='o', label='HO: FS 20 m'),
                Line2D([], [], color='black', ls='--', marker='s', markerfacecolor='white', label='HO: FS 40 m'),
                Line2D([], [], color='black', ls='None', marker='D', label='Refer\u00eancia (sem mitiga\u00e7\u00e3o)'),
                Patch(facecolor='gray', alpha=.2, label='IC95% por snapshot')]
    handles.append(Line2D([], [], color='#CC3311' if outage else 'gray', ls=':',
                          label='Limite de 5%' if outage else 'Valor de refer\u00eancia'))
    fig.legend(handles=handles, loc='lower center', ncol=3, frameon=False,
               bbox_to_anchor=(.5, .005), fontsize=11)
    fig.tight_layout(rect=(0, .15, 1, 1))
    fig.savefig(DEST / (name+'.png'), dpi=400, bbox_inches='tight', pad_inches=.08)
    pd.concat(records, ignore_index=True).to_csv(DEST / 'csvs' / (name+'.csv'), index=False)
    plt.close(fig)
    print(name, flush=True)


def main():
    (DEST / 'csvs').mkdir(parents=True, exist_ok=True)
    plt.rcParams.update({'font.family': 'serif', 'font.serif': ['Times New Roman', 'DejaVu Serif'],
                         'mathtext.fontset': 'stix', 'font.size': 13, 'axes.labelsize': 14,
                         'axes.titlesize': 14, 'xtick.labelsize': 11, 'ytick.labelsize': 11,
                         'axes.spines.top': True, 'axes.spines.right': True,
                         'savefig.facecolor': 'white'})
    make('01_outage', 'outage_pct', 'Outage: SINR < -6 dB (%)', outage=True)
    make('02_p5_eficiencia_espectral', 'p5_se_bps_hz', 'P5 da efici\u00eancia espectral (bit/s/Hz)')
    make('03_p5_sinr', 'p5_sinr_db', 'P5 da SINR (dB)')


if __name__ == '__main__':
    main()
