"""Read-only post-processing checks; no SHARC simulation is started."""
import ast
import csv
import gzip
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'sharc/campaigns/07_TCC2_DC_MSS_to_FS/Scripts'))
from interference_postprocessing import bootstrap_inr20_ci, empirical_q80
import interference_postprocessing as pp
from plot_handover_geometry import LINK_FIELDS, attach_links, selected_link_rows
from plot_paper_results import binomial_ci, summarize_initial
from sharc.support.tcc2_detailed_records import DeltaWriter, read_detailed_rows


class PostprocessingTests(unittest.TestCase):
    def test_initial_geometry_uses_active_links_and_linear_sum(self):
        fields = ['active', 'i_link_mw', 'rx_offaxis_deg', 'tx_offaxis_deg',
                  'rx_gain_dbi', 'tx_gain_dbi', 'service_elevation_deg']
        rows = [['False', '0', '0.01', 'nan', 'nan', 'nan', 'nan'],
                ['True', '1e-10', '20', '3', '-4', '30', '50'],
                ['True', '3e-10', '40', '8', '-10', '25', '60']]
        noise = -95.
        inr = 10*np.log10(4e-10) - noise
        result = summarize_initial(rows, fields, dict(snapshot_id='1', secondary_seed='12'),
                                   dict(inr_before_db=str(inr)), noise)
        self.assertEqual(result['min_rx_active_deg'], 20.)
        self.assertEqual(result['top1_rx_offaxis_deg'], 40.)
        self.assertAlmostEqual(result['top1_fraction'], .75)
        self.assertEqual(result['active_beams'], 2)
        self.assertLess(result['reconstructed_inr_error_db'], 1e-12)
        with self.assertRaises(ValueError):
            summarize_initial(rows, fields, dict(snapshot_id='1', secondary_seed='12'),
                              dict(inr_before_db=str(inr + .1)), noise)

    def test_binomial_interval_endpoints(self):
        lo, hi = binomial_ci(0, 100)
        self.assertEqual(lo, 0.)
        self.assertAlmostEqual(hi, 1 - .025**.01)
        lo, hi = binomial_ci(100, 100)
        self.assertEqual(hi, 1.)
        self.assertAlmostEqual(lo, .025**.01)
        lo, hi = binomial_ci(50, 100)
        self.assertLess(lo, .5)
        self.assertGreater(hi, .5)

    def test_bootstrap_matches_previous_method(self):
        path = ROOT / 'sharc/campaigns/02_DC_MSS_to_FS 2/Script/bootstrap_inr20_confidence.py'
        tree = ast.parse(path.read_text(encoding='utf-8-sig'))
        function = next(node for node in tree.body if isinstance(node, ast.FunctionDef)
                        and node.name == 'bootstrap_inr20_ci')
        scope = dict(np=np, math=math, EXCEEDANCE_PROBABILITY=.2,
                     inr_at_exceedance_probability=lambda x, p: empirical_q80(x))
        exec(compile(ast.Module(body=[function], type_ignores=[]), str(path), 'exec'), scope)
        for n in [1, 17, 9765, 10000]:
            x = np.random.default_rng(n).normal(-6, 3, n)
            args = dict(n_bootstrap=503, chunk_size=250)
            previous = scope['bootstrap_inr20_ci'](x, rng=np.random.default_rng(42), **args)
            current = bootstrap_inr20_ci(x, rng=np.random.default_rng(42), **args)
            self.assertEqual(previous, current)
            self.assertEqual(empirical_q80(x), np.sort(x)[math.ceil(.8*n)-1])

    def test_selected_decoder_matches_full_decoder(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            writer = DeltaWriter(folder / 'tcc2_links.delta.jsonl.gz')
            for sid in [1, 2, 3, 4]:
                for step in range(4):
                    writer.write([dict(snapshot_id=sid, secondary_seed=100+sid, step=step,
                                       beam_id=beam, cell_id=beam+20,
                                       satellite_id=step if beam == 7 else beam,
                                       gain=step*.5 if beam == 7 else -2)
                                  for beam in [9, 7, 3]])
            targets = {(1, 0, 7), (1, 2, 7), (1, 3, 9), (2, 0, 3), (2, 3, 7), (4, 1, 7)}
            expected = {(int(r['snapshot_id']), int(r['step']), int(r['beam_id'])): r
                        for r in read_detailed_rows(folder, 'links')}
            actual = {(int(r['snapshot_id']), int(r['step']), int(r['beam_id'])): r
                      for r in selected_link_rows(folder, targets, None)}
            self.assertEqual(actual, {key: expected[key] for key in targets})
            self.assertEqual(len(list(selected_link_rows(folder, targets, 1))), 3)

    def test_quantile_and_classification(self):
        self.assertEqual(pp.empirical_q80(np.arange(10)), 7)
        self.assertEqual(pp.bootstrap_inr20_ci(np.full(20, -6.), n_bootstrap=20,
                                              rng=np.random.default_rng(4)), (-6., -6., -6.))
        self.assertEqual(pp.classify(0, .2), 'compliant')
        self.assertEqual(pp.classify(-.2, 0), 'borderline')
        self.assertEqual(pp.classify(-.2, -.01), 'non-compliant')
        with self.assertRaises(ValueError):
            pp.empirical_q80([1, np.nan])

    def test_sustained_nonmonotonic(self):
        self.assertEqual(pp.sustained([(0, -1), (10, .2), (20, -.1), (30, .3), (40, .1)]), 30)
        self.assertIsNone(pp.sustained([(0, 1), (10, -1)]))

    def test_matrix_names(self):
        self.assertEqual(len(pp.MODES)*2*2*2, 136)
        for mode in pp.MODES:
            self.assertIsNotNone(pp.PATTERN.fullmatch(
                f'output_tcc2_SA_noPY_340km_FS20m_LF20_Azi90_{mode}_2026-11-16_01'))

    def test_partial_and_duplicate_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            manifest = dict(completed_snapshots=2, snapshots=10000, complete=False, secondary_seeds=[11, 22])
            (folder/'tcc2_manifest.json').write_text(json.dumps(manifest))
            rows = [dict(snapshot_id=i, secondary_seed=seed, stop_reason='DISABLED',
                         **{f: 0 for f in pp.FIELDS}) for i, seed in [(1, 11), (2, 22)]]

            def write():
                with gzip.open(folder/'tcc2_snapshots.csv.gz', 'wt', newline='') as stream:
                    writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
                    writer.writeheader()
                    writer.writerows(rows)

            write()
            case = pp.load_case((340, 20, 20, 'BASELINE'), folder)
            self.assertTrue(case.partial)
            self.assertEqual(case.n, 2)
            rows[1]['snapshot_id'] = 1
            write()
            with self.assertRaises(ValueError):
                pp.load_case((340, 20, 20, 'BASELINE'), folder)

    def test_exact_before_after_link_steps(self):
        event = dict(accepted='True', accepted_count='2', current_satellite_idx='7',
                     selected_satellite_idx='8', cell_id='42')
        events = {(1, 3): event}
        rows = [dict(snapshot_id=1, beam_id=3, step=step, satellite_id=sat, cell_id=42,
                     **{f: float(step) for f in LINK_FIELDS}) for step, sat in [(0, 7), (1, 7), (2, 8)]]
        with patch('plot_handover_geometry.read_detailed_rows', return_value=iter(rows)):
            attach_links(Path('.'), events, None)
        self.assertEqual(event['before_rx_offaxis_deg'], 1)
        self.assertEqual(event['after_rx_offaxis_deg'], 2)


if __name__ == '__main__':
    unittest.main()
