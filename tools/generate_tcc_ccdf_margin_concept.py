"""Illustrative CCDFs only: no campaign data are read or modified.

Run: python tools/generate_tcc_ccdf_margin_concept.py
Logistic survival functions are positioned to cross 20% at -9 and -3 dB.
They are didactic distributions, not fitted SHARC results.
"""
import json
import logging
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if (ROOT / '.venv/Lib/site-packages').exists():
    sys.path.insert(0, str(ROOT / '.venv/Lib/site-packages'))

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import LogLocator, LogFormatterMathtext, NullFormatter
import numpy as np

OUT = ROOT / 'figuras'
INK = '#25343d'
BLUE = '#216083'
RED = '#b52d35'
LIMIT_DB = -6.0
EXCEEDANCE = .2


def ccdf_percent(inr_db, crossing_db, scale_db=2.2):
    """Monotone analytic CCDF with the requested exact 20% crossing."""
    log_odds = np.log((1 - EXCEEDANCE) / EXCEEDANCE)
    return 100 / (1 + np.exp((np.asarray(inr_db) - crossing_db) / scale_db + log_odds))


def main():
    plt.rcParams.update({
        'font.family':'DejaVu Serif', 'font.size':16,
        'axes.labelsize':18, 'xtick.labelsize':14, 'ytick.labelsize':14,
        'text.color':INK, 'axes.labelcolor':INK, 'axes.edgecolor':INK,
        'xtick.color':INK, 'ytick.color':INK, 'mathtext.fontset':'dejavuserif',
        'pdf.fonttype':42, 'savefig.facecolor':'white',
    })
    fig, ax = plt.subplots(figsize=(11.2, 6.8))
    fig.subplots_adjust(left=.12, right=.97, bottom=.14, top=.88)
    x = np.linspace(-21, 8, 2901)
    cases = [(-9., BLUE, '-', 'o', 'Curva A: critério atendido'),
             (-3., RED, '-', 's', 'Curva B: critério violado')]
    report = {'illustrative_only':True, 'campaign_data_used':False,
              'distribution':'Analytical logistic survival function; scale 2.2 dB',
              'protection_limit_db':LIMIT_DB, 'exceedance_probability':EXCEEDANCE,
              'cases':[]}
    for q, color, style, marker, label in cases:
        y = ccdf_percent(x, q) / 100
        assert np.all(np.diff(y) < 0)
        assert np.all((y > 0) & (y < 1))
        assert np.isclose(ccdf_percent(q, q), 20, atol=1e-12)
        margin = LIMIT_DB - q
        ax.plot(x, y, color=color, linestyle=style, linewidth=2.6, label=label, zorder=3)
        ax.plot(q, EXCEEDANCE, marker=marker, markersize=9, markerfacecolor='white',
                markeredgecolor=color, markeredgewidth=2, zorder=7)
        report['cases'].append({'inr20_db':q, 'margin_db':margin,
                                'exceedance_at_limit_percent':float(ccdf_percent(LIMIT_DB, q)),
                                'criterion_met':margin >= 0})

    ax.axhline(EXCEEDANCE, color='#69757c', linestyle=(0, (4, 3)), linewidth=1.3, zorder=1)
    ax.axvline(LIMIT_DB, color=INK, linestyle=(0, (5, 3)), linewidth=1.4, zorder=2)
    ax.text(LIMIT_DB, 1.04, 'Limite de proteção: −6 dB', ha='center', fontsize=15,
            transform=ax.get_xaxis_transform())
    ax.text(7.7, .22, '20% (0,2)', ha='right', va='bottom', fontsize=14,
            bbox={'facecolor':'white','edgecolor':'none','pad':1})

    for q, height, color, sign in [(-9, .05, BLUE, '+3'), (-3, .012, RED, '-3')]:
        ax.vlines(q, height, EXCEEDANCE, colors=color, linewidth=1, linestyles=(0, (2, 3)), zorder=2)
        ax.annotate('', xy=(q, height), xytext=(LIMIT_DB, height),
                    arrowprops={'arrowstyle':'<->', 'color':color, 'lw':1.6, 'shrinkA':0, 'shrinkB':0}, zorder=5)
        ax.text((q+LIMIT_DB)/2, height*.65, r'$M_{\mathrm{FS}}$'+'\n$'+sign+r'\ \mathrm{dB}$',
                ha='center', va='top', color=color, fontsize=15, linespacing=1.15,
                bbox={'facecolor':'white','edgecolor':'none','alpha':.95,'pad':2}, zorder=6)

    for q, xytext, color in [(-9, (-14.4, .12), BLUE), (-3, (1.7, .4), RED)]:
        ax.annotate(r'$\mathrm{INR}_{20\%}='+str(q)+r'\ \mathrm{dB}$', xy=(q, EXCEEDANCE), xytext=xytext,
                    ha='center', color=color, fontsize=15,
                    arrowprops={'arrowstyle':'-', 'color':color, 'lw':1.1, 'shrinkB':7,
                                'connectionstyle':'arc3,rad=0'},
                    bbox={'facecolor':'white','edgecolor':'none','alpha':.96,'pad':3}, zorder=6)

    ax.set_xlim(-21, 8)
    ax.set_yscale('log')
    ax.set_ylim(1e-4, 1)
    ax.set_xlabel('INR [dB]', labelpad=12)
    ax.set_ylabel('Probabilidade de excedência', labelpad=12)
    ax.set_xticks([-20, -15, -9, -6, -3, 0, 5])
    ax.yaxis.set_major_locator(LogLocator(base=10, numticks=5))
    ax.yaxis.set_major_formatter(LogFormatterMathtext(base=10))
    ax.yaxis.set_minor_locator(LogLocator(base=10, subs=np.arange(2, 10), numticks=50))
    ax.yaxis.set_minor_formatter(NullFormatter())
    ax.tick_params(which='both', direction='in', top=True, right=True, width=1, pad=7)
    ax.tick_params(which='major', length=5)
    ax.tick_params(which='minor', length=3)
    for label in ax.get_xticklabels():
        if label.get_text() in ('−6', '-6'):
            label.set_fontweight('bold')
    for spine in ax.spines.values():
        spine.set_visible(True)
        spine.set_linewidth(1.1)
    # Restrained horizontal guides; criterion is the only emphasized level.
    ax.grid(axis='y', which='major', color='#e7eaec', linewidth=.7)
    legend = ax.legend(loc='lower left',
                       frameon=True, fancybox=False, facecolor='white', edgecolor='#d3d8dc', framealpha=1,
                       fontsize=14, title='Exemplo ilustrativo', title_fontsize=14,
                       borderpad=.8, labelspacing=.8, handlelength=2.6)
    legend.get_title().set_fontstyle('italic')
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    for text in [*ax.texts, ax.xaxis.label, ax.yaxis.label]:
        bounds = text.get_window_extent(renderer)
        assert fig.bbox.contains(bounds.x0, bounds.y0) and fig.bbox.contains(bounds.x1, bounds.y1), text.get_text()
    OUT.mkdir(exist_ok=True)
    stem = OUT / 'fig_ccdf_margem_protecao_fs'
    fig.savefig(stem.with_suffix('.png'), dpi=400)
    fig.savefig(stem.with_suffix('.pdf'))
    plt.close(fig)
    stem.with_suffix('.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    print(stem.with_suffix('.png'))


if __name__ == '__main__':
    main()
