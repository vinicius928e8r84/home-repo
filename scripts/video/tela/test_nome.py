import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.tela import nome

FALSO = "import json,sys\nopen(sys.argv[2],'w').write(json.dumps([dict(texto='C:/Users/fulano/x',caixa=[10,10,90,30],de=4.0,ate=8.0)]))\n"


class Nome(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.d = Path(pasta.name)
        lista = self.d / "nomes.json"
        lista.write_text(json.dumps({"nomes": ["fulano"], "python": sys.executable}), encoding="utf-8")
        falso = self.d / "ler_falso.py"
        falso.write_text(FALSO, encoding="utf-8")
        for troca in (mock.patch.dict(os.environ, {nome.VARIAVEL: str(lista)}), mock.patch.object(nome, "LER", falso)):
            troca.start()
            self.addCleanup(troca.stop)
        self.fonte = SimpleNamespace(nome="g", video=self.d / "g.mp4", pasta=self.d / "fontes" / "g")

    def parte(self, inicio=5.0, fim=6.0, pintar=(), zoom="quadro"):
        t = {"i": 0, "fonte": "g", "cena": 1, "tela": "t", "inicio": inicio, "fim": fim, "sem_mapa_pronto": False}
        return SimpleNamespace(trechos=[t], fontes={"g": self.fonte}, telas={"t": {"zoom": zoom}}, cenas={1: {"mapa": {"arquivo": "m.png"}}},
                               cfg={"pintar": {"g": list(pintar)}})

    def ler(self):
        return nome.ler_gravacao(self.fonte.video, self.fonte.pasta / nome.LEITURA, sys.executable)

    def test_le_cada_gravacao_uma_vez_so(self):
        self.assertTrue(self.ler())
        self.assertFalse(self.ler())

    def test_mutante_nome_descoberto_no_trecho_avisa(self):
        self.ler()
        self.assertIn("trecho 1", nome.achados_da_parte(self.parte())[0])

    def test_coberto_fora_do_trecho_ou_atras_do_mapa_pronto_nao_avisa(self):
        self.ler()
        for parte in (self.parte(pintar=[[0, 0, 100, 40]]), self.parte(inicio=8.0, fim=9.0), self.parte(zoom="dono")):
            self.assertEqual(nome.achados_da_parte(parte), [])

    def test_cobertura_pela_metade_avisa(self):
        self.ler()
        self.assertEqual(len(nome.achados_da_parte(self.parte(pintar=[[0, 0, 50, 40]]))), 1)

    def test_gravacao_nao_lida_e_dita(self):
        self.assertIn("ainda não lida", nome.achados_da_parte(self.parte())[0])

    def test_acha_o_nome_com_letra_trocada_na_leitura(self):
        self.assertEqual(nome.simples("FU1AN0"), nome.simples("fulano"))

    def test_sem_a_lista_a_chegada_so_avisa(self):
        ditos = []
        with mock.patch.dict(os.environ, {nome.VARIAVEL: str(self.d / "nao-existe.json")}):
            nome.ler_as_que_chegaram([self.fonte], ditos.append)
        self.assertIn("não procurado", ditos[0])

    def test_leitura_que_falha_so_avisa_e_nao_deixa_arquivo(self):
        nome.LER.write_text("raise SystemExit('quebrou')", encoding="utf-8")
        ditos = []
        nome.ler_as_que_chegaram([self.fonte], ditos.append)
        self.assertIn("quebrou", ditos[0])
        self.assertEqual(list(self.fonte.pasta.iterdir()), [])

    def test_a_chegada_diz_onde_o_nome_aparece_sem_repetir_o_nome(self):
        ditos = []
        nome.ler_as_que_chegaram([self.fonte], ditos.append)
        self.assertIn("4 a 8 s", ditos[0])
        self.assertNotIn("fulano", ditos[0])
