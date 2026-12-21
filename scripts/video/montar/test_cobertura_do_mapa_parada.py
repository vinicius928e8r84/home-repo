import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.conferir import parada
from scripts.video.montar import parado


def _P(entradas, ancora):
    arq = Path(tempfile.mkdtemp()) / "entradas.json"
    arq.write_text(json.dumps(entradas), encoding="utf-8")
    mapa = {"arquivo": "m.mp4", "entradas": str(arq), "ancoras": [ancora]}
    return SimpleNamespace(raiz=".", pd=SimpleNamespace(quadro=SimpleNamespace(fps=30)), cenas={1: {"mapa": mapa}},
                           trechos=[{"i": 0, "cena": 1, "inicio": 0.0, "fim": 999.0}], coberturas=[{"do_mapa": True, "els": []}], motions=[])


def _seg(f0, n):
    return {"cob": 0, "cena": 1, "k": 0, "f0": f0, "n": n, "t": 0.0}


class CoberturaDoMapaPronto(unittest.TestCase):
    def test_entradas_do_mapa_contam_como_peca_nova_para_a_regra_de_parada(self):
        P = _P([52.0, 56.0, 60.0, 64.0], [100.0, 120.0, 50.0, 1.0])
        self.assertEqual(sorted(parada.pecas_novas(P, _seg(3000, 480), {})), [2.0, 6.0, 10.0, 14.0])

    def test_mapa_parado_fora_da_ancora_nao_conta_mudanca_por_segundo(self):
        P = _P([], [100.0, 110.0, 50.0, 1.0])
        self.assertEqual(parado._mudancas(P, _seg(3600, 480)), [0.0])

    def test_mapa_andando_dentro_da_ancora_conta_uma_mudanca_por_segundo(self):
        P = _P([], [100.0, 110.0, 50.0, 1.0])
        self.assertEqual(parado._mudancas(P, _seg(3000, 300)), [float(i) for i in range(11)])


if __name__ == "__main__":
    unittest.main()
