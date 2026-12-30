"""Export one data table per paper PNG using existing derived tables only."""
from pathlib import Path

import numpy as np
import pandas as pd


def main():
    plots = Path(__file__).resolve().parents[1] / 'plots'
    source = plots / 'sintese_artigo'
    destination = plots / 'pngs_artigo' / 'csvs'
    destination.mkdir(parents=True, exist_ok=True)
    tables = {}
    margins = pd.read_csv(source / 'margens_bootstrap.csv')
    for technique, name, coordinate in [
        ('HO', 'margem_handover_bootstrap', 'max_handovers_per_snapshot'),
        ('PBO', 'margem_power_backoff_bootstrap', 'pbo_distance_km'),
    ]:
        frame = margins.loc[margins['mode'].eq('BASELINE') |
                            margins['mode'].str.startswith(technique)].copy()
        frame[coordinate] = frame['mode'].str.extract(r'(\d+)', expand=False).fillna('0').astype(int)
        tables[name] = frame.sort_values(['altitude_km', 'fs_height_m', 'lf_pct', coordinate])

    angular = pd.read_csv(source / 'angulos_trocas_quantis.csv')
    changes = angular.loc[angular['stage'].eq('change')]
    cost = changes.loc[changes['field'].eq('service_elevation_deg')].copy()
    cost['difference_definition'] = 'before_minus_after_degrees'
    tables['ho_custo_elevacao'] = cost
    angles = changes.loc[changes['field'].isin(['tx_offaxis_deg', 'rx_offaxis_deg'])].copy()
    angles['difference_definition'] = 'after_minus_before_degrees'
    angles['plotted_statistic'] = 'p50'
    tables['ho_mudanca_angulos'] = angles
    tables['ho_risco_angular_inicial'] = pd.read_csv(source / 'risco_angular_intervalos.csv')

    initial = pd.read_csv(source / 'geometria_inicial_snapshots.csv')
    initial['critical'] = initial['inr_before_db'] > -6
    rows = []
    keys = ['altitude_km', 'fs_height_m', 'lf_pct', 'critical']
    for values, group in initial.groupby(keys, sort=True):
        row = dict(zip(keys, values))
        quantiles = np.quantile(group['min_rx_active_deg'], [.05, .25, .5, .75, .95])
        row.update(dict(zip(['p05', 'p25', 'p50', 'p75', 'p95'], quantiles)))
        row.update(snapshots=len(group), field='min_rx_active_deg',
                   condition='INR_initial_gt_minus6_dB' if values[-1] else 'INR_initial_le_minus6_dB',
                   quantile_units='degrees', whiskers='p05_p95_not_confidence_interval')
        rows.append(row)
    tables['ho_geometria_snapshots_criticos'] = pd.DataFrame(rows)

    expected = {path.stem for path in destination.parent.glob('*.png')}
    if set(tables) != expected:
        raise ValueError('CSV names do not match the existing PNG set')
    for name, frame in tables.items():
        path = destination / (name + '.csv')
        frame.to_csv(path, index=False, encoding='utf-8-sig')
        restored = pd.read_csv(path)
        if len(restored) != len(frame):
            raise ValueError('CSV export row count mismatch')
        print(f'{path.name}: {len(frame)} rows')


if __name__ == '__main__':
    main()
