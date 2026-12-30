"""Paired subgroup statistics, read-only raw inputs, exact cluster bootstrap."""
from analisar import (OUT, KEYS, users, fingerprint, weights, cluster_quantiles,
                      save_csv, read_snapshots, B, SEED, self_test)
import argparse
import json
import time
from pathlib import Path
import numpy as np
import pandas as pd

DEST = OUT / 'grupos_pareados'
VERSION = 'group-fixed-within-configuration-exact-cluster-v1'


def estimates(d, w):
    ids = d.snapshot_id.to_numpy(dtype=int)-1
    sinr = d.sinr_db.to_numpy()
    snr = d.snr_db.to_numpy()
    se = d.spectral_efficiency_proxy_bps_hz.to_numpy()
    assert np.isfinite([sinr, snr, se]).all()
    order = np.argsort(sinr)
    assert (np.diff(se[order]) >= -1e-12).all()
    counts = np.bincount(ids, minlength=1000)
    denominator = w @ counts
    valid = denominator > 0
    ww = w[valid]
    qs, qe = cluster_quantiles(sinr, ids, ww, [.05, .5], se)
    qn, _ = cluster_quantiles(snr, ids, ww, [.05, .5])
    point, boot = {}, {}
    for metric, x, q in [('sinr_db', sinr, qs), ('snr_db', snr, qn), ('se_bps_hz', se, qe)]:
        for j, (label, p) in enumerate([('p5', .05), ('median', .5)]):
            k = label+'_'+metric
            point[k] = float(np.quantile(x, p, method='inverted_cdf'))
            boot[k] = q[:, j]
    point['outage_pct'] = float(100*np.mean(sinr < -6))
    boot['outage_pct'] = 100*(ww @ np.bincount(ids, weights=sinr < -6, minlength=1000))/denominator[valid]
    return point, boot, valid


def run():
    self_test()
    (DEST/'cache').mkdir(parents=True, exist_ok=True)
    (DEST/'csvs').mkdir(exist_ok=True)
    inventory = pd.read_csv(OUT/'inventario.csv')
    w = weights()
    all_rows = []
    started = time.monotonic()
    for alt in [340, 525]:
        for lf in [20, 50]:
            cohort_cases = inventory[(inventory.altitude_km == alt) & (inventory.lf_pct == lf)]
            br = cohort_cases[cohort_cases['mode'] == 'BASELINE'].iloc[0]
            bp = Path(br.source)
            bf = fingerprint(bp)
            base, base_counts = users(bp)
            bs = read_snapshots(bp)
            for _, case in cohort_cases[cohort_cases['mode'] != 'BASELINE'].iterrows():
                mode, height = case['mode'], int(case.fs_height_m)
                path = Path(case.source)
                signature = dict(version=VERSION, source=fingerprint(path), baseline=bf, b=B, seed=SEED)
                cache = DEST/'cache'/f'{alt}_FS{height}_LF{lf}_{mode}.json'
                if cache.exists():
                    previous = json.loads(cache.read_text())
                    if previous['signature'] == signature:
                        all_rows.extend(previous['rows'])
                        continue
                assert case.complete
                snap = read_snapshots(path)
                for key in ['snapshot_id', 'secondary_seed', 'service_population_sha256']:
                    np.testing.assert_array_equal(snap[key], bs[key])
                if mode.startswith('HO'):
                    np.testing.assert_array_equal(snap.initial_performance_sha256, bs.initial_performance_sha256)
                data, counts = users(path)
                np.testing.assert_array_equal(counts, base_counts)
                for key in KEYS:
                    np.testing.assert_array_equal(data[key], base[key])
                served = base.served.to_numpy()
                before, after = base.loc[served], data.loc[served]
                assert after.served.all(), 'Loss of service requires explicit treatment'
                affected = after.reassigned.to_numpy() if mode.startswith('HO') else after.power_backoff_db.to_numpy() > 0
                rows = []
                for group, mask in [('afetados', affected), ('nao_afetados', ~affected)]:
                    n = int(mask.sum())
                    common = dict(altitude_km=alt, lf_pct=lf, fs_height_m=height, mode=mode,
                                  technique='HO' if mode.startswith('HO') else 'PBO',
                                  setting=int(mode[2:] if mode.startswith('HO') else mode[3:-2]),
                                  group=group, user_snapshot_records=n, cohort_records=len(after),
                                  group_pct=100*n/len(after), snapshots_total=1000,
                                  snapshots_with_group=int(after.loc[mask, 'snapshot_id'].nunique()),
                                  paired_verified=True, reference_fs_height_m=20,
                                  bootstrap_replicates=B, bootstrap_seed=SEED, source=str(path),
                                  baseline_source=str(bp), user_count_unit='user-snapshot; not persistent people')
                    if n == 0:
                        rows.append(dict(**common, metric='undefined_empty_group'))
                        continue
                    p0, b0, valid0 = estimates(before.loc[mask], w)
                    p1, b1, valid1 = estimates(after.loc[mask], w)
                    np.testing.assert_array_equal(valid0, valid1)
                    for metric in p0:
                        lo0, hi0 = np.quantile(b0[metric], [.025, .975])
                        lo1, hi1 = np.quantile(b1[metric], [.025, .975])
                        dl, dh = np.quantile(b1[metric]-b0[metric], [.025, .975])
                        rows.append(dict(**common, metric=metric, before=p0[metric], after=p1[metric],
                                         delta=p1[metric]-p0[metric], before_low=lo0, before_high=hi0,
                                         after_low=lo1, after_high=hi1, delta_low=dl, delta_high=dh,
                                         valid_bootstraps=int(valid0.sum()),
                                         empty_bootstraps=int((~valid0).sum())))
                assert fingerprint(path) == signature['source'] and fingerprint(bp) == bf
                cache.write_text(json.dumps(dict(signature=signature, rows=rows)), encoding='utf-8')
                all_rows.extend(rows)
                print(f'{alt} LF{lf} FS{height} {mode}: {len(all_rows)//14}/88; {time.monotonic()-started:.0f}s', flush=True)
    result = pd.DataFrame(all_rows)
    assert len(result) == 88*2*7
    save_csv(DEST/'csvs/metricas_grupos_completas.csv', result)
    print('DONE: paired subgroup statistics', flush=True)


if __name__ == '__main__':
    run()
