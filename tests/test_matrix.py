"""S4/S5: sanity checks of a real run."""
from __future__ import annotations
import tempfile
import unittest
from pathlib import Path

from common.records import write_csv
from common.spec import load_config
from experiments.run_matrix import sanity


def rows(starts, c, s=20.0):
    """Synthetic run: request i starts its CPU stage at starts[i] and holds it s ms."""
    return [("m", c, 10, 1, i, t - 101, t - 100, t, t + s, t + s, t + s + 0.5, t) for i, t in enumerate(starts)]


class TestSanity(unittest.TestCase):
    def check(self, data):
        with tempfile.TemporaryDirectory() as d:
            write_csv(Path(d) / "x.csv", data)
            return sanity(Path(d) / "x.csv", load_config())

    def test_detects_overlap_and_disorder(self):
        """Anti-bugging: stamp disorder and more than c CPU stages at once are caught."""
        bad = rows([200, 205, 210], c=2)
        bad[0] = bad[0][:11] + (bad[0][11] + 5,)   # t_io_end (last column) after t_cpu_start
        out = self.check(bad)
        self.assertEqual((out["max_cpu_overlap"], out["disorder"]), (3, 1))


if __name__ == "__main__":
    unittest.main()
