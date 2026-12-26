import unittest
from pathlib import Path


class Prova(unittest.TestCase):
    def test_abre_o_crew(self):
        self.assertTrue((Path(__file__).parents[1] / "crew.py").read_text(encoding="utf-8"))
