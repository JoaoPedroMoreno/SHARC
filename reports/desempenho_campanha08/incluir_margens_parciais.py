"""Include four previously validated partial margins without rereading simulations."""
from analisar import OUT
import pandas as pd

path = OUT / 'compromisso.csv'
df = pd.read_csv(path)
mask = (df.margin_partial & (df.altitude_km == 340) &
        (df.fs_height_m == 40) & (df.lf_pct == 20) &
        df['mode'].isin(['PBO50km', 'PBO60km', 'PBO70km', 'PBO80km']))
assert mask.sum() == 4
assert df.loc[mask, 'physical_config_match'].all()
assert df.loc[mask, 'performance_shared_from_fs20'].all()
assert (df.loc[mask, 'margin_snapshots'] > 9000).all()
assert df.loc[mask, ['margin_db', 'margin_low', 'margin_high']].notna().all().all()
df.loc[mask, 'tradeoff_valid'] = True
df.to_csv(path, index=False)

import graficos
graficos.setup()
graficos.tradeoff()
graficos.report()
