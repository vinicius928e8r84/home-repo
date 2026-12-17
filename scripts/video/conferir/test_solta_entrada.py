import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video import test_soltas
    from scripts.video.conferir import solta, solta_parte

ROTEIRO = {"cenas": {"1": {"falas": [{"titulo": "a", "texto": "The factory keeps working while you sleep. Brakes matter more than prompts in the pipeline."}]}}}
DECISAO = {"fonte": "grav_1", "texto": "Potato Lauren Tan", "de": 1.0, "ate": 4.0, "decisao": "fica", "quem": "dono", "motivo": "a pergunta é dele"}
FRASE = "The factory keeps working while you sleep."
LONGA = "apple river mountain candle window garden pencil bridge ocean forest silver thunder velvet harbor lantern meadow copper falcon marble orchid"


def ouvidas(texto, inicio=10.0):
    return [{"inicio": inicio + i * 0.5, "palavra": p} for i, p in enumerate(texto.split())]


def parte_em(raiz):
    gravacoes = Path(raiz) / "g"
    gravacoes.mkdir()
    for nome in ("grav_1", "grav_2"):
        (gravacoes / f"{nome}.mp4").write_bytes(b"")
    pasta = Path(raiz) / "trabalho" / "fontes" / "grav_1"
    pasta.mkdir(parents=True)
    brutas = test_soltas.fala(FRASE, 0.0) + test_soltas.fala("Two words", 10.0) + test_soltas.fala("Eat some pineapple pizza", 20.0)
    (pasta / "palavras.json").write_text(json.dumps(brutas), encoding="utf-8")
    (Path(raiz) / "roteiro.json").write_text(json.dumps(ROTEIRO), encoding="utf-8")
    return SimpleNamespace(raiz=raiz, cenas={1: {}}, cfg={"roteiro": "roteiro.json", "gravacoes": [str(gravacoes / "*.mp4")]}), brutas


def soltas_de(*trechos):
    return test_soltas.listar(*trechos)


@exige_numpy
class EntradaDaTrava(unittest.TestCase):
    def test_a_parte_lida_do_disco_sem_mock_lista_so_a_fala_solta_longa(self):
        with tempfile.TemporaryDirectory() as raiz:
            parte, brutas = parte_em(raiz)
            self.assertEqual(["grav_1"], list(solta_parte.gravacoes(parte)))
            achadas = solta_parte.soltas_da_parte(parte)
            self.assertEqual(["Eat some pineapple pizza"], [a["texto"] for a in achadas])
            self.assertEqual(["grav_1"], [a["fonte"] for a in achadas])
            c = SimpleNamespace(parte=parte, lembrar=lambda _, f: f())
            self.assertEqual({"grav_1": brutas}, solta_parte.palavras_das_fontes(c))

    def test_campo_vazio_e_dito_como_falta(self):
        achados = solta.defeitos_da_decisao({**DECISAO, "motivo": ""})
        self.assertEqual(1, len(achados))
        self.assertIn("falta motivo", achados[0])

    def test_palavra_no_limite_da_lista_de_cortes(self):
        palavra = {"s": 0.5, "e": 1.5}
        self.assertTrue(solta.no_trecho(palavra, [{"fonte": "g", "inicio": 1.0, "fim": 2.0}], "g"))
        self.assertTrue(solta.no_trecho(palavra, [{"fonte": "g", "inicio": 0.0, "fim": 1.0}], "g"))
        larga = {"s": 0.0, "e": 2.0}
        self.assertTrue(solta.no_trecho(larga, [{"fonte": "g", "inicio": 0.0, "fim": 1.5}], "g"))
        self.assertFalse(solta.no_trecho(larga, [{"fonte": "g", "inicio": 1.5, "fim": 3.0}], "g"))

    def test_fala_que_fica_no_limite_do_video(self):
        meia = {**DECISAO, "texto": "casa casa luz"}
        self.assertEqual([], solta.fica_fora_do_video([(meia, ouvidas("casa nada"))], 0.5))
        self.assertEqual(1, len(solta.fica_fora_do_video([(meia, ouvidas("casa nada"))], 0.6)))
        longa = {**DECISAO, "texto": LONGA}
        self.assertEqual([], solta.fica_fora_do_video([(longa, ouvidas(LONGA))], 0.5))

    def test_o_que_sobra_da_frase_do_roteiro(self):
        self.assertEqual([], soltas_de((FRASE + " and it is the of that", 0.0)))
        achadas = soltas_de(("the pineapple pizza banana factory keeps working while you sleep", 0.0))
        self.assertEqual([("the pineapple pizza banana", 0.0)], [(a["texto"], a["de"]) for a in achadas])

    def test_a_fala_solta_depois_de_outra_solta_lembra_a_frase_anterior(self):
        achadas = soltas_de((FRASE, 0.0), ("Eat some pineapple pizza", 10.0), ("Drink more coffee please", 20.0))
        self.assertEqual([(1, 1), (1, 1)], [(a["depois_da_frase"], a["cena"]) for a in achadas])
