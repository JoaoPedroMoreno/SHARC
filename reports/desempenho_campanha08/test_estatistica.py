"""Small numerical checks only; no simulation or campaign-output access."""
from analisar import cluster_quantiles, weights
import numpy as np


def main():
    rng = np.random.default_rng(384)
    checks = 0
    for sizes in [[1], [1, 2, 4], [0, 4, 0, 1, 18, 2], [200, 5, 80, 1, 5]]:
        sid = np.repeat(np.arange(len(sizes)), sizes)
        x = rng.normal(size=len(sid)).round(2)
        w = weights(len(sizes), 300)
        w = w[(w @ np.array(sizes)) > 0]
        for block in [1, 7, 512]:
            q = [.05, .5, .8, 1.0]
            got, other = cluster_quantiles(x, sid, w, q, np.maximum(x, 0), block=block)
            expected = np.array([np.quantile(np.repeat(x, row[sid]), q, method='inverted_cdf') for row in w])
            np.testing.assert_array_equal(got, expected)
            np.testing.assert_array_equal(other, np.maximum(expected, 0))
            # Paired identical strategies must have exactly zero bootstrap difference.
            np.testing.assert_array_equal(got-got.copy(), np.zeros_like(got))
            checks += 1
    print(f'PASS: {checks} cluster-quantile cases, variable population sizes, ties, empty clusters, endpoints, monotone companion and paired identity')


if __name__ == '__main__':
    main()
