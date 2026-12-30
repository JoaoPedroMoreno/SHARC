"""Compact campaign-07 figures; read-only inputs, no simulation execution.

Margins reuse the validated snapshot bootstrap. Angular event summaries preserve
each scenario; initial-state risk uses one HO5 run per scenario, before mitigation.
"""
import argparse
import hashlib
import json
from pathlib import Path
import zipfile

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
import numpy as np
import pandas as pd
from scipy.stats import beta
import yaml

from interference_postprocessing import (
    BOOTSTRAPS, CAMPAIGN, HO, PBO, SEED, default_roots, inventory,
    load_case, metrics, open_gzip, read_gzip_csv, save_csv, save_figure, style,
)

try:
    from orjson import loads as load_json
except ImportError:
    load_json = json.loads

OUT = CAMPAIGN / 'plots' / 'sintese_artigo'
GROUPS = [(20, 20), (20, 50), (40, 20), (40, 50)]
COLORS = {20: '#0072B2', 40: '#D55E00'}
Q = [.05, .25, .5, .75, .95]


def setup():
    style()
    plt.rcParams.update({'font.size': 14, 'axes.labelsize': 15,
                         'axes.titlesize': 14, 'legend.fontsize': 13,
                         'xtick.direction': 'in', 'ytick.direction': 'in',
                         'xtick.top': True, 'ytick.right': True,
                         'axes.spines.top': True, 'axes.spines.right': True})
    OUT.mkdir(parents=True, exist_ok=True)


def line_style(height, lf):
    return dict(color=COLORS[height], linestyle='-' if lf == 20 else '--',
                marker='o' if height == 20 else 's', markersize=4, linewidth=1.6)


def group_legend(fig, bottom=.015):
    handles = [Line2D([], [], **line_style(h, lf), label=f'FS = {h} m, LF = {lf}%')
               for h, lf in GROUPS]
    fig.legend(handles=handles, loc='lower center', bbox_to_anchor=(.5, bottom),
               ncol=2, frameon=False, columnspacing=1.6)


def export(fig, name):
    save_figure(fig, OUT / name, formats=('png', 'pdf'), dpi=450)


def margins():
    rows = []
    cache = CAMPAIGN / 'plots/interferencia_completa/cache'
    cases = inventory(default_roots())
    if len(cases) != 136:
        raise ValueError(f'Expected 136 distinct cases, found {len(cases)}')
    for count, (key, folder) in enumerate(cases.items(), 1):
        # Validate source hashes and IDs again; an intact cache avoids resampling.
        rows.append(metrics(load_case(key, folder), cache))
        if count % 16 == 0:
            print(f'Margin source validation: {count}/136', flush=True)
    save_csv(OUT / 'margens_bootstrap.csv', rows)
    margin_figures(pd.DataFrame(rows))
    print('Margins: 136 configurations, two figures', flush=True)


def margin_figures(data):
    for technique, settings, name, xlabel in [
        ('HO', HO, 'margem_handover_bootstrap', 'Limite de reassocia\u00e7\u00f5es aceitas\npor snapshot'),
        ('PBO', PBO, 'margem_power_backoff_bootstrap', 'Largura da faixa de PBO (km)'),
    ]:
        fig, axes = plt.subplots(1, 2, figsize=(11, 5), sharey=True)
        for ax, altitude in zip(axes, (340, 525)):
            for height, lf in GROUPS:
                subset = data[(data.altitude_km == altitude) &
                              (data.fs_height_m == height) & (data.lf_pct == lf)].set_index('mode')
                modes = ['BASELINE'] + [f'{technique}{n}' + ('km' if technique == 'PBO' else '') for n in settings]
                values = subset.loc[modes]
                y = values.margin_db.to_numpy()
                errors = np.array([y - values.margin_ci_low_db, values.margin_ci_high_db - y])
                if (errors < 0).any():
                    raise ValueError('Invalid margin confidence interval')
                ax.errorbar([0] + settings, y, yerr=errors, capsize=2.5, elinewidth=.85,
                            **line_style(height, lf))
            ax.axhline(0, color='black', linestyle=':', linewidth=1)
            ax.set(title=f'{altitude} km', xlabel=xlabel, xticks=[0] + settings)
            ax.grid(alpha=.18)
        axes[0].set_ylabel('Margem de prote\u00e7\u00e3o $M_{20}$ (dB)')
        axes[0].text(.98, .96, 'Barras: IC de 95% (bootstrap)', transform=axes[0].transAxes,
                     ha='right', va='top', fontsize=12,
                     bbox=dict(facecolor='white', edgecolor='none', alpha=.85, pad=2))
        group_legend(fig)
        fig.tight_layout(rect=(0, .18, 1, 1))
        export(fig, name)


def fingerprint(paths):
    return {str(p): {'bytes': p.stat().st_size, 'mtime_ns': p.stat().st_mtime_ns}
            for p in paths}


def summarize_initial(rows, fields, common, snapshot, noise_dbm):
    cols = {name: fields.index(name) for name in
            ['active', 'i_link_mw', 'rx_offaxis_deg', 'tx_offaxis_deg',
             'rx_gain_dbi', 'tx_gain_dbi', 'service_elevation_deg']}
    active = [r for r in rows if r[cols['active']] == 'True']
    if not active:
        raise ValueError('No active beams: define empty-state handling before plotting')
    values = np.array([[float(r[cols[name]]) for name in list(cols)[1:]] for r in active])
    if not np.isfinite(values).all() or np.any(values[:, 0] <= 0):
        raise ValueError('Invalid active-link geometry or contribution')
    aggregate = values[:, 0].sum()
    computed_inr = 10 * np.log10(aggregate) - noise_dbm
    before = float(snapshot['inr_before_db'])
    error = abs(computed_inr - before)
    if error > 1e-7:
        raise ValueError(f'Initial links disagree with snapshot INR: {error}')
    dominant = values[np.argmax(values[:, 0])]
    return dict(snapshot_id=int(common['snapshot_id']), secondary_seed=int(common['secondary_seed']),
                inr_before_db=before, critical=before > -6, active_beams=len(active),
                min_rx_active_deg=float(values[:, 1].min()),
                top1_rx_offaxis_deg=dominant[1], top1_tx_offaxis_deg=dominant[2],
                top1_rx_gain_dbi=dominant[3], top1_tx_gain_dbi=dominant[4],
                top1_service_elevation_deg=dominant[5], top1_fraction=dominant[0] / aggregate,
                reconstructed_inr_error_db=error)


def extract_initial():
    cache = OUT / 'cache'
    cache.mkdir(exist_ok=True)
    decoder = json.JSONDecoder()
    for key, folder in inventory(default_roots()).items():
        if key[3] != 'HO5':
            continue
        stem = '_'.join(map(str, key[:3]))
        target, meta = cache / f'initial_{stem}.csv', cache / f'initial_{stem}.json'
        raw = folder / 'tcc2_links.delta.jsonl.gz'
        config = folder / 'tcc2_executed_config.yaml'
        sources = [raw, folder / 'tcc2_snapshots.csv.gz', config, folder / 'tcc2_manifest.json']
        signature = fingerprint(sources)
        if target.exists() and meta.exists():
            previous = json.loads(meta.read_text())
            if (previous['sources'] == signature and
                    previous['csv_sha256'] == hashlib.sha256(target.read_bytes()).hexdigest()):
                print(f'Initial states {stem}: cached', flush=True)
                continue
        cfg = yaml.safe_load(config.read_text(encoding='utf-8'))['single_earth_station']
        noise_dbm = 10 * np.log10(1.38064852e-23 * cfg['noise_temperature'] * cfg['bandwidth'] * 1e9)
        snapshots = {int(r['snapshot_id']): r for r in read_gzip_csv(sources[1])}
        result = []
        seen = set()
        print(f'Initial states {stem}: reading {raw.stat().st_size / 1e9:.2f} GB', flush=True)
        # Read larger sequential chunks from the HDD shared with campaign 08.
        with raw.open('rb', buffering=16*1024*1024) as compressed, \
                open_gzip(compressed, 'rt', encoding='utf-8') as stream:
            header = load_json(next(stream))
            if header['format'] != 'tcc2-row-delta-v1':
                raise ValueError('Unknown link archive format')
            fields = [f for f in header['columns'] if f not in ('snapshot_id', 'secondary_seed', 'step')]
            for line in stream:
                frame = None
                if line.startswith('{"common":'):
                    common, _ = decoder.raw_decode(line, len('{"common":'))
                else:
                    frame = load_json(line)
                    common = frame['common']
                if int(common['step']) != 0:
                    continue
                sid = int(common['snapshot_id'])
                if sid in seen or sid not in snapshots:
                    raise ValueError('Missing or duplicate initial snapshot')
                if common['secondary_seed'] != snapshots[sid]['secondary_seed']:
                    raise ValueError('Seed mismatch')
                frame = frame if frame is not None else load_json(line)
                if not frame['reset'] or len(frame['rows']) != frame['count']:
                    raise ValueError('Initial state must be a full reset')
                if any(len(row) != len(fields) for row in frame['rows']):
                    raise ValueError('Invalid initial row width')
                result.append(summarize_initial(frame['rows'], fields, common, snapshots[sid], noise_dbm))
                seen.add(sid)
                if sid % 2000 == 0:
                    print(f'  {stem}: {sid} snapshots', flush=True)
        if seen != set(snapshots) or fingerprint(sources) != signature:
            raise ValueError('Incomplete or modified source archive')
        save_csv(target, result)
        meta.write_text(json.dumps(dict(sources=signature, snapshots=len(result),
            csv_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
            max_inr_error_db=max(r['reconstructed_inr_error_db'] for r in result),
            population='HO5 initial state; all snapshots, active interfering links only',
            noise_dbm=float(noise_dbm)), indent=2), encoding='utf-8')


def angular_summaries():
    path = OUT / 'angulos_trocas_quantis.csv'
    meta = OUT / 'cache/accepted_summary.json'
    sources = sorted((CAMPAIGN / 'plots/handover_geometria').glob('*_pre_pos.csv'))
    if len(sources) != 48:
        raise ValueError('Expected 48 complete decision tables')
    signature = fingerprint(sources)
    if path.exists() and meta.exists():
        old = json.loads(meta.read_text())
        if old['sources'] == signature and old['sha256'] == hashlib.sha256(path.read_bytes()).hexdigest():
            return pd.read_csv(path)
    fields = ['service_elevation_deg', 'tx_offaxis_deg', 'rx_offaxis_deg']
    columns = ['accepted'] + [f'{stage}_{field}' for field in fields for stage in ('before', 'after')]
    result = []
    for source in sources:
        tokens = source.stem.split('_')
        alt, height, lf, limit = int(tokens[0][:-2]), int(tokens[1][2:-1]), int(tokens[2][2:]), int(tokens[3][2:])
        parts = []
        for frame in pd.read_csv(source, usecols=columns, chunksize=50000):
            mask = frame.accepted.astype(str).str.lower().eq('true')
            parts.append(frame.loc[mask, columns[1:]])
        accepted = pd.concat(parts, ignore_index=True)
        if not np.isfinite(accepted.to_numpy()).all() or accepted.empty:
            raise ValueError(f'Invalid accepted geometry: {source}')
        for field in fields:
            before, after = accepted['before_' + field].to_numpy(), accepted['after_' + field].to_numpy()
            # Positive service cost is lost elevation; positive off-axis change is a larger angle.
            delta = before - after if field == fields[0] else after - before
            for stage, values in [('before', before), ('after', after), ('change', delta)]:
                quantiles = np.quantile(values, Q)
                result.append(dict(altitude_km=alt, fs_height_m=height, lf_pct=lf, max_ho=limit,
                    field=field, stage=stage, accepted_events=len(values),
                    p05=quantiles[0], p25=quantiles[1], p50=quantiles[2],
                    p75=quantiles[3], p95=quantiles[4], mean=float(values.mean())))
        print(f'Accepted geometry: {source.stem}, {len(accepted)} changes', flush=True)
    if fingerprint(sources) != signature:
        raise ValueError('Decision tables changed during analysis')
    save_csv(path, result)
    meta.parent.mkdir(exist_ok=True)
    meta.write_text(json.dumps(dict(sources=signature, sha256=hashlib.sha256(path.read_bytes()).hexdigest()), indent=2))
    return pd.DataFrame(result)


def event_figures(data):
    fig, axes = plt.subplots(2, 2, figsize=(11, 7), sharex=True, sharey=True)
    lf_colors = {20: '#0072B2', 50: '#D55E00'}
    for row, height in enumerate((20, 40)):
        for col, altitude in enumerate((340, 525)):
            ax = axes[row, col]
            subset = data[(data.altitude_km == altitude) & (data.fs_height_m == height) &
                          (data.field == 'service_elevation_deg') & (data.stage == 'change')]
            for lf in (20, 50):
                values = subset[subset.lf_pct == lf].sort_values('max_ho')
                boxes = [dict(med=r.p50, q1=r.p25, q3=r.p75, whislo=r.p05, whishi=r.p95)
                         for r in values.itertuples()]
                ax.bxp(boxes, positions=np.array(HO) + (-.7 if lf == 20 else .7), widths=1.15,
                       showfliers=False, manage_ticks=False, patch_artist=True,
                       boxprops=dict(facecolor=lf_colors[lf], alpha=.3),
                       medianprops=dict(color=lf_colors[lf], linewidth=1.5),
                       whiskerprops=dict(color=lf_colors[lf]), capprops=dict(color=lf_colors[lf]))
            ax.set(title=f'{altitude} km | FS = {height} m', xticks=HO)
            ax.axhline(0, color='black', linestyle=':', lw=.8)
            ax.grid(axis='y', alpha=.2)
            if row == 1:
                ax.set_xlabel('Limite de reassocia\u00e7\u00f5es aceitas\npor snapshot')
    fig.supylabel('Perda de eleva\u00e7\u00e3o na c\u00e9lula (graus)', x=.015, fontsize=15)
    fig.legend(handles=[Line2D([], [], color=lf_colors[lf], lw=5, label=f'LF = {lf}%') for lf in (20, 50)],
               ncol=2, loc='lower center', frameon=False)
    fig.tight_layout(rect=(.035, .065, 1, 1))
    export(fig, 'ho_custo_elevacao')

    fig, axes = plt.subplots(2, 2, figsize=(11, 7), sharex=True, sharey='row')
    for row, field in enumerate(('tx_offaxis_deg', 'rx_offaxis_deg')):
        for col, altitude in enumerate((340, 525)):
            ax = axes[row, col]
            for height, lf in GROUPS:
                values = data[(data.altitude_km == altitude) & (data.fs_height_m == height) &
                              (data.lf_pct == lf) & (data.field == field) & (data.stage == 'change')].sort_values('max_ho')
                ax.plot(values.max_ho, values.p50, **line_style(height, lf))
            ax.axhline(0, color='black', linestyle=':', lw=.8)
            ax.set(title=f'{altitude} km | ' + ('Transmiss\u00e3o' if row == 0 else 'Receptor FS'), xticks=HO)
            ax.grid(alpha=.2)
            if row == 1:
                ax.set_xlabel('Limite de reassocia\u00e7\u00f5es aceitas\npor snapshot')
    fig.supylabel('Mediana de $\\Delta\\psi$ (graus)', x=.015, fontsize=15)
    group_legend(fig)
    fig.tight_layout(rect=(.035, .13, 1, 1))
    export(fig, 'ho_mudanca_angulos')


def binomial_ci(k, n):
    return (float(beta.ppf(.025, k, n-k+1)) if k else 0.,
            float(beta.ppf(.975, k+1, n-k)) if k < n else 1.)


def risk_figures():
    tables, binned = [], []
    fig, axes = plt.subplots(1, 2, figsize=(11, 5), sharex=True, sharey=True)
    dist_fig, dist_axes = plt.subplots(1, 2, figsize=(11, 5), sharey=True)
    for ax, dax, altitude in zip(axes, dist_axes, (340, 525)):
        for group, (height, lf) in enumerate(GROUPS):
            frame = pd.read_csv(OUT / f'cache/initial_{altitude}_{height}_{lf}.csv')
            frame['altitude_km'], frame['fs_height_m'], frame['lf_pct'] = altitude, height, lf
            tables.append(frame)
            x, critical = frame.min_rx_active_deg.to_numpy(), frame.inr_before_db.to_numpy() > -6
            # Per-scenario equal-count bins avoid pooling geometries across scenarios.
            edges = np.unique(np.quantile(x, np.linspace(0, 1, 11)))
            indices = np.clip(np.searchsorted(edges, x, side='right') - 1, 0, len(edges)-2)
            points = []
            for index in range(len(edges)-1):
                mask = indices == index
                n, k = int(mask.sum()), int(critical[mask].sum())
                if not n:
                    continue
                lo, hi = binomial_ci(k, n)
                mid = float(np.median(x[mask]))
                points.append((mid, 100*k/n))
                binned.append(dict(altitude_km=altitude, fs_height_m=height, lf_pct=lf,
                    bin=index, angle_low=edges[index], angle_high=edges[index+1],
                    angle_median=mid, snapshots=n, critical=k, risk_pct=100*k/n,
                    cp95_low_pct=100*lo, cp95_high_pct=100*hi))
            ax.plot(*np.array(points).T, **line_style(height, lf))
            for flag, offset, color in ((False, -.16, '#0072B2'), (True, .16, '#D55E00')):
                values = x[critical == flag]
                if not len(values):
                    continue
                p05, p25, med, p75, p95 = np.quantile(values, Q)
                dax.bxp([dict(med=med, q1=p25, q3=p75, whislo=p05, whishi=p95)],
                        positions=[group+offset], widths=.25, showfliers=False, manage_ticks=False,
                        patch_artist=True, boxprops=dict(facecolor=color, alpha=.3),
                        medianprops=dict(color=color), whiskerprops=dict(color=color), capprops=dict(color=color))
        ax.set(title=f'{altitude} km', xlabel='Menor \u00e2ngulo fora do eixo FS\nentre interferentes ativos (graus)', ylim=(-2, 102))
        ax.grid(alpha=.2)
        dax.set(title=f'{altitude} km', xticks=range(4),
                xticklabels=[f'FS {h} m\nLF {lf}%' for h, lf in GROUPS])
        dax.grid(axis='y', alpha=.2)
    axes[0].set_ylabel('Snapshots com INR inicial\n> -6 dB (%)')
    group_legend(fig)
    fig.tight_layout(rect=(0, .18, 1, 1))
    export(fig, 'ho_risco_angular_inicial')
    dist_axes[0].set_ylabel('Menor \u00e2ngulo fora do eixo FS\nentre interferentes ativos (graus)')
    dist_fig.legend(handles=[Line2D([], [], color=c, lw=5, label=t) for c, t in
        [('#0072B2', 'INR inicial \u2264 -6 dB'), ('#D55E00', 'INR inicial > -6 dB')]],
        ncol=2, loc='lower center', frameon=False)
    dist_fig.tight_layout(rect=(0, .09, 1, 1))
    export(dist_fig, 'ho_geometria_snapshots_criticos')
    pd.concat(tables, ignore_index=True).to_csv(OUT / 'geometria_inicial_snapshots.csv', index=False)
    save_csv(OUT / 'risco_angular_intervalos.csv', binned)


def package():
    margin = pd.read_csv(OUT / 'margens_bootstrap.csv')
    angular = pd.read_csv(OUT / 'angulos_trocas_quantis.csv')
    initial = pd.read_csv(OUT / 'geometria_inicial_snapshots.csv')
    if (len(margin) != 136 or not margin.bootstrap_resamples.eq(BOOTSTRAPS).all()
            or not margin.bootstrap_seed.eq(SEED).all()):
        raise ValueError('Incomplete margin matrix or unexpected bootstrap settings')
    np.testing.assert_allclose(margin.margin_db, -6-margin.inr20_db, atol=1e-12)
    np.testing.assert_allclose(margin.margin_ci_low_db, -6-margin.inr_ci_high_db, atol=1e-12)
    np.testing.assert_allclose(margin.margin_ci_high_db, -6-margin.inr_ci_low_db, atol=1e-12)
    events = angular[(angular.field == 'service_elevation_deg') & (angular.stage == 'change')]
    if len(events) != 48:
        raise ValueError('Incomplete handover matrix')
    for r in events.itertuples():
        source = margin[(margin.altitude_km == r.altitude_km) &
                        (margin.fs_height_m == r.fs_height_m) & (margin.lf_pct == r.lf_pct) &
                        (margin['mode'] == f'HO{r.max_ho}')].iloc[0]
        if r.accepted_events != round(source.mean_accepted_changes * source.snapshots):
            raise ValueError('Decision-table count differs from saved snapshot counters')
    grouping = ['altitude_km', 'fs_height_m', 'lf_pct']
    if (len(initial) != 80000 or not initial.groupby(grouping).size().eq(10000).all()
            or initial.duplicated(grouping + ['snapshot_id']).any()):
        raise ValueError('Unexpected initial-state population')
    from PIL import Image
    figures = {}
    for path in sorted(OUT.glob('*.png')):
        with Image.open(path) as bitmap:
            if bitmap.width < 3000 or bitmap.height < 1000:
                raise ValueError('Insufficient figure resolution')
            figures[path.name] = dict(width=bitmap.width, height=bitmap.height)
        if not path.with_suffix('.pdf').read_bytes().startswith(b'%PDF'):
            raise ValueError('Missing vector version')
    if len(figures) != 6:
        raise ValueError('Expected six compact figures')
    validation = dict(figures=figures, configurations=len(margin),
        margin_snapshots=int(margin.snapshots.sum()),
        accepted_handovers=int(events.accepted_events.sum()), initial_snapshots=len(initial),
        max_reconstructed_inr_error_db=float(initial.reconstructed_inr_error_db.max()),
        classifications=margin.classification.value_counts().to_dict(),
        bootstrap_resamples=BOOTSTRAPS, bootstrap_seed=SEED,
        axis_ticks='inward; bottom/top/left/right',
        script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    (OUT / 'validacao.json').write_text(json.dumps(validation, indent=2), encoding='utf-8')
    text = '''# Campanha 07: figuras sinteticas

## Margens
- margem_handover_bootstrap: limite de HO, incluindo baseline em zero.
- margem_power_backoff_bootstrap: faixa geografica de PBO, baseline em zero.
Cada figura tem dois paineis (340/525 km), quatro curvas (FS20/40 x LF20/50)
e barras pontuais de IC95%. Linha continua LF20; tracejada LF50.
Bootstrap: 10000 reamostragens de snapshots com reposicao, tamanho N observado,
INR20 pela estatistica de ordem ceil(0.8*N), sem interpolacao. IC percentil
2.5/97.5%; M20=-6-INR20; extremos invertidos. Seed 20260727 por configuracao.
Reutilizados os caches validados contra SHA256 dos CSVs de snapshots.
Os quatro PBO parciais mantem N real no calculo/CSV, sem anotacao na figura.
ICs pontuais nao sao bandas simultaneas nem teste de diferenca entre curvas.

## Geometria do handover
- ho_custo_elevacao: elevacao antes menos depois, apenas trocas aceitas.
  Caixa Q1-Q3, mediana e hastes P5-P95; NAO intervalos de confianca.
- ho_mudanca_angulos: mediana da diferenca depois-antes em TX e RX, por troca aceita.
  Cada cenario e limite separados; quantis completos no CSV.
  Cada troca tem o mesmo peso; snapshots com mais trocas contribuem com
  mais eventos. Custo de elevacao e geometrico, nao perda medida de SINR UE.
- ho_geometria_snapshots_criticos: angulo minimo RX de interferentes ATIVOS,
  comparando INR inicial <= -6 e > -6. Caixas Q1-Q3, hastes P5-P95.
- ho_risco_angular_inicial: fracao com INR inicial > -6 por dez faixas
  aproximadamente equiprovaveis do angulo, separadas por cenario. Pontos no
  angulo mediano de cada faixa; ligacoes apenas guiam a leitura. IC95%
  Clopper-Pearson pontual disponivel no CSV, omitido na figura por legibilidade.
  Analise exploratoria, nao limiar operacional validado nem evidencia causal.

A analise inicial usa os 10000 estados anteriores a mitigacao de HO5 para
cada um dos oito cenarios, incluindo snapshots SEM HO. Nao mistura seis
limites para multiplicar amostras. Nao pressupoe pareamento com BASELINE.
O minimo inclui somente enlaces ativos registrados, nao todos os satelites
visiveis. Soma linear dos enlaces conferida contra INR inicial e ruido FS.

## Referencias de apresentacao
Margens: campanha 02, Script/plot_bootstrap_margin_figures.py.
Angulos: campanha PIBIC 04, analysis/final_figures/generate_final_figures.py
e figures/scripts/07_risk_features.py, lidos do commit anterior a a1a1a3e4.
Nao reutilizamos dados, limiares EESS, ajustes ROC ou conclusoes do PIBIC.

## Reproducao
Executar Scripts/plot_paper_results.py --stage all com Python, NumPy,
Matplotlib, pandas, SciPy e PyYAML. isal/orjson opcionais aceleram a leitura.
Para ajustes visuais posteriores, --stage render usa os CSVs derivados
ja validados, sem reler dados brutos nem recalcular o bootstrap.
Somente pos-processamento. Nenhuma simulacao, configuracao ou dado bruto alterado.
'''
    (OUT / 'LEIA_ME.md').write_text(text, encoding='utf-8')
    with zipfile.ZipFile(OUT.parent / 'figuras_sintese_campanha07.zip', 'w', zipfile.ZIP_DEFLATED) as z:
        for pattern in ('*.png', '*.pdf', '*.csv', 'LEIA_ME.md', 'validacao.json'):
            for path in sorted(OUT.glob(pattern)):
                z.write(path, path.name)
        for path in sorted((OUT / 'cache').glob('*.json')):
            z.write(path, 'proveniencia/' + path.name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', choices=['margins', 'extract', 'angles', 'render', 'all'], default='all')
    args = parser.parse_args()
    setup()
    if args.stage in ('margins', 'all'):
        margins()
    if args.stage in ('extract', 'all'):
        extract_initial()
    if args.stage == 'render':
        margin_figures(pd.read_csv(OUT / 'margens_bootstrap.csv'))
    if args.stage in ('angles', 'render', 'all'):
        data = (pd.read_csv(OUT / 'angulos_trocas_quantis.csv') if args.stage == 'render'
                else angular_summaries())
        event_figures(data)
        risk_figures()
        package()


if __name__ == '__main__':
    main()
