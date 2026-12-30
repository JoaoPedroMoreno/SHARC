import sys, logging
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
PERF=ROOT/'reports/desempenho_campanha08'
sys.path.insert(0,str(PERF))
import analisar as orig
import numpy as np
import pandas as pd
CACHE=HERE/'pares'
def extract(h):
    inv=pd.read_csv(PERF/'inventario.csv')
    inv=inv.query("altitude_km==@h and lf_pct==50 and fs_height_m==20").set_index('mode')
    orig.COLS=list(dict.fromkeys(orig.COLS+['service_elevation_deg','rx_power_dbm','interference_dbm','noise_dbm','desired_path_loss_db','desired_tx_gain_dbi']))
    def load(mode):
        print(h,mode,flush=True)
        row=inv.loc[mode]
        assert row.complete
        p=Path(row.source)
        return (*orig.users(p),orig.read_snapshots(p))
    base,c0,s0=load('BASELINE')
    cols=['snapshot_id','user_id','sinr_db','snr_db','spectral_efficiency_proxy_bps_hz','service_elevation_deg','rx_power_dbm','interference_dbm','noise_dbm','desired_path_loss_db','desired_tx_gain_dbi']
    def save(name,mask,d,ref=False):
        x=d.loc[mask,cols].copy()
        if ref:
            for k in cols[2:]:
                x['ref_'+k]=base.loc[mask,k].values
        x.to_pickle(CACHE/f'{h}_{name}.pkl')
    for mode in ['HO30']+[f'PBO{i}km' for i in range(10,101,10)]:
        d,c,s=load(mode)
        for k in ['snapshot_id','secondary_seed','service_population_sha256']+(['initial_performance_sha256'] if mode=='HO30' else []):
            np.testing.assert_array_equal(s[k],s0[k])
        np.testing.assert_array_equal(c,c0)
        for k in orig.KEYS:
            np.testing.assert_array_equal(base[k],d[k])
        assert d.served[base.served].all()
        m=base.served & (d.reassigned if mode=='HO30' else d.power_backoff_db>0)
        if mode=='HO30':
            save(mode,m,d,True)
        else:
            if mode=='PBO10km': fixed=m.copy()
            assert m[fixed].all()
            save(mode,fixed,d)
            if h==525 and mode in ['PBO60km','PBO70km','PBO100km']:
                if mode=='PBO60km': sixty=m.copy()
                assert m[sixty].all()
                save('fixed60_'+mode,sixty,d,mode=='PBO60km')
        del d
if __name__=='__main__':
    CACHE.mkdir(exist_ok=True)
    for h in [525,340]: extract(h)
