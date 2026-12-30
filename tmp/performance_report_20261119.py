"""Read-only campaign-08 preview. Writes derived report tables only on C:."""
import logging
import sys
from pathlib import Path

ROOT = Path(r'C:\GitHub\SHARC')
sys.path[:0] = [str(ROOT / '.venv/Lib/site-packages'), str(ROOT / 'tmp/tcc07_plot_deps')]
import json
import datetime as dt
import heapq
import numpy as np
import pandas as pd
from isal.igzip import open as gzopen

RAW = Path(r'D:\SHARC_outputs\08_TCC2_DC_MSS_performance')
OUT = ROOT / 'reports/campanha08_20261119'
COLS = ['snapshot_id', 'secondary_seed', 'user_id', 'beam_id', 'cell_id',
        'active', 'served', 'sinr_outage', 'sinr_db', 'snr_db', 'reassigned',
        'power_backoff_db', 'spectral_efficiency_proxy_bps_hz',
        'served_rate_proxy_mbps', 'distance_to_cell_center_m', 'primary_satellite_id']
KEYS = ['snapshot_id', 'secondary_seed', 'user_id', 'beam_id', 'cell_id',
        'primary_satellite_id', 'distance_to_cell_center_m']
SNAPFIELDS = ['snapshot_id', 'secondary_seed', 'service_population_sha256',
              'initial_performance_sha256', 'accepted_changes', 'active_pbo_beams']


def inventory():
    now = dt.datetime.now()
    inputs = [p.stem for p in (ROOT / 'sharc/campaigns/08_TCC2_DC_MSS_performance/input').glob('*.yaml')]
    records = {}
    for folder in RAW.iterdir():
        path = folder / 'tcc2_manifest.json'
        if not path.exists():
            continue
        m = json.loads(path.read_text())
        stat = path.stat()
        records[m['scenario']] = dict(scenario=m['scenario'], n=m['completed_snapshots'],
            complete=m['complete'], started=dt.datetime.fromtimestamp(stat.st_ctime),
            updated=dt.datetime.fromtimestamp(stat.st_mtime), source=str(folder))
    active = [s for s in inputs if s in records and not records[s]['complete']]
    pending = [s for s in inputs if s not in records]
    rates = {}
    # Previous read-only observation in this thread, 18 Nov around 18:14 local.
    earlier = {'PBO50km':423, 'PBO60km':423, 'PBO70km':421, 'PBO80km':415,
               'PBO90km':420, 'HO10':373, 'HO15':297, 'HO20':219,
               'HO25':182, 'HO30':138, 'HO5':131}
    for s in active:
        r = records[s]
        alt = int(s.split('_noPY_')[1].split('km')[0])
        mode = s.split('_Azi90_')[1]
        start, count = r['started'], 0
        if alt == 340:
            start, count = dt.datetime(2026,11,18,18,14), earlier[mode]
        speed = (r['n']-count) / ((r['updated']-start).total_seconds()/3600)
        rates[alt,mode] = speed
        r['recent_snapshots_per_hour'] = speed
        r['estimated_finish'] = now + dt.timedelta(hours=(1000-r['n'])/speed)
    completed = [s for s in inputs if s in records and records[s]['complete']]
    base525 = next(r for s,r in records.items() if '525km' in s and '_BASELINE' in s)
    r525 = 1000 / ((base525['updated']-base525['started']).total_seconds()/3600)
    r340 = np.mean([v for (a,m),v in rates.items() if a==340 and m.startswith('PBO')])
    forecasts = []
    for factor in [1, .8, 1.2]:
        workers = []
        for i,s in enumerate(active):
            r=records[s]
            heapq.heappush(workers, ((1000-r['n'])/(r['recent_snapshots_per_hour']*factor),i))
        for s in pending:
            assert '_525km_' in s
            mode=s.split('_Azi90_')[1]
            speed = r525*(rates.get((340,mode),r340)/r340) if mode.startswith('HO') else r525
            if (525,mode) in rates:
                speed=rates[525,mode]
            ready,i=heapq.heappop(workers)
            heapq.heappush(workers,(ready+1000/(speed*factor),i))
        hours=max(x[0] for x in workers)
        forecasts.append(dict(speed_factor=factor,hours=hours,finish=now+dt.timedelta(hours=hours)))
    result=dict(as_of=now,inputs=len(inputs),completed=len(completed),active=len(active),
                pending=len(pending),snapshots=sum(records[s]['n'] for s in inputs if s in records),
                forecasts=forecasts,completed_cases=completed,pending_cases=pending)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'status.json').write_text(json.dumps(result,indent=2,default=str),encoding='utf-8')
    pd.DataFrame(records.values()).to_csv(OUT/'inventario.csv',index=False,encoding='utf-8-sig')
    print('STATUS',json.dumps(result,default=str),flush=True)


def snapshots(folder,n):
    with gzopen(folder/'tcc2_snapshots.csv.gz','rt') as f:
        data=pd.read_csv(f,usecols=SNAPFIELDS,nrows=n)
    np.testing.assert_array_equal(data.snapshot_id,np.arange(1,n+1))
    return data


def chunks(folder,n):
    with gzopen(folder/'tcc2_performance_users.csv.gz','rt') as f:
        for data in pd.read_csv(f,usecols=COLS,chunksize=50000):
            part=data.loc[(data.snapshot_id<=n)&data.active].copy()
            if len(part):
                yield part
            if data.snapshot_id.max()>n:
                break


def analyze(alt,n,modes):
    baseline_folder=next(RAW.glob(f'*{alt}km_FS20m_LF50_Azi90_BASELINE_*'))
    bs=snapshots(baseline_folder,n)
    print(f'READ baseline {alt}, {n} snapshots',flush=True)
    base=pd.concat(chunks(baseline_folder,n),ignore_index=True)
    results=[]
    for mode in modes:
        folder=next(RAW.glob(f'*{alt}km_FS20m_LF50_Azi90_{mode}_*'))
        manifest=json.loads((folder/'tcc2_manifest.json').read_text())
        assert manifest['completed_snapshots']>=n
        snap=snapshots(folder,n)
        for key in ['snapshot_id','secondary_seed','service_population_sha256']:
            np.testing.assert_array_equal(snap[key],bs[key])
        if mode.startswith('HO'):
            np.testing.assert_array_equal(snap.initial_performance_sha256,bs.initial_performance_sha256)
        print(f'READ {alt} {mode}',flush=True)
        offset=0; arrays={k:[] for k in ['sinr','snr','se','rate','delta_sinr','delta_snr']}
        totals=dict(n=0,outage=0,lost=0,affected=0,affected_sinr=0.,affected_snr=0.,worse=0,better=0)
        clusters=np.zeros((n,5)) # cohort size, baseline SE sum, final SE sum, baseline/final outage
        stream=[base] if mode=='BASELINE' else chunks(folder,n)
        for chunk in stream:
            b=base.iloc[offset:offset+len(chunk)].reset_index(drop=True)
            d=chunk.reset_index(drop=True)
            for key in KEYS:
                np.testing.assert_array_equal(d[key],b[key])
            offset+=len(chunk)
            mask=b.served.to_numpy()
            b=b.loc[mask];d=d.loc[mask]
            assert np.isfinite(d[['sinr_db','snr_db','spectral_efficiency_proxy_bps_hz']]).all().all()
            delta=d.sinr_db.to_numpy()-b.sinr_db.to_numpy()
            ds=d.snr_db.to_numpy()-b.snr_db.to_numpy()
            affected=d.reassigned.to_numpy() if mode.startswith('HO') else d.power_backoff_db.to_numpy()>0
            values=[d.sinr_db,d.snr_db,d.spectral_efficiency_proxy_bps_hz,d.served_rate_proxy_mbps,delta,ds]
            for key,val in zip(arrays,values):arrays[key].append(np.asarray(val))
            totals['n']+=len(d);totals['outage']+=int(d.sinr_outage.sum());totals['lost']+=int((~d.served).sum())
            totals['affected']+=int(affected.sum());totals['affected_sinr']+=float(delta[affected].sum());totals['affected_snr']+=float(ds[affected].sum())
            totals['worse']+=int((delta<-1e-6).sum());totals['better']+=int((delta>1e-6).sum())
            ix=d.snapshot_id.to_numpy()-1
            for col,v in enumerate([np.ones(len(d)),b.spectral_efficiency_proxy_bps_hz,d.spectral_efficiency_proxy_bps_hz,b.sinr_outage.astype(int),d.sinr_outage.astype(int)]):
                clusters[:,col]+=np.bincount(ix,weights=np.asarray(v),minlength=n)
        assert offset==len(base) and (clusters[:,0]>0).all()
        a={k:np.concatenate(v) for k,v in arrays.items()}
        rng=np.random.default_rng(20260727);est=[]
        for start in range(0,10000,100):
            draws=rng.integers(0,n,size=(100,n))
            sums=clusters[draws].sum(axis=1)
            est.append(np.column_stack((100*(sums[:,2]/sums[:,1]-1),100*(sums[:,4]-sums[:,3])/sums[:,0])))
        ci=np.quantile(np.concatenate(est),[.025,.975],axis=0)
        count=totals['n'];aff=totals['affected']
        row=dict(altitude_km=alt,fs_height_m=20,lf_pct=50,mode=mode,snapshots_analyzed=n,
            source_completed_at_read=manifest['complete'],source_snapshots_at_read=manifest['completed_snapshots'],
            cohort_records=count,baseline_active_unserved_excluded=int((~base.served).sum()),
            p5_sinr_db=float(np.quantile(a['sinr'],.05,method='inverted_cdf')),
            median_sinr_db=float(np.median(a['sinr'])),p5_snr_db=float(np.quantile(a['snr'],.05,method='inverted_cdf')),
            mean_se_bps_hz=float(a['se'].mean()),p5_se_bps_hz=float(np.quantile(a['se'],.05,method='inverted_cdf')),
            mean_rate_proxy_mbps=float(a['rate'].mean()),outage_pct=100*totals['outage']/count,
            service_lost_records=totals['lost'],mean_delta_sinr_db=float(a['delta_sinr'].mean()),
            mean_delta_snr_db=float(a['delta_snr'].mean()),directly_affected_pct=100*aff/count,
            affected_mean_delta_sinr_db=totals['affected_sinr']/aff if aff else None,
            affected_mean_delta_snr_db=totals['affected_snr']/aff if aff else None,
            sinr_worse_pct=100*totals['worse']/count,sinr_better_pct=100*totals['better']/count,
            relative_mean_se_change_pct=100*(clusters[:,2].sum()/clusters[:,1].sum()-1),
            relative_mean_se_change_ci95_low=ci[0,0],relative_mean_se_change_ci95_high=ci[1,0],
            outage_difference_pp=100*(clusters[:,4].sum()-clusters[:,3].sum())/count,
            outage_difference_ci95_low=ci[0,1],outage_difference_ci95_high=ci[1,1],
            bootstrap_replicates=10000,bootstrap_seed=20260727,mean_accepted_ho=float(snap.accepted_changes.mean()),
            source=str(folder),paired_ids_population_and_geometry_verified=True)
        results.append(row)
        (OUT/f'performance_{alt}.json').write_text(json.dumps(results,indent=2),encoding='utf-8')
        pd.DataFrame(results).to_csv(OUT/f'performance_{alt}.csv',index=False,encoding='utf-8-sig')
        print('RESULT',json.dumps(row),flush=True)


if __name__=='__main__':
    inventory()
    if '--status-only' not in sys.argv:
        analyze(340,1000,['BASELINE','HO5','HO30','PBO10km','PBO40km','PBO100km'])
        analyze(525,500,['BASELINE','HO10'])
        inventory()
