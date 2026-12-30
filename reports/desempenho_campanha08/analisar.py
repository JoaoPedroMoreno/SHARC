"""Read-only campaign-08 analysis. No SHARC imports or simulation execution.

Run with Python + numpy/pandas/scipy/matplotlib/PyYAML; optional isal.
Results live beside this script, never inside the source output directories.
"""
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if (ROOT / '.venv/Lib/site-packages').exists():
    sys.path[:0] = [str(ROOT / '.venv/Lib/site-packages'), str(ROOT / 'tmp/tcc07_plot_deps')]
os.environ.setdefault('OPENBLAS_NUM_THREADS', '2')
import argparse
from copy import deepcopy
import hashlib
import json
import time
import numpy as np
import pandas as pd
import yaml
try:
    from isal.igzip import open as gzopen
except ImportError:
    from gzip import open as gzopen

OUT = Path(__file__).resolve().parent
RAW = Path('D:/SHARC_outputs/08_TCC2_DC_MSS_performance')
M07 = ROOT / 'sharc/campaigns/07_TCC2_DC_MSS_to_FS/plots/sintese_artigo/margens_bootstrap.csv'
B = 10000
SEED = 20260727
VERSION = 'paired-snapshot-exact-inverse-cdf-v1'
KEYS = ['snapshot_id', 'secondary_seed', 'user_id', 'beam_id', 'cell_id',
        'primary_satellite_id', 'distance_to_cell_center_m']
COLS = KEYS + ['active', 'served', 'sinr_db', 'snr_db', 'reassigned',
               'power_backoff_db', 'spectral_efficiency_proxy_bps_hz', 'sinr_outage']
MODES = ['BASELINE'] + [f'HO{x}' for x in range(5, 31, 5)] + [f'PBO{x}km' for x in range(10, 101, 10)]


def save_csv(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(data).to_csv(path, index=False, encoding='utf-8-sig')


def fingerprint(folder):
    return {f: [p.stat().st_size, p.stat().st_mtime_ns]
            for f in ['tcc2_manifest.json', 'tcc2_executed_config.yaml',
                      'tcc2_snapshots.csv.gz', 'tcc2_performance_users.csv.gz']
            for p in [folder / f]}


def read_snapshots(folder):
    with gzopen(folder / 'tcc2_snapshots.csv.gz', 'rt') as f:
        data = pd.read_csv(f)
    np.testing.assert_array_equal(data.snapshot_id, np.arange(1, 1001))
    assert np.isfinite(data[['inr_before_db', 'inr_after_db']]).all().all()
    return data


def inventory():
    cases = {}
    rows = []
    for path in sorted(RAW.glob('*/tcc2_manifest.json')):
        m = json.loads(path.read_text(encoding='utf-8'))
        s = m['scenario'].split('_noPY_')[1].split('_')
        key = (int(s[0][:-2]), int(s[1][2:-1]), int(s[2][2:]), s[4])
        assert key not in cases, f'Duplicate configuration: {key}'
        complete = m['complete'] and m['completed_snapshots'] == m['snapshots'] == 1000
        cfg = yaml.safe_load(path.with_name('tcc2_executed_config.yaml').read_text(encoding='utf-8'))
        assert cfg['general']['num_snapshots'] == 1000
        assert m['ue_performance_calculated'] and m['performance_only_output']
        rows.append(dict(altitude_km=key[0], fs_height_m=key[1], lf_pct=key[2], mode=key[3],
                         complete=complete, snapshots=m['completed_snapshots'], source=str(path.parent),
                         git_commit=m.get('git_commit'), input_sha256=m['input_sha256']))
        if complete:
            snap = read_snapshots(path.parent)
            np.testing.assert_array_equal(snap.secondary_seed, m['secondary_seeds'])
            cases[key] = (path.parent, m, cfg, snap)
    save_csv(OUT / 'inventario.csv', rows)
    expected = {(a, h, lf, mode) for a in [340, 525] for h in [20, 40] for lf in [20, 50]
                for mode in MODES if h == 20 or mode.startswith('HO')}
    (OUT / 'disponibilidade.json').write_text(json.dumps(dict(
        expected_reduced_matrix=len(expected), complete=len(cases),
        missing_or_incomplete=sorted(expected-set(cases))), indent=2), encoding='utf-8')
    print(f'Inventory: {len(cases)}/{len(expected)} complete', flush=True)
    return cases


def users(folder):
    counts = np.zeros(1000, dtype=np.int64)
    chunks = []
    # Read through EOF, including inactive rows: gzip truncation cannot be hidden.
    with gzopen(folder / 'tcc2_performance_users.csv.gz', 'rt') as stream:
        for part in pd.read_csv(stream, usecols=COLS, chunksize=150000):
            ix = part.snapshot_id.to_numpy()-1
            assert ix.min() >= 0 and ix.max() < 1000
            counts += np.bincount(ix, minlength=1000)
            chunks.append(part.loc[part.active].copy())
    assert (counts > 0).all()
    data = pd.concat(chunks, ignore_index=True)
    assert not data.duplicated(['snapshot_id', 'user_id']).any()
    data = data.sort_values(['snapshot_id', 'user_id']).reset_index(drop=True)
    return data, counts


def weights(n=1000, b=B):
    rng = np.random.default_rng(SEED)
    draws = rng.integers(0, n, size=(b, n))
    w = np.zeros((b, n), dtype=np.int32)
    np.add.at(w, (np.arange(b)[:, None], draws), 1)
    return w


def cluster_quantiles(values, ids, w, quantiles, companions=None, block=512):
    """Exact pooled inverse empirical CDF under cluster bootstrap multiplicities.

    Prefix counts per snapshot locate the rank's block; within-block cumulative
    weights locate the exact observation. No binning of the metric or averaging
    of snapshot quantiles. Companion values must be monotone in the sort key.
    """
    order = np.argsort(values, kind='stable')
    x = np.asarray(values)[order]
    sid = np.asarray(ids)[order]
    n = len(x)
    nb = (n + block - 1)//block
    hist = np.zeros((nb, w.shape[1]), dtype=np.int32)
    np.add.at(hist, (np.arange(n)//block, sid), 1)
    prefix = np.vstack([np.zeros((1, w.shape[1]), dtype=np.int32), np.cumsum(hist, axis=0, dtype=np.int32)])
    total = w @ prefix[-1]
    assert (total > 0).all()
    results = []
    other = []
    for q in quantiles:
        ranks = np.ceil(q * total).astype(np.int64)
        indices = np.empty(len(w), dtype=np.int64)
        for start in range(0, len(w), 250):
            ww = w[start:start+250]
            rank = ranks[start:start+250]
            lo = np.zeros(len(ww), dtype=int)
            hi = np.full(len(ww), nb, dtype=int)
            while np.any(hi-lo > 1):
                mid = (lo+hi)//2
                count = np.einsum('ij,ij->i', prefix[mid], ww, dtype=np.int64)
                left = count < rank
                lo = np.where(left, mid, lo)
                hi = np.where(left, hi, mid)
            prior = np.einsum('ij,ij->i', prefix[lo], ww, dtype=np.int64)
            positions = lo[:, None]*block + np.arange(block)
            valid = positions < n
            positions = np.minimum(positions, n-1)
            mult = ww[np.arange(len(ww))[:, None], sid[positions]] * valid
            within = np.cumsum(mult, axis=1)
            hit = (within >= (rank-prior)[:, None]).argmax(axis=1)
            indices[start:start+len(ww)] = lo*block + hit
        results.append(x[indices])
        if companions is not None:
            other.append(np.asarray(companions)[order][indices])
    return np.array(results).T, np.array(other).T if companions is not None else None


def self_test():
    rng = np.random.default_rng(42)
    ids = np.repeat(np.arange(7), [3, 1, 5, 4, 2, 8, 6])
    x = rng.integers(-3, 12, len(ids)).astype(float)
    w = weights(7, 101)
    actual, other = cluster_quantiles(x, ids, w, [.05, .5, .8], x*2, block=4)
    expected = np.array([np.quantile(np.repeat(x, row[ids]), [.05, .5, .8], method='inverted_cdf') for row in w])
    np.testing.assert_array_equal(actual, expected)
    np.testing.assert_array_equal(other, expected*2)
    print('Exact cluster quantile tests: PASS', flush=True)


def physical(cfg):
    cfg = deepcopy(cfg)
    for k in ['num_snapshots', 'output_dir', 'output_dir_prefix', 'overwrite_output']:
        cfg['general'].pop(k, None)
    cfg['imt'].pop('imt_dl_intra_sinr_calculation_disabled', None)
    ho = cfg['imt']['topology']['mss_dc']['interference_aware_handover_v2']
    for k in ['record_detailed_links_and_users', 'detailed_record_format', 'record_candidate_details', 'performance_only_output']:
        ho.pop(k, None)
    return cfg


def cdf_rows(x, common, metric, group='todos'):
    x = np.sort(np.asarray(x))
    if not len(x):
        return []
    # Rendered vertices only; quantiles and bootstrap always use every record.
    positions = np.unique(np.rint(np.linspace(0, len(x)-1, min(2001, len(x)))).astype(int))
    values = np.unique(np.r_[x[positions], np.quantile(x, [.05, .5], method='inverted_cdf'), -6 if metric == 'sinr' else []])
    return [dict(**common, metric=metric, group=group, value=float(v), cdf_pct=100*int(k)/len(x), group_records=len(x))
            for v, k in zip(values, np.searchsorted(x, values, side='right'))]


def analyze_case(key, case, base_case, base, base_counts, w, base_boot):
    a, h, lf, mode = key
    folder, manifest, cfg, snap = case
    bs = base_case[3]
    before = fingerprint(folder)
    for field in ['snapshot_id', 'secondary_seed', 'service_population_sha256']:
        np.testing.assert_array_equal(snap[field], bs[field])
    if mode.startswith('HO'):
        np.testing.assert_array_equal(snap.initial_performance_sha256, bs.initial_performance_sha256)
    data, all_counts = (base, base_counts) if mode == 'BASELINE' else users(folder)
    np.testing.assert_array_equal(all_counts, base_counts)
    assert len(data) == len(base)
    for k in KEYS:
        np.testing.assert_array_equal(data[k], base[k])
    cohort = base.served.to_numpy()
    d = data.loc[cohort]
    b = base.loc[cohort]
    ix = d.snapshot_id.to_numpy()-1
    sinr, snr, se = [d[k].to_numpy() for k in ['sinr_db', 'snr_db', 'spectral_efficiency_proxy_bps_hz']]
    assert np.isfinite([sinr, snr, se]).all(), 'Nonfinite cohort outcome: must define missing-service handling, not silently discard'
    dl = cfg['imt']['downlink']
    predicted = dl['attenuation_factor']*np.log2(1+10**(np.minimum(sinr, dl['sinr_max'])/10))
    predicted[sinr < dl['sinr_min']] = 0
    np.testing.assert_allclose(se, predicted, rtol=1e-12, atol=1e-12)
    cnt = np.bincount(ix, minlength=1000)
    outage_counts = np.bincount(ix, weights=sinr < -6, minlength=1000)
    qsinr, qse = cluster_quantiles(sinr, ix, w, [.05, .5], se)
    qsnr, _ = cluster_quantiles(snr, ix, w, [.05])
    boot = dict(p5_sinr_db=qsinr[:, 0], p5_snr_db=qsnr[:, 0],
                p5_se_bps_hz=qse[:, 0], median_se_bps_hz=qse[:, 1],
                outage_pct=100*(w @ outage_counts)/(w @ cnt))
    metrics = dict(p5_sinr_db=np.quantile(sinr, .05, method='inverted_cdf'),
                   p5_snr_db=np.quantile(snr, .05, method='inverted_cdf'),
                   p5_se_bps_hz=np.quantile(se, .05, method='inverted_cdf'),
                   median_se_bps_hz=np.quantile(se, .5, method='inverted_cdf'),
                   outage_pct=100*np.mean(sinr < -6))
    common = dict(altitude_km=a, fs_height_m=h, lf_pct=lf, mode=mode)
    row = dict(**common, snapshots=1000, cohort_records=len(d),
               excluded_baseline_active_unserved=int((~cohort).sum()),
               cohort_service_lost=int((~d.served).sum()),
               mean_accepted_changes=float(snap.accepted_changes.mean()),
               paired_ids_and_population_verified=True,
               initial_performance_verified=mode.startswith('HO') or mode == 'BASELINE',
               reference_fs_height_m=20, complete=True, source=str(folder), baseline_source=str(base_case[0]),
               bootstrap_resamples=B, bootstrap_seed=SEED, exported_outage_threshold_db=dl['sinr_min'])
    if mode == 'BASELINE':
        base_boot = boot
    for k, v in metrics.items():
        lo, hi = np.quantile(boot[k], [.025, .975])
        row.update({k: float(v), k+'_low': float(lo), k+'_high': float(hi)})
        dq = boot[k]-base_boot[k]
        dlo, dhi = np.quantile(dq, [.025, .975])
        bvalues = {'p5_sinr_db': b.sinr_db, 'p5_snr_db': b.snr_db,
                   'p5_se_bps_hz': b.spectral_efficiency_proxy_bps_hz,
                   'median_se_bps_hz': b.spectral_efficiency_proxy_bps_hz}
        bv = 100*np.mean(b.sinr_db.to_numpy() < -6) if k == 'outage_pct' else np.quantile(
            bvalues[k], .5 if k.startswith('median') else .05, method='inverted_cdf')
        row.update({'delta_'+k: float(v-bv), 'delta_'+k+'_low': float(dlo), 'delta_'+k+'_high': float(dhi)})
    curves = []
    effects = []
    for name, arr in [('sinr', sinr), ('snr', snr)]:
        curves.extend(cdf_rows(arr, common, name))
    affected = d.reassigned.to_numpy() if mode.startswith('HO') else d.power_backoff_db.to_numpy() > 0
    row['directly_affected_pct'] = 100*affected.mean()
    if mode != 'BASELINE':
        for name, arr, barr in [('delta_sinr', sinr, b.sinr_db.to_numpy()), ('delta_snr', snr, b.snr_db.to_numpy())]:
            delta = arr-barr
            for group, mask in [('afetados', affected), ('nao_afetados', ~affected)]:
                curves.extend(cdf_rows(delta[mask], common, name, group))
                if not mask.any():
                    effects.append(dict(**common, metric=name, group=group, records=0))
                    continue
                nums = np.bincount(ix, weights=delta*mask, minlength=1000)
                den = np.bincount(ix, weights=mask.astype(int), minlength=1000)
                denom = w @ den
                means = (w @ nums)[denom > 0]/denom[denom > 0]
                low, high = np.quantile(means, [.025, .975])
                qs = np.quantile(delta[mask], [.05, .5, .95], method='inverted_cdf')
                effects.append(dict(**common, metric=name, group=group, records=int(mask.sum()),
                                    mean=float(delta[mask].mean()), mean_low=low, mean_high=high,
                                    p5=qs[0], median=qs[1], p95=qs[2], valid_bootstraps=len(means),
                                    worsened_pct=100*np.mean(delta[mask] < -1e-6)))
    assert fingerprint(folder) == before, 'Source changed during read'
    return row, curves, effects, boot, before


def connect_margins(rows, cases):
    margins = pd.read_csv(M07)
    results = []
    expanded = [(dict(r), False) for r in rows]
    for r in rows:
        if r['fs_height_m'] == 20 and not r['mode'].startswith('HO'):
            copy = dict(r)
            copy['fs_height_m'] = 40
            expanded.append((copy, True))
    for r, shared in expanded:
        key = (r['altitude_km'], r['fs_height_m'], r['lf_pct'], r['mode'])
        performance_key = (key[0], 20 if shared else key[1], key[2], key[3])
        candidates = margins[(margins.altitude_km == key[0]) & (margins.fs_height_m == key[1]) &
                             (margins.lf_pct == key[2]) & (margins['mode'] == key[3])]
        assert len(candidates) == 1
        old = candidates.iloc[0]
        folder = Path(old.source)
        cfg = yaml.safe_load((folder / 'tcc2_executed_config.yaml').read_text(encoding='utf-8'))
        left, right = physical(cfg), physical(cases[performance_key][2])
        if shared:
            # Only receiver-height/clutter settings may differ; PBO/UE physics must match.
            for item in [left, right]:
                fs = item['single_earth_station']
                fs['geometry'].pop('height')
                for field in ['mean_clutter_height', 'below_rooftop']:
                    fs['param_p619'].pop(field)
            # Independent evidence that FS40 shares the baseline UE state.
            for hk in [k for k in cases if k[:3] == key[:3] and k[3].startswith('HO')]:
                np.testing.assert_array_equal(cases[hk][3].initial_performance_sha256,
                                              cases[(key[0],20,key[2],'BASELINE')][3].initial_performance_sha256)
        match = left == right
        snapshot_path = folder / 'tcc2_snapshots.csv.gz'
        with gzopen(snapshot_path, 'rt') as f:
            all07 = pd.read_csv(f, usecols=['snapshot_id','secondary_seed','realization_sha256',
                                          'baseline_links_sha256','inr_after_db'])
        old_manifest = json.loads((folder / 'tcc2_manifest.json').read_text(encoding='utf-8'))
        assert len(all07) == old_manifest['completed_snapshots'] == old.snapshots
        np.testing.assert_array_equal(all07.snapshot_id, np.arange(1,len(all07)+1))
        np.testing.assert_allclose(-6-np.quantile(all07.inr_after_db, .8, method='inverted_cdf'), old.margin_db, atol=1e-12)
        cached_path = M07.parents[1] / 'interferencia_completa/cache' / ('_'.join(map(str,key))+'.json')
        cached = json.loads(cached_path.read_text(encoding='utf-8'))
        assert cached['signature']['sha256'] == hashlib.sha256(snapshot_path.read_bytes()).hexdigest()
        for field in ['margin_db','margin_ci_low_db','margin_ci_high_db']:
            np.testing.assert_allclose(cached['metrics'][field], old[field], rtol=0, atol=1e-12)
        first = all07.iloc[:1000]
        new = cases[performance_key][3]
        same_seeds = np.array_equal(first.secondary_seed, new.secondary_seed)
        realization_matches = int(np.sum(first.realization_sha256.to_numpy() == new.realization_sha256.to_numpy()))
        link_matches = int(np.sum(first.baseline_links_sha256.to_numpy() == new.baseline_links_sha256.to_numpy()))
        paired = same_seeds and realization_matches == 1000 and link_matches == 1000
        err = float(np.max(np.abs(first.inr_after_db-new.inr_after_db)))
        interference_consistent = same_seeds and link_matches == 1000 and err < 1e-9
        # Cross-campaign joint user pairing is not required for marginal tradeoff axes.
        # Report whole-realization hash differences instead of claiming full identity.
        valid = match and same_seeds and (shared or interference_consistent)
        results.append(dict(**r, margin_db=old.margin_db, margin_low=old.margin_ci_low_db,
                            margin_high=old.margin_ci_high_db, margin_snapshots=old.snapshots,
                            margin_partial=bool(old.partial), physical_config_match=match,
                            cross_campaign_paired=paired and not shared,
                            cross_campaign_interference_consistent=interference_consistent and not shared,
                            realization_hash_matches=realization_matches if not shared else np.nan,
                            initial_link_hash_matches=link_matches if not shared else np.nan,
                            max_inr_difference_db=err if not shared else np.nan,
                            performance_shared_from_fs20=shared,
                            pairing_scope='UE reference shared; FS INR not directly comparable' if shared else 'same physical configuration and INR',
                            tradeoff_valid=valid, margin_source=str(folder)))
    save_csv(OUT / 'compromisso.csv', results)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--test-only', action='store_true')
    parser.add_argument('--limit', type=int, default=0)
    args = parser.parse_args()
    self_test()
    if args.test_only:
        return
    (OUT / 'cache').mkdir(parents=True, exist_ok=True)
    cases = inventory()
    w = weights()
    rows, curves, effects = [], [], []
    start = time.monotonic()
    done = 0
    for a in [340, 525]:
        for lf in [20, 50]:
            bk = (a, 20, lf, 'BASELINE')
            if bk not in cases:
                continue
            base = base_counts = base_boot = None
            keys = [k for k in cases if k[0] == a and k[2] == lf]
            keys.sort(key=lambda k: (k[1], MODES.index(k[3])))
            for key in keys:
                case = cases[key]
                tag = f'{key[0]}_FS{key[1]}_LF{key[2]}_{key[3]}'
                cache = OUT / 'cache' / (tag+'.json')
                current = fingerprint(case[0])
                reused = False
                if cache.exists():
                    saved = json.loads(cache.read_text(encoding='utf-8'))
                    reused = saved['fingerprint'] == current and saved['version'] == VERSION and saved['baseline_fingerprint'] == fingerprint(cases[bk][0])
                if reused:
                    row = saved['row']
                    cv = pd.read_csv(cache.with_suffix('.curves.csv')).to_dict('records')
                    ef = saved['effects']
                    boot = dict(np.load(cache.with_suffix('.npz')))
                else:
                    if base is None:
                        print(f'Read baseline {a} LF{lf}', flush=True)
                        base, base_counts = users(cases[bk][0])
                    print(f'Analyze {tag}', flush=True)
                    row, cv, ef, boot, fp = analyze_case(key, case, cases[bk], base, base_counts, w, base_boot)
                    save_csv(cache.with_suffix('.curves.csv'), cv)
                    np.savez_compressed(cache.with_suffix('.npz'), **boot)
                    saved = dict(version=VERSION, fingerprint=fp, baseline_fingerprint=fingerprint(cases[bk][0]), row=row, effects=ef)
                    cache.write_text(json.dumps(saved, indent=2), encoding='utf-8')
                if key == bk:
                    base_boot = boot
                rows.append(row)
                curves.extend(cv)
                effects.extend(ef)
                done += 1
                save_csv(OUT / 'metricas.csv', rows)
                save_csv(OUT / 'impactos.csv', effects)
                print(f'DONE {done}/{len(cases)} {tag}; {time.monotonic()-start:.0f}s; P5SE={row["p5_se_bps_hz"]:.4f}, outage={row["outage_pct"]:.4f}%', flush=True)
                if args.limit and done >= args.limit:
                    return
    save_csv(OUT / 'curvas.csv', curves)
    connect_margins(rows, cases)
    (OUT / 'metodo.json').write_text(json.dumps(dict(version=VERSION, bootstrap_resamples=B,
        bootstrap_seed=SEED, bootstrap_unit='snapshot inteiro, mesmos pesos para referencia e mitigacao',
        cohort='usuarios ativos e atendidos na referencia FS20, IDs/posicoes/hash de populacao verificados',
        quantile='inverted_cdf: menor valor com CDF empirica >= p; cada usuario-snapshot tem peso 1',
        ci='percentis 2.5 e 97.5 das estimativas bootstrap; intervalos pontuais, sem correcao multipla',
        outage='SINR < -6 dB; nao reutiliza sinr_outage exportado (-10 dB)',
        spectral_efficiency='proxy exportada pelo SHARC, validada contra downlink SINR_min/max e attenuation_factor',
        cdf='ECDF; vertices reduzidos para desenho, estatisticas e bootstrap usam todos os registros',
        tradeoff='margem07 e desempenho08: configuracoes, sementes, hashes de contribuicoes e INR conferidos; diferencas no hash global de realizacao reportadas, sem presumir pareamento integral entre campanhas; IC marginais',
        source_writes=False), indent=2), encoding='utf-8')
    print('COMPLETE', flush=True)


if __name__ == '__main__':
    main()
