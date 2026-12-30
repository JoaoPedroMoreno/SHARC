"""Read-only campaign-07 initial critical beam concentration audit."""
import logging
import sys
import site
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
site.addsitedir(str(ROOT / '.venv/Lib/site-packages'))
sys.path.insert(0, str(ROOT / 'tmp/tcc07_plot_deps'))
sys.path.insert(0, str(ROOT / 'sharc/campaigns/07_TCC2_DC_MSS_to_FS/Scripts'))
import csv
import hashlib
import json
import time
import numpy as np
import pandas as pd
from interference_postprocessing import open_gzip, read_gzip_csv, save_csv
try:
    from orjson import loads
except ImportError:
    loads = json.loads

OUT = Path(__file__).resolve().parent
CACHE = ROOT / 'sharc/campaigns/07_TCC2_DC_MSS_to_FS/plots/sintese_artigo/cache'


def signature(paths):
    return {str(p): dict(bytes=p.stat().st_size, mtime_ns=p.stat().st_mtime_ns) for p in paths}


def extract():
    decoder = json.JSONDecoder()
    for meta_path in sorted(CACHE.glob('initial_*.json')):
        started = time.monotonic()
        meta = json.loads(meta_path.read_text())
        alt, height, lf = map(int, meta_path.stem.split('_')[1:])
        stem = f'{alt}_{height}_{lf}'
        target = OUT / f'criticos_{stem}.csv'
        provenance = OUT / f'criticos_{stem}.json'
        sources = [Path(p) for p in meta['sources']]
        before = signature(sources)
        if before != meta['sources']:
            raise ValueError('Sources changed since validated initial-state export')
        if target.exists() and provenance.exists():
            old = json.loads(provenance.read_text())
            if old['sources'] == before and old['sha256'] == hashlib.sha256(target.read_bytes()).hexdigest():
                print(f'{stem}: cache valid', flush=True)
                continue
        raw = next(p for p in sources if p.name == 'tcc2_links.delta.jsonl.gz')
        snapshots = {int(r['snapshot_id']): r for r in read_gzip_csv(raw.with_name('tcc2_snapshots.csv.gz'))}
        previous = pd.read_csv(meta_path.with_suffix('.csv')).set_index('snapshot_id')
        rows, seen = [], set()
        print(f'{stem}: reading {raw.stat().st_size/1e9:.2f} GB', flush=True)
        with raw.open('rb', buffering=16*1024*1024) as compressed, open_gzip(compressed, 'rt', encoding='utf-8') as stream:
            header = loads(next(stream))
            assert header['format'] == 'tcc2-row-delta-v1'
            fields = [c for c in header['columns'] if c not in ('snapshot_id', 'secondary_seed', 'step')]
            ai, pi = fields.index('active'), fields.index('i_link_mw')
            for line in stream:
                frame = None
                if line.startswith('{"common":'):
                    common, _ = decoder.raw_decode(line, len('{"common":'))
                else:
                    frame = loads(line)
                    common = frame['common']
                if int(common['step']) != 0:
                    continue
                sid = int(common['snapshot_id'])
                assert sid not in seen and sid in snapshots
                seen.add(sid)
                snap = snapshots[sid]
                assert common['secondary_seed'] == snap['secondary_seed']
                inr = float(snap['inr_before_db'])
                if inr <= -6:
                    continue
                frame = frame if frame is not None else loads(line)
                assert frame['reset'] and len(frame['rows']) == frame['count']
                active = [r for r in frame['rows'] if r[ai] == 'True']
                values = np.array([float(r[pi]) for r in active])
                assert len(values) >= 3 and np.isfinite(values).all() and (values > 0).all()
                total = values.sum()
                ranked = np.sort(values)[::-1]
                f1, f3 = ranked[0]/total, ranked[:3].sum()/total
                error = abs(10*np.log10(total)-meta['noise_dbm']-inr)
                assert error < 1e-7
                assert abs(f1-float(previous.loc[sid, 'top1_fraction'])) < 1e-12
                rows.append(dict(altitude_km=alt, fs_height_m=height, lf_pct=lf,
                    snapshot_id=sid, secondary_seed=int(snap['secondary_seed']), inr_before_db=inr,
                    active_beams=len(values), aggregate_mw=total, top1_mw=ranked[0],
                    top2_mw=ranked[1], top3_mw=ranked[2], top1_3_mw=ranked[:3].sum(),
                    top1_pct=100*f1, top1_3_pct=100*f3, remaining_pct=100*(1-f3),
                    ho5_accepted=int(float(snap['accepted_changes'])),
                    ho5_inr_after_db=float(snap['inr_after_db']), ho5_stop=snap['stop_reason'],
                    reconstructed_inr_error_db=error))
                if sid % 2000 == 0:
                    print(f'  {stem}: snapshot {sid}', flush=True)
        assert seen == set(snapshots) and len(seen) == 10000
        assert len(rows) == sum(float(s['inr_before_db']) > -6 for s in snapshots.values())
        assert signature(sources) == before
        save_csv(target, rows)
        provenance.write_text(json.dumps(dict(sources=before, total_snapshots=len(seen),
            critical_snapshots=len(rows), sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
            seconds=time.monotonic()-started), indent=2), encoding='utf-8')
        print(f'{stem}: {len(rows)} critical; {time.monotonic()-started:.0f}s', flush=True)


def summarize():
    data = pd.concat([pd.read_csv(p) for p in sorted(OUT.glob('criticos_*.csv'))], ignore_index=True)
    results = []
    for key, group in data.groupby(['altitude_km', 'fs_height_m', 'lf_pct']):
        row = dict(zip(['altitude_km', 'fs_height_m', 'lf_pct'], key))
        row.update(n_critical=len(group), critical_pct=len(group)/100,
                   active_beams_median=group.active_beams.median(),
                   ho5_recovered_pct=100*group.ho5_inr_after_db.le(-6).mean(),
                   ho5_no_change_pct=100*group.ho5_accepted.eq(0).mean())
        for field in ['top1_pct', 'top1_3_pct']:
            row[field+'_mean'] = group[field].mean()
            for q in [.05, .5, .95]:
                row[field+f'_p{int(q*100):02d}'] = group[field].quantile(q)
            row[field+'_over50'] = 100*group[field].gt(50).mean()
        results.append(row)
    pd.DataFrame(results).to_csv(OUT/'resumo.csv', index=False, encoding='utf-8-sig')
    data.to_csv(OUT/'snapshots_criticos.csv', index=False, encoding='utf-8-sig')
    print(pd.DataFrame(results).to_string(index=False), flush=True)
    print(f'Total critical: {len(data)}; max INR error: {data.reconstructed_inr_error_db.max()}', flush=True)


if __name__ == '__main__':
    extract()
    summarize()
