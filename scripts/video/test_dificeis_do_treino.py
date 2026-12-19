import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

if not importlib.util.find_spec("PIL"):
    raise unittest.SkipTest("sem PIL, o treino não é montado")

from scripts.video import dificeis_do_treino
from scripts.video.prototipo_treino import preparar
from scripts.video.test_prototipo_kit import tentativa

OUVIDO = "Say it with a clear k. Heard as colors 14 of 14 times on Dec 16."


def pasta_do_treino(raiz: Path) -> Path:
    registro = [tentativa("c12-p1-f1", [("seam", "trocada", "scene"), ("down", "trocada" if n == 0 else "clara", "on")]) for n in range(5)]
    (raiz / "tentativas.jsonl").write_text("\n".join(json.dumps(t) for t in registro) + "\n", "utf-8")
    dicas = {"cenas": [{"pontos": [{"dicas": [{"word": "callers", "respell": "KAW-lerz", "tip": OUVIDO}, {"word": "repo", "respell": "REE-poh", "tip": "long ee"}]}]}]}
    (raiz / "dados.json").write_text(json.dumps(dicas), "utf-8")
    return raiz


class DificeisDoTreino(unittest.TestCase):
    def test_so_entra_a_palavra_que_o_dono_erra_de_verdade(self):
        with tempfile.TemporaryDirectory() as nome:
            formas = dificeis_do_treino.formas(pasta_do_treino(Path(nome)))
        self.assertEqual(formas, frozenset({"callers", "seam"}))

    def test_a_pagina_antiga_tambem_so_leva_dica_de_palavra_dificil(self):
        mapa = [{"cena": 11, "pontos": [{"en": {"say": [{"word": "callers", "respell": "KAW-lerz", "ipa": "", "tip": OUVIDO}, {"word": "repo", "respell": "REE-poh", "ipa": "", "tip": "long ee"}]}}]}]
        achadas = preparar.dicas_por_ponto(mapa, frozenset({"callers"}))
        self.assertEqual([d["word"] for d in achadas["c11-p1"]], ["callers"])


if __name__ == "__main__":
    unittest.main()
