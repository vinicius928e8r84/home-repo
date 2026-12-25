import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar import chave_do_mapa


def _P(passos, fracas=("the", "and")):
    (chave_do_mapa.mapas_da_serie() / "parte-1-cena-3.json").write_text(json.dumps({"passos": passos}), encoding="utf-8")
    return SimpleNamespace(pd=SimpleNamespace(legenda=SimpleNamespace(fracas=list(fracas))), cenas={3: {"mapa": {"arquivo": "x/parte-1-cena-3.mp4"}}, 4: {}},
                           trechos=[{"cena": 3}, {"cena": 4}])


PASSOS = [{"pecas": [{"tipo": "figura", "texto": "The Agents"}, {"tipo": "seta", "texto": "ignorada"}, {"tipo": "texto", "texto": "and code"}]}]


class ChaveDoMapa(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        mapas = mock.patch.object(chave_do_mapa, "mapas_da_serie", return_value=Path(pasta.name))
        mapas.start()
        self.addCleanup(mapas.stop)

    def test_rotulos_sem_palavras_fracas_e_so_de_figura_e_texto(self):
        self.assertEqual(chave_do_mapa.rotulos(_P(PASSOS), 3), {"agents", "code"})

    def test_mapa_unico_para_varias_cenas_acha_o_json_pelo_campo_cenas(self):
        P = _P(PASSOS)
        (chave_do_mapa.mapas_da_serie() / "parte-1-cena-3.json").write_text(json.dumps({"cenas": [3], "passos": PASSOS}), encoding="utf-8")
        P.cenas[3] = {"mapa": {"arquivo": "x/mapas-v71.mp4"}}
        self.assertEqual(chave_do_mapa.rotulos(P, 3), {"agents", "code"})
        self.assertEqual(chave_do_mapa.rotulos(P, 4), set())

    def test_cena_sem_mapa_nao_herda_rotulos_do_json_que_a_lista(self):
        P = _P(PASSOS)
        (chave_do_mapa.mapas_da_serie() / "parte-1-cena-3.json").write_text(json.dumps({"cenas": [3, 4], "passos": PASSOS}), encoding="utf-8")
        P.cenas[3] = {"mapa": {"arquivo": "x/mapas-v71.mp4"}}
        self.assertEqual(chave_do_mapa.rotulos(P, 3), {"agents", "code"})
        self.assertEqual(chave_do_mapa.rotulos(P, 4), set())

    def test_so_a_primeira_vez_de_cada_palavra_na_cena(self):
        P = _P(PASSOS)
        pal = [{"w": "Agents,", "k": 0}, {"w": "the", "k": 0}, {"w": "agents", "k": 0}, {"w": "code.", "k": 0}]
        self.assertEqual(chave_do_mapa.marcar(P, pal), 2)
        self.assertEqual([w["chave"] for w in pal], [True, False, False, True])

    def test_cena_sem_mapa_nao_marca_nada(self):
        P = _P(PASSOS)
        pal = [{"w": "agents", "k": 1}]
        self.assertEqual(chave_do_mapa.marcar(P, pal), 0)
        self.assertFalse(pal[0]["chave"])

    def test_palavra_da_mesma_cena_conta_de_novo_em_outra_cena(self):
        P = _P(PASSOS)
        P.cenas[4] = P.cenas[3]
        pal = [{"w": "agents", "k": 0}, {"w": "agents", "k": 1}]
        self.assertEqual(chave_do_mapa.marcar(P, pal), 2)


if __name__ == "__main__":
    unittest.main()
