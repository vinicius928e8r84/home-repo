import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy
from scripts.video.tela import nome

FALSO = "import json,sys\nopen(sys.argv[2],'w').write(json.dumps([dict(texto='pasta do fulano',caixa=[10,10,90,30],de=4.0,ate=8.0)]))\n"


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
        self.fonte = self.gravacao("g")

    def gravacao(self, nome_dela):
        video = self.d / f"{nome_dela}.mp4"
        video.write_bytes(b"um")
        return SimpleNamespace(nome=nome_dela, video=video, pasta=self.d / "fontes" / nome_dela)

    def parte(self, pintar=(), zoom="quadro", mapa=None, dono=None, **muda):
        t = {"i": 0, "fonte": "g", "cena": 1, "tela": "t", "inicio": 5.0, "fim": 6.0, "sem_mapa_pronto": False, **muda}
        P = SimpleNamespace(trechos=[t], fontes={"g": self.fonte}, telas={"t": {"zoom": zoom}}, cenas={1: {"mapa": mapa}},
                            cfg={"pintar": {"g": list(pintar)}})
        P._geo = {f"g:{t['inicio']:.2f}:{t['fim']:.2f}:null:[]": {"dono": dono}}
        return P

    def ler(self):
        return nome.ler_gravacao(self.fonte.video, self.fonte.pasta / nome.LEITURA, sys.executable)

    def test_le_cada_gravacao_uma_vez_so(self):
        self.assertTrue(self.ler())
        self.assertFalse(self.ler())

    def test_mutante_nome_descoberto_no_trecho_avisa(self):
        self.ler()
        self.assertIn("trecho 1", nome.achados_da_parte(self.parte())[0])

    def achados(self, **parte):
        return nome.achados_da_parte(self.parte(**parte))

    def test_fora_do_trecho_ou_atras_do_mapa_pronto_nao_avisa(self):
        self.ler()
        for parte in ({"inicio": 9.5, "fim": 10.0}, {"inicio": 1.0, "fim": 2.5}, {"zoom": "dono", "mapa": {"arquivo": "m.png"}}):
            self.assertEqual(self.achados(**parte), [], parte)

    def test_a_sobra_do_corte_antes_e_depois_do_trecho_tambem_conta(self):
        self.ler()
        for parte in ({"inicio": 8.7, "fim": 9.5}, {"inicio": 1.0, "fim": 3.3}):
            self.assertEqual(len(self.achados(**parte)), 1, parte)

    def test_trecho_que_nao_usa_o_mapa_pronto_e_olhado(self):
        self.ler()
        self.assertEqual(len(self.achados(zoom="dono")), 1)
        self.assertEqual(len(self.achados(zoom="dono", mapa={"arquivo": "m.png"}, sem_mapa_pronto=True)), 1)

    @exige_numpy
    def test_mutante_pintar_so_cobre_onde_o_montar_pinta(self):
        self.ler()
        tampa = [[0, 0, 100, 40]]
        self.assertEqual(self.achados(pintar=tampa, zoom="dono", dono=[500, 500, 900, 900]), [])
        for parte in ({"zoom": "quadro"}, {"zoom": "nenhum"}, {"zoom": "dono", "dono": [80, 20, 900, 900]}):
            self.assertEqual(len(self.achados(pintar=tampa, **parte)), 1, parte)

    @exige_numpy
    def test_cobertura_pela_metade_avisa(self):
        self.ler()
        for tampa in ([0, 0, 50, 40], [0, 0, 100, 20], [20, 0, 100, 40], [0, 15, 100, 40]):
            self.assertEqual(len(self.achados(pintar=[tampa], zoom="dono")), 1, tampa)

    def test_gravacao_nao_lida_e_dita(self):
        self.assertIn("ainda não lida", nome.achados_da_parte(self.parte())[0])

    def test_acha_o_nome_com_letra_trocada_na_leitura(self):
        self.assertEqual(nome.simples("FU1AN0"), nome.simples("fulano"))
        self.assertEqual(nome.simples("Fú-la_no x"), nome.simples("fulanox"))

    def test_sem_a_lista_a_chegada_so_avisa(self):
        ditos = []
        with mock.patch.dict(os.environ, {nome.VARIAVEL: str(self.d / "nao-existe.json")}):
            nome.ler_as_que_chegaram([self.fonte], ditos.append)
        self.assertIn("não procurado", ditos[0])

    def test_leitura_que_falha_so_avisa_e_nao_deixa_arquivo(self):
        nome.LER.write_text(FALSO + "raise SystemExit('quebrou')", encoding="utf-8")
        ditos = []
        nome.ler_as_que_chegaram([self.fonte], ditos.append)
        self.assertIn("quebrou", ditos[0])
        self.assertEqual(list(self.fonte.pasta.iterdir()), [])

    def test_a_chegada_diz_onde_o_nome_aparece_sem_repetir_o_nome(self):
        ditos = []
        nome.ler_as_que_chegaram([self.fonte], ditos.append)
        self.assertIn("4 a 8 s", ditos[0])
        self.assertNotIn("fulano", ditos[0])

    def test_mutante_nenhum_aviso_repete_o_nome(self):
        self.ler()
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            self.assertEqual(nome.main([str(self.fonte.video), "--pasta", str(self.d / "fontes")]), 0)
        self.assertIn("4 a 8 s", saida.getvalue())
        self.assertNotIn("fulano", (saida.getvalue() + erro.getvalue() + "".join(self.achados())).lower())

    def test_mutante_mensagem_de_erro_nao_mostra_o_caminho(self):
        pasta = self.d / "fulano"
        pasta.mkdir()
        ditos = []
        with mock.patch.dict(os.environ, {nome.VARIAVEL: str(pasta / "nao-existe.json")}):
            nome.ler_as_que_chegaram([self.fonte], ditos.append)
        lista = pasta / "nomes.json"
        for conteudo in ({"nomes": []}, {"nomes": ["fulano"], "python": str(pasta / "python")}):
            lista.write_text(json.dumps(conteudo), encoding="utf-8")
            with mock.patch.dict(os.environ, {nome.VARIAVEL: str(lista)}):
                nome.ler_as_que_chegaram([self.fonte], ditos.append)
        nome.LER.write_text(f"raise SystemExit('nao abri {pasta}/v.mp4')", encoding="utf-8")
        nome.ler_as_que_chegaram([self.fonte], ditos.append)
        sumida = SimpleNamespace(nome="s", video=pasta / "s.mp4", pasta=self.d / "fontes" / "s")
        nome.ler_as_que_chegaram([sumida], ditos.append)
        self.assertEqual(len(ditos), 5)
        self.assertTrue(all("não procurado" in d for d in ditos), ditos)
        self.assertNotIn("fulano", "".join(ditos))

    def test_lista_vazia_nao_parece_limpa(self):
        lista = self.d / "vazia.json"
        lista.write_text(json.dumps({"nomes": [" ", "-"]}), encoding="utf-8")
        with mock.patch.dict(os.environ, {nome.VARIAVEL: str(lista)}), self.assertRaisesRegex(nome.SemLeitura, "vazia"):
            nome.achados_da_parte(self.parte())

    def test_mutante_gravacao_trocada_com_o_mesmo_nome_e_lida_de_novo(self):
        self.ler()
        self.fonte.video.write_bytes(b"outro video")
        self.assertIn("trocadas", self.achados()[0])
        self.assertTrue(self.ler())
        self.assertIn("trecho 1", self.achados()[0])

    def test_leitura_estragada_vale_como_nao_lida_e_nao_cala_as_outras(self):
        self.ler()
        ruim = self.gravacao("ruim")
        ruim.pasta.mkdir(parents=True)
        P = self.parte()
        P.fontes["ruim"] = ruim
        P.trechos.append({**P.trechos[0], "i": 1, "fonte": "ruim"})
        for estragado in ("[]", "{", json.dumps({"video": nome.carimbo(ruim.video), "linhas": [{"texto": "x"}]})):
            (ruim.pasta / nome.LEITURA).write_text(estragado, encoding="utf-8")
            avisos = nome.achados_da_parte(P)
            self.assertIn("trecho 1", avisos[0])
            self.assertIn("ruim", avisos[1])

    def test_a_leitura_so_o_dono_do_arquivo_le(self):
        self.ler()
        self.assertEqual((self.fonte.pasta / nome.LEITURA).stat().st_mode & 0o777, 0o600)
        self.assertEqual([a.name for a in self.fonte.pasta.iterdir()], [nome.LEITURA])

    def test_leitor_travado_e_parado_e_uma_falha_nao_cala_a_outra_gravacao(self):
        nome.LER.write_text("import sys,time\nif 'lenta' in sys.argv[1]: time.sleep(30)\n" + FALSO, encoding="utf-8")
        ditos = []
        with mock.patch.object(nome, "LIMITE_S", 2):
            nome.ler_as_que_chegaram([self.gravacao("lenta"), self.fonte], ditos.append)
        self.assertRegex(ditos[0], "lenta.*foi parada")
        self.assertIn("4 a 8 s", ditos[1])
