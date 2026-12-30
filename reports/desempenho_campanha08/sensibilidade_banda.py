"""Bandwidth sensitivity of existing campaign-07 INR; never run simulations."""
from analisar import ROOT, M07, gzopen, save_csv
import ast
import hashlib
import json
import math
import subprocess
from pathlib import Path
import numpy as np
import pandas as pd
import yaml

DEST = ROOT/'reports/sensibilidade_banda_inr'


def function_tree(text, class_name, method):
    tree = ast.parse(text)
    cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == class_name)
    fn = next(n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == method)
    return ast.dump(fn, include_attributes=False)


def recorded_bandwidth_samples(table):
    samples = []
    for r in table[table['mode'] == 'HO5'].to_dict('records'):
        path = Path(r['source'])/'tcc2_users.delta.jsonl.gz'
        with gzopen(path, 'rt') as f:
            header, frame = json.loads(next(f)), json.loads(next(f))
        assert frame['reset']
        columns = [c for c in header['columns'] if c not in ['snapshot_id','secondary_seed','step']]
        data = pd.DataFrame(frame['rows'], columns=columns)
        bw = data.loc[data.active == 'True', 'allocated_bandwidth_mhz'].astype(float)
        assert len(bw) and np.allclose(bw,4.5)
        samples.append(dict(altitude_km=r['altitude_km'],fs_height_m=r['fs_height_m'],lf_pct=r['lf_pct'],
                            snapshot_id=frame['common']['snapshot_id'],active_records=len(bw),
                            bandwidth_min_mhz=bw.min(),bandwidth_max_mhz=bw.max(),source=str(path)))
    save_csv(DEST/'amostras_banda_registrada.csv',samples)


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    table = pd.read_csv(M07)
    rows, audits, commits = [], [], {}
    checks = [('sharc/simulation.py', 'Simulation', 'scheduler'),
              ('sharc/simulation.py', 'Simulation', 'calculate_bw_weights'),
              ('sharc/cochannel_handover.py', 'CochannelHandover', 'physical')]
    for r in table.to_dict('records'):
        folder = Path(r['source'])
        config_path = folder/'tcc2_executed_config.yaml'
        cfg = yaml.safe_load(config_path.read_text(encoding='utf-8'))
        manifest = json.loads((folder/'tcc2_manifest.json').read_text(encoding='utf-8'))
        imt, fs, general = cfg['imt'], cfg['single_earth_station'], cfg['general']
        assert general['enable_cochannel'] and not general['enable_adjacent_channel']
        assert imt['ue']['k'] == 1 and imt['frequency'] == fs['frequency'] == 2155
        assert imt['bandwidth'] == 5 and fs['bandwidth'] == 29
        rb = float(imt['rb_bandwidth'])
        nrb = math.trunc((1-float(imt['guard_band_ratio']))*imt['bandwidth']/rb)
        occupied = math.trunc(nrb/imt['ue']['k'])*rb
        assert np.isclose(occupied,4.5)
        commit = manifest['git_commit']
        if commit not in commits:
            evidence = {}
            for file, cls, fn in checks:
                result = subprocess.run(['git','show',f'{commit}:{file}'], cwd=ROOT, text=True, encoding='utf-8', capture_output=True)
                if result.returncode:
                    evidence[file+':'+fn] = 'not_in_recorded_commit'
                    continue
                old = result.stdout
                current = (ROOT/file).read_text(encoding='utf-8')
                evidence[file+':'+fn] = function_tree(old, cls, fn) == function_tree(current, cls, fn)
            commits[commit] = evidence
        snap_path = folder/'tcc2_snapshots.csv.gz'
        stat0 = (snap_path.stat().st_size, snap_path.stat().st_mtime_ns)
        with gzopen(snap_path, 'rt') as f:
            snap = pd.read_csv(f, usecols=['snapshot_id','inr_after_db'])
        assert len(snap) == r['snapshots'] == manifest['completed_snapshots']
        np.testing.assert_array_equal(snap.snapshot_id,np.arange(1,len(snap)+1))
        value = float(np.quantile(snap.inr_after_db,.8,method='inverted_cdf'))
        np.testing.assert_allclose(value,r['inr20_db'],atol=1e-12)
        assert stat0 == (snap_path.stat().st_size,snap_path.stat().st_mtime_ns)
        d5, deff = 10*np.log10(29/5), 10*np.log10(29/occupied)
        row = {k:r[k] for k in ['altitude_km','fs_height_m','lf_pct','mode','snapshots','partial','source']}
        row.update(technique='BASELINE' if r['mode']=='BASELINE' else ('HO' if r['mode'].startswith('HO') else 'PBO'),
                   pbo_distance_km=int(r['mode'][3:-2]) if r['mode'].startswith('PBO') else 0,
                   max_handovers=int(r['mode'][2:]) if r['mode'].startswith('HO') else 0,
                   fs_bandwidth_mhz=29, nominal_tx_bandwidth_mhz=5, occupied_tx_bandwidth_mhz=occupied,
                   reference_frequency_mhz=2155, sensitivity_limit_db=-6,
                   shift_nominal_5mhz_db=d5,shift_implemented_db=deff,
                   git_commit=commit,config_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest())
        for tag, shift in [('29mhz',0),('1mhz_hypothesis_5mhz',d5),('1mhz_implemented_4p5mhz',deff)]:
            row['inr20_'+tag+'_db'] = value+shift
            row['margin_'+tag+'_db'] = -6-value-shift
            row['inr_ci_low_'+tag+'_db'] = r['inr_ci_low_db']+shift
            row['inr_ci_high_'+tag+'_db'] = r['inr_ci_high_db']+shift
            row['margin_ci_low_'+tag+'_db'] = r['margin_ci_low_db']-shift
            row['margin_ci_high_'+tag+'_db'] = r['margin_ci_high_db']-shift
            row['exceedance_'+tag+'_pct'] = 100*np.mean(snap.inr_after_db+shift > -6)
        rows.append(row)
        audits.append(dict(source=str(folder),frequency_mhz=imt['frequency'],guard_band_ratio=imt['guard_band_ratio'],
                           rb_bandwidth_mhz=rb,resource_blocks=nrb,occupied_bandwidth_mhz=occupied,
                           adjacent_enabled=False,cochannel_enabled=True,k=1,
                           fs_noise_temperature_k=fs['noise_temperature'],
                           evaluation_mode=imt['topology']['mss_dc']['interference_aware_handover_v2']['evaluation_mode'],
                           scheduler_file_hash_matches_current=manifest.get('code_sha256',{}).get('sharc\\simulation.py') == hashlib.sha256((ROOT/'sharc/simulation.py').read_bytes()).hexdigest(),
                           source_metadata_unchanged=True))
    save_csv(DEST/'comparacao_inr_29mhz_1mhz.csv', rows)
    save_csv(DEST/'auditoria_configuracoes.csv', audits)
    recorded_bandwidth_samples(table)
    (DEST/'validacao.json').write_text(json.dumps(dict(configurations=len(rows),commits=commits,
        snapshots_total=sum(r['snapshots'] for r in rows), partial_included=sum(r['partial'] for r in rows),
        shift_5mhz_db=float(d5),shift_4p5mhz_db=float(deff)),indent=2),encoding='utf-8')
    print(json.dumps(dict(configurations=len(rows),shift_5mhz_db=d5,shift_4p5mhz_db=deff,commits=commits),indent=2))


if __name__ == '__main__':
    main()
