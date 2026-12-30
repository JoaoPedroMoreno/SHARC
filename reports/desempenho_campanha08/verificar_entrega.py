"""Validate derived artifacts and unchanged raw-source metadata."""
from analisar import OUT, fingerprint
import json
from pathlib import Path
import numpy as np
import pandas as pd
from PIL import Image, ImageOps, ImageDraw


def main():
    m = pd.read_csv(OUT/'metricas.csv')
    assert len(m) == 92 and m.complete.all() and (m.snapshots == 1000).all()
    assert m.paired_ids_and_population_verified.all()
    assert not m.duplicated(['altitude_km','fs_height_m','lf_pct','mode']).any()
    assert (m.p5_se_bps_hz <= m.median_se_bps_hz).all()
    for metric in ['p5_sinr_db','p5_snr_db','p5_se_bps_hz','median_se_bps_hz','outage_pct']:
        for prefix in ['', 'delta_']:
            col = prefix+metric
            assert np.isfinite(m[[col, col+'_low', col+'_high']]).all().all()
            assert (m[col+'_low'] <= m[col+'_high']).all()
    base = m[m['mode']=='BASELINE']
    assert (base.filter(regex='^delta_') == 0).all().all()
    effects = pd.read_csv(OUT/'impactos.csv')
    sizes = effects.groupby(['altitude_km','fs_height_m','lf_pct','mode','metric']).records.sum()
    for key,n in sizes.items():
        a,h,lf,mode,metric = key
        r = m[(m.altitude_km==a)&(m.fs_height_m==h)&(m.lf_pct==lf)&(m['mode']==mode)].iloc[0]
        assert n == r.cohort_records
    for p in (OUT/'cache').glob('*.json'):
        d=json.loads(p.read_text(encoding='utf-8'))
        assert d['fingerprint'] == fingerprint(Path(d['row']['source']))
        assert d['baseline_fingerprint'] == fingerprint(Path(d['row']['baseline_source']))
    png = sorted((OUT/'pngs').glob('*.png'))
    csv = sorted((OUT/'pngs/csvs').glob('*.csv'))
    assert {p.stem for p in png} == {p.stem for p in csv}
    assert len(png) == 29, len(png)
    sheets=[]
    for offset in range(0,len(png),6):
        sheet=Image.new('RGB',(1500,1500),'white')
        draw=ImageDraw.Draw(sheet)
        for idx,p in enumerate(png[offset:offset+6]):
            with Image.open(p) as img:
                assert img.width >= 3000 and img.height >= 1500
                small=ImageOps.contain(img.convert('RGB'),(730,460))
                assert np.std(np.asarray(small)) > 10
                x,y=(idx%2)*750,(idx//2)*500
                sheet.paste(small,(x,y+30))
                draw.text((x+8,y+5),p.stem,fill='black')
        path=OUT/f'contato_{offset//6+1}.png'
        sheet.save(path)
        sheets.append(str(path))
    c = pd.read_csv(OUT/'compromisso.csv')
    result=dict(configurations=92, pngs=len(png), matching_csvs=len(csv),
                snapshots_per_configuration=1000, bootstrap_replicates=10000,
                source_metadata_unchanged=True, paired_cohorts_verified=True,
                tradeoff_included_points=int(c.tradeoff_valid.sum()),
                tradeoff_complete_points=int((c.tradeoff_valid & ~c.margin_partial).sum()),
                tradeoff_included_partial_points=int((c.tradeoff_valid & c.margin_partial).sum()),
                tradeoff_omitted_points=int((~c.tradeoff_valid).sum()),
                cohort_service_lost_records=int(m.cohort_service_lost.sum()),
                max_outage_pct=float(m.outage_pct.max()), max_outage_upper_ci_pct=float(m.outage_pct_high.max()),
                numerical_checks='PASS', contact_sheets=sheets)
    (OUT/'validacao.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result,indent=2))


if __name__=='__main__':
    main()
