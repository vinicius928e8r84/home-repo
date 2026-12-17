import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video import test_soltas
    from scripts.video.conferir import solta, solta_parte
    from scripts.video.conferir.base import ErroDeConferencia, Relatorio

POTEIRO = {"fonte": "grav_1", "texto": "Potato, Lauren Tan, obviously.", "de": 1730.7, "ate": 1736.0}
PERGUNTA = {"fonte": "grav_1", "texto": "What the hell is a software factory?", "de": 759.3, "ate": 761.2}
ACHADAS = [{**d, "cena": 2} for d in (POTEIRO, PERGUNTA)]


def decisao(base, **muda):
    return {**base, "decisao": "fica", "quem": "dono", "motivo": "a pergunta é dele", **muda}


def palavras(texto):
    return [{"inicio": i * 0.5, "fim": i * 0.5 + 0.4, "palavra": p} for i, p in enumerate(texto.split())]


@exige_numpy
class DecisoesDasFalasSoltas(unittest.TestCase):
    def test_decisao_inteira_nao_tem_defeito(self):
        self.assertEqual([], solta.defeitos_das_decisoes([decisao(POTEIRO), decisao(PERGUNTA, decisao="sai", quem="garimpo")]))

    def test_cada_campo_que_falta_e_dito(self):
        for campo in solta.CAMPOS:
            achados = solta.defeitos_da_decisao({k: v for k, v in decisao(POTEIRO).items() if k != campo})
            self.assertEqual(1, len(achados), campo)
            self.assertIn(campo, achados[0])

    def test_valores_fora_da_lista_reprovam(self):
        self.assertTrue(solta.defeitos_da_decisao(decisao(POTEIRO, decisao="talvez")))
        self.assertTrue(solta.defeitos_da_decisao(decisao(POTEIRO, quem="ninguem")))
        self.assertTrue(solta.defeitos_da_decisao(decisao(POTEIRO, motivo="ok")))
        self.assertTrue(solta.defeitos_da_decisao(decisao(POTEIRO, de=9.0, ate=8.0)))
        self.assertTrue(solta.defeitos_da_decisao(decisao(POTEIRO, de="1", ate="2")))

    def test_decisao_cobre_a_fala_de_pouco_deslocada(self):
        deslocada = decisao(POTEIRO, de=1730.9, ate=1735.5)
        self.assertEqual([], solta.sem_decisao([{**POTEIRO, "cena": 5}], [deslocada]))
        longe = decisao(POTEIRO, de=1800.0, ate=1805.0)
        self.assertEqual(1, len(solta.sem_decisao([{**POTEIRO, "cena": 5}], [longe])))
        outra = decisao(POTEIRO, fonte="grav_2")
        self.assertEqual(1, len(solta.sem_decisao([{**POTEIRO, "cena": 5}], [outra])))

    def test_arquivo_ilegivel_e_erro_de_conferencia(self):
        with tempfile.TemporaryDirectory() as pasta:
            for conteudo in (None, "{", '{"outra": []}', '{"decisoes": 3}', '{"decisoes": [1]}'):
                arq = Path(pasta) / "d.json"
                arq.unlink(missing_ok=True)
                if conteudo is not None:
                    arq.write_text(conteudo, encoding="utf-8")
                with self.assertRaises(ErroDeConferencia):
                    solta.ler_decisoes(arq)

    def test_decisoes_lidas_do_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            arq = Path(pasta) / "d.json"
            arq.write_text(json.dumps({"decisoes": [decisao(POTEIRO)]}), encoding="utf-8")
            self.assertEqual([decisao(POTEIRO)], solta.ler_decisoes(arq))


def ouvidas(texto, inicio=10.0):
    return [{"inicio": inicio + i * 0.5, "palavra": p} for i, p in enumerate(texto.split())]


def palavras_da_gravacao(*decisoes):
    saida = {}
    for d in decisoes:
        n = len(d["texto"].split())
        passo = (d["ate"] - d["de"]) / n
        saida.setdefault(d["fonte"], []).extend({"s": d["de"] + i * passo, "e": d["de"] + (i + 1) * passo, "w": p} for i, p in enumerate(d["texto"].split()))
    return saida


@exige_numpy
class MutantesDaFalaSolta(unittest.TestCase):
    def conferir(self, decisoes, trechos, achadas=ACHADAS):
        c = SimpleNamespace(
            rel=Relatorio(), op=SimpleNamespace(soltas="d.json"), lembrar=lambda _, f: f(),
            parte=SimpleNamespace(cfg={}, pd=SimpleNamespace(regras=SimpleNamespace(cobertura_minima=0.6)), trechos=trechos, rel=str),
        )
        com_palavras = mock.patch.object(solta_parte, "palavras_das_fontes", return_value=palavras_da_gravacao(POTEIRO, PERGUNTA))
        with mock.patch.object(solta_parte.solta, "ler_decisoes", return_value=decisoes), mock.patch.object(solta_parte, "soltas_da_parte", return_value=achadas), com_palavras:
            solta_parte.conferir_soltas(c)
        return c.rel.itens

    def trechos(self, fonte="grav_1"):
        return [{"fonte": fonte, "inicio": 759.0, "fim": 761.5}, {"fonte": fonte, "inicio": 1730.5, "fim": 1736.5}]

    def no_video(self, decisoes, texto):
        ouvidas_aqui = ouvidas(texto)
        return solta.fica_fora_do_video([(d, ouvidas_aqui) for d in decisoes], 0.3)

    def caso_fala_solta_sem_decisao(self):
        todas = [decisao(POTEIRO), decisao(PERGUNTA)]
        self.assertEqual(["ok", "ok"], [i["estado"] for i in self.conferir(todas, self.trechos())])
        faltando = self.conferir(todas[:1], self.trechos())
        self.assertEqual("falha", faltando[0]["estado"])
        self.assertIn("What the hell is a software factory?", faltando[0]["detalhes"][0])
        self.assertEqual("falha", self.conferir([], self.trechos())[0]["estado"])
        sem_motivo = self.conferir([decisao(POTEIRO), decisao(PERGUNTA, motivo="")], self.trechos())
        self.assertEqual("falha", sem_motivo[0]["estado"])
        motivo_curto = self.conferir([decisao(POTEIRO), decisao(PERGUNTA, motivo="ok")], self.trechos())
        self.assertEqual("falha", motivo_curto[0]["estado"])
        sai = self.conferir([decisao(POTEIRO, decisao="sai", quem="garimpo", motivo="é falso começo"), decisao(PERGUNTA, decisao="sai", quem="dono", motivo="ele mandou tirar")], [])
        self.assertEqual(["ok", "ok"], [i["estado"] for i in sai])

    def caso_fica_fora_da_lista_de_cortes(self):
        todas = [decisao(POTEIRO), decisao(PERGUNTA)]
        self.assertEqual("ok", self.conferir(todas, self.trechos())[1]["estado"])
        fora = self.conferir(todas, [{"fonte": "grav_1", "inicio": 759.0, "fim": 761.5}])
        self.assertEqual("falha", fora[1]["estado"])
        self.assertIn("Potato", fora[1]["detalhes"][0])
        self.assertEqual("falha", self.conferir(todas, self.trechos("grav_2"))[1]["estado"])
        self.assertEqual("falha", self.conferir(todas, [])[1]["estado"])
        sem_palavras = self.conferir([decisao(POTEIRO, de=5.0, ate=6.0)], self.trechos())
        self.assertEqual("falha", sem_palavras[1]["estado"])

    def caso_fica_fora_do_video_pronto(self):
        todas = [decisao(POTEIRO), decisao(PERGUNTA)]
        self.assertEqual([], self.no_video(todas[:1], "Potato Lauren Tan obviously and more"))
        self.assertEqual([], self.no_video(todas[1:], "what the hell is a chrome factory"))
        sem_pergunta = self.no_video(todas[1:], "nothing else here to hear")
        self.assertEqual(1, len(sem_pergunta))
        self.assertIn("What the hell", sem_pergunta[0])
        self.assertEqual(1, len(self.no_video(todas[:1], "")))
        self.assertEqual(1, len(solta.fica_fora_do_video([(todas[0], [])], 0.3)))
        so_sai = [decisao(POTEIRO, decisao="sai", quem="dono", motivo="ele mandou tirar")]
        self.assertEqual([], self.no_video(solta.fica(so_sai), "nada"))

    def test_mutante_fala_solta_sem_decisao_ou_fora_da_edicao(self):
        self.caso_fala_solta_sem_decisao()
        self.caso_fica_fora_da_lista_de_cortes()
        self.caso_fica_fora_do_video_pronto()
        resultado = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(test_soltas.FalasSoltas).run(resultado)
        self.assertGreater(resultado.testsRun, 0)
        self.assertEqual([], [teste.id() for teste, _ in resultado.failures + resultado.errors])

    def test_sem_arquivo_de_decisoes_e_dito_e_nao_passa_calado(self):
        c = SimpleNamespace(rel=Relatorio(), op=SimpleNamespace(soltas=None), parte=SimpleNamespace(cfg={}, rel=str))
        solta_parte.conferir_soltas(c)
        self.assertEqual("sem medida", c.rel.itens[0]["estado"])
