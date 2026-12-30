"""Validate the complete figure collection and package only derived products."""
from collections import Counter
from datetime import datetime
import json
from pathlib import Path
import zipfile

from PIL import Image

from interference_postprocessing import CAMPAIGN, HO, MODES


def main():
    root = CAMPAIGN / 'plots'
    summary = root / 'interferencia_completa'
    geometry = root / 'handover_geometria'
    manifest = json.loads((summary / 'analysis_manifest.json').read_text())
    expected = {(a, h, lf, mode) for a in [340, 525] for h in [20, 40]
                for lf in [20, 50] for mode in MODES}
    metrics = {}
    for path in (summary / 'cache').glob('*.json'):
        data = json.loads(path.read_text())
        row = data['metrics']
        key = row['altitude_km'], row['fs_height_m'], row['lf_pct'], row['mode']
        assert key not in metrics, f'Duplicate metric {key}'
        assert data['signature']['resamples'] == row['bootstrap_resamples'] == 10000
        assert data['signature']['seed'] == row['bootstrap_seed'] == manifest['bootstrap_seed']
        assert row['margin_db'] == -6-row['inr20_db']
        assert row['margin_ci_low_db'] == -6-row['inr_ci_high_db']
        assert row['margin_ci_high_db'] == -6-row['inr_ci_low_db']
        assert row['inr_ci_low_db'] <= row['inr_ci_high_db']
        metrics[key] = row
    assert set(metrics) == expected, 'Incomplete scenario matrix'
    assert dict(Counter(r['classification'] for r in metrics.values())) == manifest['classifications']

    geometry_reports = []
    for a, h, lf, mode in sorted(expected):
        if mode not in [f'HO{x}' for x in HO]:
            continue
        stem = geometry / f'{a}km_FS{h}m_LF{lf}_{mode}_pre_pos'
        report = json.loads(stem.with_suffix('.json').read_text())
        assert report['with_links'] and report['snapshot_cap'] is None
        row = metrics[a, h, lf, mode]
        assert report['accepted'] == round(row['mean_accepted_changes'] * row['snapshots'])
        assert report['events'] == round(row['mean_examined_beams'] * row['snapshots'])
        for suffix in ['_angulos', '_ganho_posicao', '_aceitacao_angular']:
            assert stem.with_name(stem.name+suffix).with_suffix('.png').exists()
        geometry_reports.append(report)

    sections = [
        ('Margens de protecao com IC de 95%', sorted((summary/'varreduras').glob('margin_db_*.png'))),
        ('CCDFs de INR', sorted((summary/'ccdf').glob('*.png'))),
        ('INR20, excedencia e abrangencia do PBO', sorted(p for p in (summary/'varreduras').glob('*.png')
                                                      if not p.name.startswith('margin_db_'))),
        ('Operacao do handover', sorted((summary/'handover').glob('*.png'))),
        ('Angulos antes/depois das trocas', sorted(geometry.glob('*_pre_pos_angulos.png'))),
        ('Reducao de INR versus geometria', sorted(geometry.glob('*_pre_pos_ganho_posicao.png'))),
        ('Aceitacao por faixa angular', sorted(geometry.glob('*_pre_pos_aceitacao_angular.png'))),
    ]
    images = [p for _, paths in sections for p in paths]
    assert len(images) == len(set(images)) == 192
    for path in images:
        with Image.open(path) as im:
            assert im.width >= 2000 and im.height >= 1000
            im.verify()
        with Image.open(path) as im:
            low, high = im.convert('L').getextrema()
            assert low < high, f'Blank image {path}'
        with path.with_suffix('.pdf').open('rb') as stream:
            assert stream.read(5) == b'%PDF-'

    validation = dict(
        generated_at=datetime.now().astimezone().isoformat(),
        scenarios=len(metrics), snapshots=sum(r['snapshots'] for r in metrics.values()),
        pngs=len(images), pdfs=len(images), geometry_scenarios=len(geometry_reports),
        examined_decisions=sum(r['events'] for r in geometry_reports),
        accepted_changes=sum(r['accepted'] for r in geometry_reports),
        bootstrap_resamples=10000, bootstrap_seed=manifest['bootstrap_seed'],
        classifications=manifest['classifications'],
        partial_cases=[dict(altitude_km=r['altitude_km'], fs_height_m=r['fs_height_m'],
                            lf_pct=r['lf_pct'], mode=r['mode'], snapshots=r['snapshots'])
                       for r in metrics.values() if r['partial']],
        checks=['Complete 136-case matrix', 'Bootstrap settings and margin CI inversion',
                'All 48 HO cases: detailed event counts agree with snapshot summaries',
                '192 nonblank readable PNGs and matching PDF headers'],
        scope='Post-processing only. No simulations or raw outputs modified.',
    )
    validation_path = root / 'validacao_graficos_campanha07.json'
    validation_path.write_text(json.dumps(validation, indent=2), encoding='utf-8')

    lines = ['# Resultados da campanha 07', '',
             '192 figuras, cada uma em PNG (350 dpi) e PDF vetorial. 136 configuracoes.', '',
             '## Metodo estatistico', '',
             '- INR20: estatistica de ordem ceil(0.8*N)-1, sem interpolacao.',
             '- Bootstrap: 10.000 reamostragens de N snapshots com reposicao por configuracao.',
             '- Recalculo de INR20 em cada reamostragem; IC de 95% pelos percentis 2.5 e 97.5.',
             '- M20 = -6 - INR20; os limites do IC sao invertidos ao converter para margem.',
             '- Sombreados nas varreduras de INR20/M20: ICs pontuais, nao bandas simultaneas.',
             '- CCDFs, contagens e graficos angulares sao empiricos; nao possuem bandas bootstrap.',
             '- Comparacoes entre configuracoes sao marginais, sem pressupor pareamento.',
             '- Ganhos de HO antes/depois referem-se a mesma realizacao ou a mesma troca.',
             '- Os angulos sao exploratorios e nao estabelecem um limiar posicional universal.', '',
             '## Execucoes parciais', '',
             'Os quatro PBO de 340 km, FS40 m, LF20% foram incluidos com N real, sem completar dados:', '']
    for r in validation['partial_cases']:
        lines.append(f"- {r['mode']}: {r['snapshots']} snapshots.")
    lines += ['', 'Losangos vazados nas varreduras e indicacoes nas legendas CCDF identificam esses casos.', '',
              '## Tabelas', '']
    for path in sorted((summary/'tables').glob('*.csv')):
        lines.append(f'- [{path.stem}]({path.relative_to(root).as_posix()})')
    lines += ['', 'Os CSVs detalhados das decisoes ficam em handover_geometria; nao sao incluidos no ZIP,',
              'para evitar duplicar aproximadamente 2.3 GB de dados derivados.', '']
    for title, paths in sections:
        lines += [f'## {title} ({len(paths)})', '']
        for path in paths:
            relative = path.relative_to(root).as_posix()
            pdf = path.with_suffix('.pdf').relative_to(root).as_posix()
            lines.append(f'- {path.stem}: [PNG]({relative}) | [PDF]({pdf})')
        lines.append('')
    index = root / 'INDICE_GRAFICOS_CAMPANHA07.md'
    index.write_text('\n'.join(lines), encoding='utf-8')

    archive = root / 'graficos_campanha07.zip'
    files = images + [p.with_suffix('.pdf') for p in images]
    files += list((summary/'tables').glob('*.csv'))
    files += list((summary/'cache').glob('*.json')) + list(geometry.glob('*_pre_pos.json'))
    files += [summary/'analysis_manifest.json', index, validation_path]
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as out:
        for path in files:
            out.write(path, path.relative_to(root))
    with zipfile.ZipFile(archive) as check:
        assert check.testzip() is None
    print(json.dumps(validation, indent=2))
    print(f'Package: {archive} ({archive.stat().st_size/1024**2:.1f} MiB)')


if __name__ == '__main__':
    main()
