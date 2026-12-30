"""Read-only audit of existing final campaign 07 geometry and ROC tables."""
import logging
import sys
import json
import hashlib
import gzip
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'reports/risco_angular_campanha07'))
import analisar as a

d = a.pd.read_csv(a.OUT / 'observacoes.csv')
m = a.pd.read_csv(a.OUT / 'metricas_por_cenario.csv')
v = m[m.partition.eq('evaluation')]
for (alt, h, lf), g in d.groupby(['altitude_km', 'fs_height_m', 'lf_pct']):
    meta = json.loads((a.CACHE / f'initial_{alt}_{h}_{lf}.json').read_text())
    cache = a.CACHE / f'initial_{alt}_{h}_{lf}.csv'
    assert hashlib.sha256(cache.read_bytes()).hexdigest() == meta['csv_sha256']
    for raw, stat in meta['sources'].items():
        p = Path(raw)
        assert p.stat().st_size == stat['bytes'] and p.stat().st_mtime_ns == stat['mtime_ns']
    folder = Path(next(iter(meta['sources']))).parent
    with gzip.open(folder / 'tcc2_snapshots.csv.gz', 'rt') as f:
        raw = a.pd.read_csv(f).set_index('snapshot_id').loc[g.snapshot_id]
    a.np.testing.assert_array_equal(raw.secondary_seed, g.secondary_seed)
    a.np.testing.assert_allclose(raw.inr_before_db, g.inr_before_db, atol=1e-10)
    cached = a.pd.read_csv(cache).set_index('snapshot_id').loc[g.snapshot_id]
    a.np.testing.assert_allclose(cached.min_rx_active_deg, g.min_rx_active_deg)
    ev = g[g.partition.eq('evaluation')]
    se = g[g.partition.eq('selection')]
    assert len(ev) == len(se) == 5000
    assert not set(ev.secondary_seed) & set(se.secondary_seed)
    direction = '<' if alt == 340 else '>'
    value, _ = a.auc_roc(ev.min_rx_active_deg.to_numpy(), ev.critical.to_numpy(), direction)
    old = v[(v.altitude_km == alt) & (v.fs_height_m == h) & (v.lf_pct == lf)].iloc[0]
    assert abs(value-old.auc_selected) < 1e-12
    boot = a.bootstrap(ev.min_rx_active_deg.to_numpy(), ev.critical.to_numpy(),
                       direction, old.threshold_deg)
    ci = a.np.quantile(boot[:, 0] if direction == '<' else 1-boot[:, 0], [.025,.975])
    a.np.testing.assert_allclose(ci, [old.auc_selected_ci_low,old.auc_selected_ci_high], atol=1e-12)
    print('VERIFIED', alt, h, lf, 'n', len(g), 'AUC_eval', value,
          'critical_all', g.critical.mean(), 'max_error', g.reconstructed_inr_error_db.max(), flush=True)
    print('GEOMETRY', 'min_angle_equals_top_angle_pct',
          100*a.np.isclose(g.min_rx_active_deg, g.top1_rx_offaxis_deg, atol=1e-7, rtol=0).mean(),
          'spearman', g[['min_rx_active_deg','inr_before_db','top1_rx_offaxis_deg',
                         'top1_tx_gain_dbi','active_beams']].corr(method='spearman').iloc[0].to_dict(), flush=True)
    if alt == 525:
        print(g.assign(side=g.min_rx_active_deg.gt(11)).groupby('side')[[
            'inr_before_db','critical','top1_rx_offaxis_deg','top1_tx_offaxis_deg',
            'top1_rx_gain_dbi','top1_tx_gain_dbi','top1_fraction','active_beams']].median().to_string(), flush=True)
        print('critical_by_side',g.assign(side=g.min_rx_active_deg.gt(11)).groupby('side').critical.agg(['mean','size']).to_string(),flush=True)
for alt,g in v.groupby('altitude_km'):
    print('AGGREGATE',alt,'macro',g[['auc_selected','tpr','fpr','flagged','prevalence']].mean().to_dict())
    print('POOLED', 'TPR',g.tp.sum()/(g.tp.sum()+g.fn.sum()),'FPR',g.fp.sum()/(g.fp.sum()+g.tn.sum()),
          'counts',g[['tp','fp','fn','tn']].sum().to_dict())
    obs=d[d.altitude_km.eq(alt)&d.partition.eq('evaluation')]
    print('POOLED_AUC',a.auc_roc(obs.min_rx_active_deg.to_numpy(),obs.critical.to_numpy(), '<' if alt==340 else '>')[0])
    selected=d[d.altitude_km.eq(alt)&d.partition.eq('selection')]
    options=[]
    for sense in ['<','>']:
        rates=[a.threshold_rates(z.min_rx_active_deg.to_numpy(),z.critical.to_numpy(),sense)
               for _,z in selected.groupby(['fs_height_m','lf_pct'])]
        tp=a.np.mean([r[0] for r in rates],axis=0)
        fp=a.np.mean([r[1] for r in rates],axis=0)
        table=a.pd.DataFrame(dict(direction=sense,threshold=a.GRID,j=tp-fp,fpr=fp))
        options.append(table.sort_values(['j','fpr','threshold'],ascending=[False,True,True]).iloc[0])
    print('RESELECTED',a.pd.DataFrame(options).sort_values(['j','fpr','threshold'],ascending=[False,True,True]).iloc[0].to_dict())
print('EVALUATION_TABLE')
print(v[['altitude_km','fs_height_m','lf_pct','n','critical','prevalence','direction',
         'auc_selected','auc_selected_ci_low','auc_selected_ci_high','tpr','fpr','flagged']].to_string(index=False))
print('DONE', flush=True)
