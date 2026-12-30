"""Read existing HO30 records, validate accounting, and export derived evidence."""
import sys
from pathlib import Path
import json
import hashlib
import math
import time
from collections import Counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'tmp/tcc07_plot_deps'))
import numpy as np
import pandas as pd
from isal.igzip import open as gzopen

RAW = Path(r'D:\SHARC_outputs\07_TCC2_DC_MSS_to_FS')
OUT = Path(__file__).resolve().parent


def read(folder, name, **kwargs):
    with gzopen(folder / name, 'rt') as f:
        return pd.read_csv(f, **kwargs)


def stats(x):
    x = np.asarray(x, float)
    if not len(x):
        return {'n': 0}
    return dict(n=len(x), mean=float(x.mean()), min=float(x.min()),
                **{f'p{q:02}': float(np.quantile(x, q / 100)) for q in [5,25,50,75,95]},
                max=float(x.max()))


def q80(x):
    return float(np.sort(np.asarray(x))[math.ceil(.8 * len(x)) - 1])


def folder_for(alt, mode):
    found = list(RAW.glob(f'*{alt}km_FS20m_LF50_Azi90_{mode}_*'))
    assert len(found) == 1, found
    return found[0]


def main(alt):
    started = time.monotonic()
    folder = folder_for(alt, 'HO30')
    sources = [folder / name for name in ['tcc2_snapshots.csv.gz', 'tcc2_events.csv.gz',
               'tcc2_steps.csv.gz', 'tcc2_candidates.csv.gz', 'tcc2_manifest.json',
               'tcc2_executed_config.yaml']]
    source_stats = {str(p): {'bytes': p.stat().st_size, 'mtime_ns': p.stat().st_mtime_ns} for p in sources}
    snap = read(folder, 'tcc2_snapshots.csv.gz').set_index('snapshot_id')
    baseline = read(folder_for(alt, 'BASELINE'), 'tcc2_snapshots.csv.gz').set_index('snapshot_id')
    ho5 = read(folder_for(alt, 'HO5'), 'tcc2_snapshots.csv.gz').set_index('snapshot_id')
    assert len(snap) == len(baseline) == len(ho5) == 10000
    for other in [baseline, ho5]:
        for key in ['secondary_seed', 'realization_sha256', 'baseline_links_sha256']:
            np.testing.assert_array_equal(snap[key], other[key])
        np.testing.assert_allclose(snap.inr_before_db, other.inr_before_db, atol=1e-10, rtol=0)
    np.testing.assert_allclose(snap.inr_before_db, baseline.inr_after_db, atol=1e-10, rtol=0)
    events = read(folder, 'tcc2_events.csv.gz')
    steps = read(folder, 'tcc2_steps.csv.gz').set_index(['snapshot_id', 'step'])
    print('LOADED', alt, len(events), 'events', len(steps), 'steps', flush=True)
    assert not events.duplicated(['snapshot_id', 'beam_row_idx']).any()
    assert not events.duplicated(['snapshot_id', 'cell_id']).any()
    accepted = events.loc[events.accepted].copy()
    counts = accepted.groupby('snapshot_id').size().reindex(snap.index, fill_value=0)
    np.testing.assert_array_equal(counts, snap.accepted_changes)
    initial_steps = steps.xs(0, level='step').reindex(snap.index)
    final_steps = steps.loc[list(zip(snap.index, snap.accepted_changes))].copy()
    final_steps.index = snap.index
    np.testing.assert_allclose(initial_steps.inr_db, snap.inr_before_db, atol=1e-10, rtol=0)
    np.testing.assert_allclose(final_steps.inr_db, snap.inr_after_db, atol=1e-10, rtol=0)
    snap['aggregate_before_mw'] = initial_steps.iagg_mw
    snap['aggregate_after_mw'] = final_steps.iagg_mw
    snap['reduction_db'] = snap.inr_before_db - snap.inr_after_db
    snap['reduction_pct'] = 100 * (1 - snap.aggregate_after_mw / snap.aggregate_before_mw)
    snap['critical_before'] = snap.inr_before_db > -6
    snap['recovered'] = snap.critical_before & snap.inr_after_db.le(-6)
    assert snap.loc[~snap.critical_before, 'accepted_changes'].eq(0).all()
    assert snap.reduction_db.min() >= -1e-10
    assert snap.loc[snap.accepted_changes.eq(0), 'reduction_db'].abs().max() < 1e-10
    ranks = {(sid, beam): rank for sid, value in snap.initial_top_k.items()
             for rank, beam in enumerate(json.loads(value), 1)}
    events['initial_rank'] = [ranks[sid, beam] for sid, beam in zip(events.snapshot_id, events.beam_row_idx)]
    accepted['initial_rank'] = events.loc[events.accepted, 'initial_rank']
    accepted['individual_reduction_mw'] = accepted.current_i_linear_mw - accepted.selected_i_linear_mw
    accepted['individual_reduction_db'] = 10 * np.log10(accepted.current_i_linear_mw / accepted.selected_i_linear_mw)
    accepted['individual_reduction_pct'] = 100 * (1 - accepted.selected_i_linear_mw / accepted.current_i_linear_mw)
    accepted['before_dbm'] = 10 * np.log10(accepted.current_i_linear_mw)
    accepted['after_dbm'] = 10 * np.log10(accepted.selected_i_linear_mw)
    accepted['aggregate_reduction_db'] = accepted.inr_before_db - accepted.inr_after_db
    accepted['fraction_before_pct'] = 100 * accepted.current_i_linear_mw / accepted.aggregate_before_mw
    predicted = accepted.aggregate_before_mw - accepted.current_i_linear_mw + accepted.selected_i_linear_mw
    accounting_error = float(np.max(np.abs(10 * np.log10(predicted / accepted.aggregate_after_mw))))
    accepted['aggregate_vs_single_replacement_db'] = 10 * np.log10(predicted / accepted.aggregate_after_mw)
    accepted['other_links_net_reduction_mw'] = accepted.aggregate_before_mw - accepted.aggregate_after_mw - accepted.individual_reduction_mw
    np.testing.assert_allclose(accepted.individual_reduction_db, accepted.predicted_reduction_db, atol=1e-10, rtol=0)
    removed = accepted.groupby('snapshot_id').individual_reduction_mw.sum().reindex(snap.index, fill_value=0)
    snap['selected_links_removed_mw'] = removed
    snap['other_links_net_reduction_mw'] = snap.aggregate_before_mw - snap.aggregate_after_mw - removed
    actual_removed = (accepted.aggregate_before_mw-accepted.aggregate_after_mw).groupby(accepted.snapshot_id).sum().reindex(snap.index,fill_value=0)
    np.testing.assert_allclose(snap.aggregate_before_mw-actual_removed,snap.aggregate_after_mw,rtol=1e-10,atol=0)
    accepted_steps=steps.loc[list(zip(accepted.snapshot_id,accepted.accepted_count))]
    np.testing.assert_allclose(accepted_steps.inr_db,accepted.inr_after_db,atol=1e-9,rtol=0)
    np.testing.assert_allclose(accepted_steps.iagg_mw,accepted.aggregate_after_mw,atol=0,rtol=1e-10)
    crit = snap.loc[snap.critical_before].copy()
    assert set(events.snapshot_id).issubset(set(crit.index))
    before_q, after_q = q80(snap.inr_before_db), q80(snap.inr_after_db)
    result = dict(altitude_km=alt, source=str(folder), n=len(snap),
                  critical_before=len(crit), critical_with_change=int(crit.accepted_changes.gt(0).sum()),
                  critical_without_change=int(crit.accepted_changes.eq(0).sum()),
                  recovered=int(snap.recovered.sum()), critical_after=int(snap.inr_after_db.gt(-6).sum()),
                  inr20_before_db=before_q, inr20_after_db=after_q, inr20_reduction_db=before_q-after_q,
                  margin_before_db=-6-before_q, margin_after_db=-6-after_q,
                  count_changes_distribution={str(k): int(v) for k,v in crit.accepted_changes.value_counts().sort_index().items()},
                  changes_all_critical=stats(crit.accepted_changes), changes_with_change=stats(crit.loc[crit.accepted_changes.gt(0), 'accepted_changes']),
                  stops_critical=crit.stop_reason.value_counts().to_dict(),
                  events_total=len(events), accepted_total=len(accepted), event_reasons=events.reason.value_counts().to_dict(),
                  aggregate_reduction_all_critical=stats(crit.reduction_db),
                  aggregate_reduction_with_change=stats(crit.loc[crit.accepted_changes.gt(0), 'reduction_db']),
                  aggregate_reduction_without_change=stats(crit.loc[crit.accepted_changes.eq(0), 'reduction_db']),
                  aggregate_reduction_pct_with_change=stats(crit.loc[crit.accepted_changes.gt(0), 'reduction_pct']),
                  max_event_accounting_error_db=accounting_error,
                  single_replacement_residual_db=stats(accepted.aggregate_vs_single_replacement_db),
                  accumulated_other_links_reduction_pct_of_initial=stats(100*crit.other_links_net_reduction_mw/crit.aggregate_before_mw),
                  max_saved_prediction_error_db=float(snap.max_prediction_error_db.max()),
                  initial_pairing_verified=True)
    for col in ['current_i_linear_mw','selected_i_linear_mw','before_dbm','after_dbm',
                'individual_reduction_mw','individual_reduction_db','individual_reduction_pct',
                'aggregate_reduction_db','fraction_before_pct']:
        result['accepted_' + col] = stats(accepted[col])
    result['reduction_mass_ratio_pct'] = 100 * accepted.individual_reduction_mw.sum() / accepted.current_i_linear_mw.sum()
    result['top_ranks'] = {}
    for rank in [1,2,3]:
        subset = events.loc[events.initial_rank.eq(rank)]
        result['top_ranks'][str(rank)] = dict(examined=len(subset), unexamined=len(crit)-len(subset),
                                            reasons=subset.reason.value_counts().to_dict())
    top = accepted.loc[accepted.initial_rank.le(3)]
    result['accepted_top3_individual_reduction_db'] = stats(top.individual_reduction_db)
    result['critical_with_any_top3_accepted'] = int(top.snapshot_id.nunique())
    result['critical_with_top1_accepted'] = int(accepted.loc[accepted.initial_rank.eq(1), 'snapshot_id'].nunique())
    result['aggregate_top3_removed_fraction_pct'] = float(100 * top.individual_reduction_mw.sum() / accepted.individual_reduction_mw.sum())
    bands = []
    groups = [('-6_to_q80_minus_0.5', crit.inr_before_db < before_q-.5),
              ('q80_plus_minus_0.5', crit.inr_before_db.between(before_q-.5, before_q+.5)),
              ('above_q80_plus_0.5', crit.inr_before_db > before_q+.5)]
    for label, mask in groups:
        group = crit.loc[mask]
        bands.append(dict(band=label, n=len(group), changes_pct=100*group.accepted_changes.gt(0).mean(),
                          recovered=int(group.recovered.sum()), reduction=stats(group.reduction_db),
                          accepted_changes=stats(group.accepted_changes)))
    result['bands_by_initial_inr'] = bands
    result['quantiles'] = [dict(percentile=q, before=float(np.quantile(snap.inr_before_db,q/100,method='inverted_cdf')),
                               after=float(np.quantile(snap.inr_after_db,q/100,method='inverted_cdf')))
                           for q in [50,75,80,90,95,99]]
    result['exceedance_at_before_q80_after_pct'] = 100*float(snap.inr_after_db.gt(before_q).mean())
    for group_name, mask in [('initial_upper20', snap.inr_before_db.gt(before_q)),
                             ('final_upper20', snap.inr_after_db.gt(after_q))]:
        group=snap.loc[mask]
        result[group_name] = dict(n=len(group), without_change=int(group.accepted_changes.eq(0).sum()),
                                 reduction=stats(group.reduction_db))
    for mode in ['HO5','HO10','HO15','HO20','HO25']:
        other = ho5 if mode == 'HO5' else read(folder_for(alt,mode),'tcc2_snapshots.csv.gz').set_index('snapshot_id')
        np.testing.assert_allclose(snap.inr_before_db, other.inr_before_db, atol=1e-10, rtol=0)
        result.setdefault('by_limit', {})[mode] = dict(inr20_db=q80(other.inr_after_db),
            recovered=int((other.inr_before_db.gt(-6)&other.inr_after_db.le(-6)).sum()),
            additional_improved_by_ho30=int((other.inr_after_db-snap.inr_after_db > 1e-8).sum()))
    # Small initial-state table previously extracted losslessly from HO5 links.
    cached_path = ROOT / f'reports/top_contribuintes_campanha07/criticos_{alt}_20_50.csv'
    cache_meta = json.loads(cached_path.with_suffix('.json').read_text())
    assert hashlib.sha256(cached_path.read_bytes()).hexdigest() == cache_meta['sha256']
    for source, fingerprint in cache_meta['sources'].items():
        p=Path(source)
        assert p.stat().st_size == fingerprint['bytes'] and p.stat().st_mtime_ns == fingerprint['mtime_ns']
    concentration=pd.read_csv(cached_path).set_index('snapshot_id').reindex(crit.index)
    np.testing.assert_allclose(concentration.inr_before_db, crit.inr_before_db, atol=1e-10, rtol=0)
    np.testing.assert_array_equal(concentration.secondary_seed, crit.secondary_seed)
    np.testing.assert_allclose(concentration.aggregate_mw, crit.aggregate_before_mw, atol=0, rtol=1e-10)
    crit['top1_initial_pct']=concentration.top1_pct
    crit['top3_initial_pct']=concentration.top1_3_pct
    crit['top3_accepted_count']=top.groupby('snapshot_id').size().reindex(crit.index,fill_value=0)
    crit['top3_removed_pct_of_initial_aggregate']=100*top.groupby('snapshot_id').individual_reduction_mw.sum().reindex(crit.index,fill_value=0)/crit.aggregate_before_mw
    result['top3_initial_pct']=stats(crit.top3_initial_pct)
    result['top3_removed_pct_of_initial_aggregate']=stats(crit.top3_removed_pct_of_initial_aggregate)
    result['top3_accepted_count_distribution']=crit.top3_accepted_count.value_counts().sort_index().to_dict()
    snap.to_csv(OUT/f'snapshots_{alt}.csv',encoding='utf-8-sig')
    crit.to_csv(OUT/f'criticos_{alt}.csv',encoding='utf-8-sig')
    accepted.to_csv(OUT/f'trocas_aceitas_{alt}.csv',index=False,encoding='utf-8-sig')
    events.to_csv(OUT/f'eventos_{alt}.csv',index=False,encoding='utf-8-sig')
    (OUT/f'resumo_{alt}.json').write_text(json.dumps(result,indent=2,default=int),encoding='utf-8')
    print('INITIAL', alt, json.dumps(result,default=int),flush=True)
    # Stream candidates without retaining geometric arrays for every satellite.
    counter=Counter(); by_beam=Counter(); total_by_beam=Counter(); selected={}
    targets={(r.snapshot_id,r.beam_row_idx,r.selected_satellite_idx):r.selected_i_linear_mw for r in accepted.itertuples()}
    usecols=['snapshot_id','beam_id','candidate_satellite','reason','i_link_mw']
    with gzopen(folder/'tcc2_candidates.csv.gz','rt') as f:
        for chunk_idx,chunk in enumerate(pd.read_csv(f,usecols=usecols,chunksize=100000)):
            counter.update(chunk.reason.value_counts().to_dict())
            total_by_beam.update(chunk.groupby(['snapshot_id','beam_id']).size().to_dict())
            good=chunk.loc[chunk.reason.eq('EVALUATED')]
            by_beam.update(good.groupby(['snapshot_id','beam_id']).size().to_dict())
            for r in good.itertuples():
                key=(r.snapshot_id,r.beam_id,r.candidate_satellite)
                if key in targets:
                    assert key not in selected
                    assert abs(10*np.log10(r.i_link_mw/targets[key]))<1e-7
                    selected[key]=True
            if chunk_idx%10==0:print('CANDIDATES',alt,(chunk_idx+1)*100000,flush=True)
    assert len(selected)==len(targets)
    assert sum(counter.values())==int(crit.candidate_satellites_considered.sum())
    assert counter['EVALUATED']==int(crit.evaluated_candidates.sum())
    noeval=[]
    for r in events.itertuples():
        k=(r.snapshot_id,r.beam_row_idx)
        noeval.append(by_beam[k]==0)
        if r.reason=='NO_ELIGIBLE_TARGET':assert by_beam[k]==0
    result['candidate_reasons']=dict(counter)
    result['events_without_evaluated_candidate']=sum(noeval)
    result['evaluated_candidates_per_examined_beam']=stats([by_beam[s,b] for s,b in zip(events.snapshot_id,events.beam_row_idx)])
    result['seconds']=time.monotonic()-started
    assert source_stats == {str(p):{'bytes':p.stat().st_size,'mtime_ns':p.stat().st_mtime_ns} for p in sources}
    result['sources']=source_stats
    result['validated_selected_candidates']=len(selected)
    (OUT/f'resumo_{alt}.json').write_text(json.dumps(result,indent=2,default=int),encoding='utf-8')
    print('DONE',alt,'candidate reasons',counter,'seconds',result['seconds'],flush=True)


def summarize():
    text = [
        'DIAGNOSTICO DO HO30 - CAMPANHA 07',
        'FS20 m, LF50%. Somente saidas existentes. Nenhuma simulacao executada.',
        '',
        'METODO',
        'Snapshot critico inicial: INR antes > -6 dB. Recuperado: INR final <= -6 dB.',
        'INR20%: observacao de ordem ceil(0.8*N), na amostra completa de 10000 snapshots.',
        'Reducao individual: i_antes-i_depois [mW] e 10*log10(i_antes/i_depois) [dB].',
        'Reducao agregada: INR_antes-INR_depois. Nao somar reducoes individuais em dB.',
        'P5/P25/P50/P75/P95 abaixo descrevem distribuicoes; nao sao intervalos de confianca.',
        'Quantis descritivos usam interpolacao linear; INR20% usa a estatistica de ordem acima.',
        'Potencias individuais posteriores sao as alternativas selecionadas registradas nos eventos,',
        'conferidas com candidatos. O erro salvo entre previsao e recalculo fisico foi zero.',
        'Medianas de potencias antes/depois sao marginais. Sua diferenca nao e a mediana da reducao pareada.',
        'Estados iniciais conferidos por IDs, seeds, hashes de realizacao e dos enlaces com baseline/HO5.',
        'Concentracao top3: extracao anterior dos links HO5 com SHA256 e arquivos-fonte validados,',
        'associada ao HO30 somente apos confirmar igualdade do estado inicial.',
        '',
    ]
    extras = {}
    paper = pd.read_csv(ROOT/'sharc/campaigns/07_TCC2_DC_MSS_to_FS/plots/sintese_artigo/margens_bootstrap.csv')
    for alt in [525,340]:
        r = json.loads((OUT/f'resumo_{alt}.json').read_text())
        assert 'validated_selected_candidates' in r
        s = pd.read_csv(OUT/f'snapshots_{alt}.csv').set_index('snapshot_id')
        c = pd.read_csv(OUT/f'criticos_{alt}.csv').set_index('snapshot_id')
        a = pd.read_csv(OUT/f'trocas_aceitas_{alt}.csv')
        e = pd.read_csv(OUT/f'eventos_{alt}.csv')
        final = pd.read_csv(Path(r['source'])/'system_inr.csv')['samples']
        np.testing.assert_allclose(final, s.inr_after_db, atol=1e-10, rtol=0)
        published = paper.loc[(paper.altitude_km==alt)&(paper.fs_height_m==20)&(paper.lf_pct==50)&(paper['mode']=='HO30')].iloc[0]
        assert abs(published.inr20_db-r['inr20_after_db'])<1e-10
        extra={'ranks':{}, 'groups':{}}
        for rank in [1,2,3]:
            selected=a.loc[a.initial_rank.eq(rank)]
            extra['ranks'][rank]={field:stats(selected[field]) for field in [
                'current_i_linear_mw','selected_i_linear_mw','before_dbm','after_dbm',
                'individual_reduction_db','individual_reduction_pct','aggregate_reduction_db','fraction_before_pct']}
        q=r['inr20_before_db']
        for label,g in [('all_critical',c),('near_q80',c.loc[c.inr_before_db.between(q-.5,q+.5)]),
                        ('above_q80_plus_0.5',c.loc[c.inr_before_db.gt(q+.5)])]:
            top=e.loc[e.initial_rank.eq(1)&e.snapshot_id.isin(g.index)]
            acc=a.loc[a.initial_rank.eq(1)&a.snapshot_id.isin(g.index)]
            extra['groups'][label]=dict(n=len(g),top1_initial_pct=stats(g.top1_initial_pct),
                top3_initial_pct=stats(g.top3_initial_pct),top1_reasons=top.reason.value_counts().to_dict(),
                accepted_top1_reduction_db=stats(acc.individual_reduction_db),
                aggregate_reduction_db=stats(g.reduction_db))
        initial_id=int(s.inr_before_db.sort_values().index[7999])
        final_id=int(s.inr_after_db.sort_values().index[7999])
        extra['q80_order_snapshots']=s.loc[[initial_id,final_id],['inr_before_db','inr_after_db','reduction_db','accepted_changes']].to_dict('index')
        extras[alt]=extra
        text += [f'CENARIO {alt} km',f'Fonte: {r["source"]}',
            f'Snapshots totais: {r["n"]}. Criticos iniciais: {r["critical_before"]}.',
            f'Criticos com troca: {r["critical_with_change"]}; sem troca: {r["critical_without_change"]}.',
            f'Trocas aceitas: {r["accepted_total"]}. Feixes examinados: {r["events_total"]}.',
            f'Recuperados: {r["recovered"]} ({100*r["recovered"]/r["critical_before"]:.4f}% dos criticos).',
            f'Excedencia inicial/final: {r["critical_before"]/100:.2f}% / {r["critical_after"]/100:.2f}%.',
            f'INR20% antes/depois: {r["inr20_before_db"]:.9f} / {r["inr20_after_db"]:.9f} dB.',
            f'Reducao INR20%: {r["inr20_reduction_db"]:.9f} dB.',
            f'Margem antes/depois: {r["margin_before_db"]:.9f} / {r["margin_after_db"]:.9f} dB.',
            '', 'Trocas por snapshot critico: quantidade : frequencia',
            '  '+', '.join(f'{k}: {v}' for k,v in r['count_changes_distribution'].items()),
            f'Resumo: {json.dumps(r["changes_all_critical"])}',
            f'Paradas: {json.dumps(r["stops_critical"])}',
            'SEARCH_EXHAUSTED significa esgotamento dos top30 iniciais, nao de todos os feixes ativos.',
            'ACCEPTED_LIMIT conta somente paradas por limite. Uma troca numero 30 pode tambem atingir protecao.',
            '', 'REDUCOES AGREGADAS NOS SNAPSHOTS CRITICOS [dB]',
            json.dumps(r['aggregate_reduction_all_critical']),
            f'Sem trocas: nenhum snapshot critico neste cenario.',
            f'Reducao relativa [%]: {json.dumps(r["aggregate_reduction_pct_with_change"])}',
            '', 'CONTRIBUICOES DOS FEIXES COM TROCAS ACEITAS',
        ]
        for field in ['current_i_linear_mw','selected_i_linear_mw','before_dbm','after_dbm',
                      'individual_reduction_mw','individual_reduction_db','individual_reduction_pct',
                      'fraction_before_pct','aggregate_reduction_db']:
            text.append(f'{field}: {json.dumps(r["accepted_"+field])}')
        text += ['', 'TOP1, TOP2 E TOP3 (POSICAO INICIAL)',
            f'Decisoes: {json.dumps(r["top_ranks"])}',
            f'Top3 concentracao inicial [%]: {json.dumps(r["top3_initial_pct"])}',
            'Reducoes dos top3 divididas pela interferencia agregada inicial [%]:',
            json.dumps(r['top3_removed_pct_of_initial_aggregate'])]
        for rank in [1,2,3]:
            text.append(f'Top{rank}, trocas aceitas: {json.dumps(extra["ranks"][rank])}')
        text += ['', 'CANDIDATOS E RECUSAS',
            f'Motivos nos eventos: {json.dumps(r["event_reasons"])}',
            f'Motivos nos registros de candidatos: {json.dumps(r["candidate_reasons"])}',
            'Os contadores acima se referem a avaliacoes, nao a satelites unicos.',
            f'Feixes examinados sem candidato avaliado: {r["events_without_evaluated_candidate"]}.',
            'BELOW_MIN_REDUCTION: melhor alternativa elegivel nao satisfaz reducao individual minima (0 dB).',
            'NO_AGGREGATE_REDUCTION: alternativa individual proposta nao reduz o agregado recalculado.',
            '', 'PERCENTIS DA DISTRIBUICAO COMPLETA DE INR [dB]',
            'Percentil | antes | depois | reducao']
        text += [f'{x["percentile"]} | {x["before"]:.9f} | {x["after"]:.9f} | {x["before"]-x["after"]:.9f}' for x in r['quantiles']]
        text += ['', 'RECORTE DESCRITIVO PERTO DA INR20% INICIAL (+/-0.5 dB)',
            f'Intervalo: [{q-.5:.9f}, {q+.5:.9f}] dB. Faixa escolhida apenas para descricao, nao um limiar otimizado.',
            json.dumps(extra['groups']['near_q80']),
            'Snapshots que ocupam a ordem 8000 antes e depois:',json.dumps(extra['q80_order_snapshots']),
            '', 'VARIACAO DO LIMITE HO',json.dumps(r['by_limit']),
            '', 'VALIDACAO',
            'system_inr.csv final coincide com tcc2_snapshots e com os passos finais.',
            'INR20% coincide com a tabela usada nos graficos do artigo.',
            f'Candidatos selecionados conferidos: {r["validated_selected_candidates"]}.',
            f'Erro maximo salvo previsao/recalculo: {r["max_saved_prediction_error_db"]} dB.',
            f'Diferenca maxima agregado recalculado versus substituir somente um termo: {r["max_event_accounting_error_db"]:.9g} dB/troca.',
            'Pequena variacao dos demais termos existe; a reducao agregada foi obtida dos registros recalculados.',
            'Nao atribuir esta diferenca automaticamente ao feixe selecionado.',
            'Variacao acumulada dos demais termos, em percentual do agregado inicial:',
            json.dumps(r['accumulated_other_links_reduction_pct_of_initial']),
            '', '='*72, '']
    text += [
        'INTERPRETACAO SUSTENTADA PELOS REGISTROS',
        '525 km: o maior feixe sozinho concentra uma mediana de 84.42% do agregado inicial critico.',
        'Concentracao top3 de 91.16% nao equivale a uma reducao disponivel de 91.16%.',
        'O HO preserva a transmissao e substitui sua contribuicao por outra, em vez de elimina-la.',
        'O top1 nao encontra melhora em 1579/3863 snapshots (40.87%). Nos aceitos, sua reducao',
        'individual mediana e 1.76 dB, muito menor que a mediana de 15.74 dB de todas as trocas.',
        'No entorno descritivo da INR20%, 154/295 top1 nao melhoram; entre os outros 141,',
        'a reducao individual mediana e 0.525 dB. A reducao agregada mediana neste entorno e 0.353 dB.',
        'A melhora da cauda superior e maior: P90 cai 1.75 dB, P95 cai 2.39 dB e P99 cai 2.55 dB.',
        'A diferenca de percentis nao e a media/mediana das reducoes pareadas. A ordem dos snapshots muda.',
        'Ha evidencias de limitacao pela reducao alcancavel do componente dominante nas alternativas',
        'avaliadas e pelo efeito local sobre o percentil. Ausencia total de elegiveis nao explica 525 km:',
        'todos os feixes examinados possuem ao menos um candidato fisicamente avaliado.',
        'O limite e a busca top30 encerram muitos snapshots, mas estes dados nao mostram o que',
        'aconteceria alem de 30 ou com restricoes diferentes. Nao afirmar que seriam irrelevantes.',
        '340 km: maior parcela de snapshots e recuperada, apesar do ganho de INR20% semelhante.',
        'A populacao critica e a distribuicao de concentracao sao diferentes entre as altitudes.',
        'As comparacoes sao descritivas das saidas existentes, nao uma decomposicao causal da geometria.',
        'Esta auditoria nao isola ganho TX, ganho RX, propagacao ou elevacao como causa unica.',
        'Nao foi realizado novo bootstrap, nem testada significancia de diferencas nesta auditoria.',
    ]
    (OUT/'detalhes_por_rank.json').write_text(json.dumps(extras,indent=2,default=int),encoding='utf-8')
    (OUT/'diagnostico_ho30.txt').write_text('\n'.join(text)+'\n',encoding='utf-8')
    print('SUPPLEMENT COMPLETE',OUT/'diagnostico_ho30.txt',flush=True)


if __name__=='__main__':
    if '--summarize-only' not in sys.argv:
        for altitude in [525,340]:
            main(altitude)
    summarize()
