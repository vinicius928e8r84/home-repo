import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.conferir import palavra_chave
from scripts.video.conferir.base import Relatorio
from scripts.video.montar import chave_do_mapa, comando


def _P(passos, fracas=("the", "and")):
    (chave_do_mapa.mapas_da_serie() / "parte-1-cena-3.json").write_text(json.dumps({"passos": passos}), encoding="utf-8")
    return SimpleNamespace(pd=SimpleNamespace(legenda=SimpleNamespace(fracas=list(fracas))), cenas={3: {"mapa": {"arquivo": "x/parte-1-cena-3.mp4"}}, 4: {}},
                           cfg={"roteiro": "roteiro/parte-1.json"},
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


class CenaSemFonte(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        ambiente = mock.patch.dict(os.environ, {"HOME_PESSOAL": pasta.name})
        ambiente.start()
        self.addCleanup(ambiente.stop)
        mapas = Path(pasta.name) / "videos/serie/mapas"
        (mapas / "exemplos").mkdir(parents=True)
        (mapas / "parte-1-cena-1.json").write_text(json.dumps({"cenas": [1], "passos": [{"pecas": [{"tipo": "titulo", "texto": "Bread"}]}]}), encoding="utf-8")
        (mapas / "exemplos/parte-1-cena-4.json").write_text("{}", encoding="utf-8")
        cenas = {n: {"mapa": {"arquivo": "x/inteiro.mp4"}} for n in (1, 3, 4, 11)}
        self.P = SimpleNamespace(pd=SimpleNamespace(legenda=SimpleNamespace(destaque="rotulos", cor_forte="&H0019C4FC", fracas=[])), cenas={**cenas, 2: {}}, cfg={"roteiro": "roteiro/parte-1.json"})

    def _fonte_de_textos(self, parte, cena, texto, **extra):
        so_texto = chave_do_mapa.mapas_da_serie() / "so-texto"
        so_texto.mkdir(exist_ok=True)
        fonte = {"cenas": [cena], "passos": [{"pecas": [{"tipo": "texto", "texto": texto}]}], **extra}
        (so_texto / f"{parte}-cena-{cena}.json").write_text(json.dumps(fonte), encoding="utf-8")

    def test_o_montar_diz_em_uma_linha_quais_cenas_ficaram_sem_fonte(self):
        dito = io.StringIO()
        with redirect_stdout(dito):
            comando.exigir_mapas(self.P)
        self.assertEqual(len(dito.getvalue().splitlines()), 1)
        self.assertIn("cena(s) 3, 11 de parte-1,", dito.getvalue())
        self.assertIn("pull", dito.getvalue())

    def test_o_conferir_reprova_a_cena_que_pede_mapa_e_nao_tem_fonte(self):
        c = SimpleNamespace(rel=Relatorio(), parte=self.P)
        palavra_chave.conferir_palavra_chave(c, SimpleNamespace(name="legendas.ass", read_text=lambda encoding: ""))
        self.assertEqual(c.rel.itens[0]["estado"], "falha")
        self.assertIn("cena(s) 3, 11 de parte-1,", c.rel.itens[0]["detalhes"][0])

    def test_mapa_desenhado_fora_da_ferramenta_vale_com_uma_fonte_so_de_textos(self):
        self._fonte_de_textos("parte-1", 11, "Bad bread")
        self.P.cenas = {11: {"mapa": {"arquivo": "x/cena-11.mp4"}}}
        self.assertEqual(chave_do_mapa.falta_de_fonte(self.P), "")
        self.assertEqual(chave_do_mapa.rotulos(self.P, 11), {"bad", "bread"})

    def test_cada_parte_le_os_rotulos_do_proprio_mapa(self):
        self._fonte_de_textos("parte-1", 3, "Bread")
        self._fonte_de_textos("parte-2", 3, "Oven")
        self.P.cenas = {3: {"mapa": {"arquivo": "x/cena-03.mp4"}}}
        self.P.cfg = {"roteiro": "roteiro/parte-2.json"}
        self.assertEqual(chave_do_mapa.rotulos(self.P, 3), {"oven"})

    def test_a_fonte_de_outra_parte_nao_vale(self):
        self.P.cenas = {n: self.P.cenas[n] for n in (1, 4)}
        self.P.cfg = {"roteiro": "roteiro/parte-2.json"}
        self.assertEqual(chave_do_mapa.rotulos(self.P, 1), set())
        self.assertIn("cena(s) 1, 4 de parte-2,", chave_do_mapa.falta_de_fonte(self.P))

    def test_spec_com_roteiro_nulo_diz_que_a_parte_e_desconhecida(self):
        self.P.cenas = {3: {"mapa": {"arquivo": "x/cena-03.mp4"}}}
        self.P.cfg = {"roteiro": None}
        self.assertEqual(chave_do_mapa.rotulos(self.P, 3), set())
        self.assertIn("parte desconhecida", chave_do_mapa.falta_de_fonte(self.P))

    def test_cena_com_destaque_desligado_por_escrito_nao_marca_e_nao_e_falta(self):
        self._fonte_de_textos("parte-1", 11, "Bad bread", sem_destaque="o video aprovado saiu sem destaque")
        self.P.cenas = {11: {"mapa": {"arquivo": "x/cena-11.mp4"}}}
        self.assertEqual(chave_do_mapa.falta_de_fonte(self.P), "")
        self.assertEqual(chave_do_mapa.rotulos(self.P, 11), set())

    def test_fonte_so_com_titulo_ou_em_exemplos_nao_e_falta(self):
        self.P.cenas = {n: self.P.cenas[n] for n in (1, 2, 4)}
        self.assertEqual(chave_do_mapa.falta_de_fonte(self.P), "")


if __name__ == "__main__":
    unittest.main()
