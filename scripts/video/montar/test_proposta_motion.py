import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy

FRASES = (("Every file costs attention.", 2.0), ("An agent pays for each one.", 12.0), ("So depth saves real money.", 22.0))


def _palavras():
    return [{"w": w, "s": t + i * 0.4, "e": t + i * 0.4 + 0.3} for frase, t in FRASES for i, w in enumerate(frase.split())]


def _P(pasta):
    from scripts.video.montar import padrao
    telas = {"mapa": {"zoom": "dono"}, "camera": {"zoom": "quadro"}}
    ws = _palavras()
    return SimpleNamespace(pd=padrao.carregar(), telas=telas, trechos=[{"i": 0, "cena": 1, "tela": "mapa"}], motions=[], coberturas=[], trab=Path(pasta), palavras_do=lambda t: ws)


def _seg(dur):
    return {"k": 0, "t": 0.0, "n": int(dur * 30), "f0": 0, "cena": 1, "tela": "mapa"}


def _regra(P, segs):
    from scripts.video.montar import pecas
    with mock.patch.object(pecas, "revelacoes", return_value={}), mock.patch.object(pecas, "plano", return_value=(segs, None)):
        return pecas.regra_pecas(P)


@exige_numpy
class PropostaParaOBuraco(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def test_mutante_o_buraco_traz_uma_etiqueta_por_frase_dita_nele(self):
        P = _P(self.tmp.name)
        viol, linhas = _regra(P, [_seg(30)])
        self.assertEqual(len(viol), 1)
        texto = "\n".join(linhas)
        for frase, _ in FRASES:
            self.assertIn(frase, texto)
        motions = json.loads((Path(self.tmp.name) / "motions-propostos.json").read_text(encoding="utf-8"))
        els = motions[0]["elementos"]
        self.assertEqual([e["na"] for e in els], ["Every file costs", "An agent pays", "So depth saves"])
        self.assertEqual([e["texto"] for e in els], ["Every file costs attention", "An agent pays for each one", "So depth saves real money"])
        self.assertEqual((motions[0]["cena"], len({e["y"] for e in els})), (1, 3))

    def test_a_proposta_passa_no_resolvedor_de_deixas(self):
        from scripts.video.montar import tempo
        P = _P(self.tmp.name)
        _regra(P, [_seg(30)])
        motions = json.loads((Path(self.tmp.name) / "motions-propostos.json").read_text(encoding="utf-8"))
        pal = tempo.palavras_em(P, [_seg(30)])
        for e in motions[0]["elementos"]:
            self.assertIsNotNone(tempo.deixa(pal, 1, e["na"]))

    def test_mutante_sem_buraco_nao_propoe_nada(self):
        viol, linhas = _regra(_P(self.tmp.name), [_seg(8)])
        self.assertEqual(viol, [])
        self.assertFalse((Path(self.tmp.name) / "motions-propostos.json").exists())
        self.assertFalse(any("Proposta" in x for x in linhas))

    def test_buraco_no_meio_so_traz_as_frases_dele(self):
        from scripts.video.montar.proposta_motion import frases_do_buraco
        P = _P(self.tmp.name)
        achadas = frases_do_buraco(P, [_seg(30)], 1, (11.0, 21.0))
        self.assertEqual([" ".join(w["w"] for w in f) for f in achadas], ["An agent pays for each one."])


if __name__ == "__main__":
    unittest.main()
