import json
import os
import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video import test_soltas
    from scripts.video import regras
    from scripts.video.conferir import principal, solta, solta_parte, test_solta_entrada, test_solta_ligacao
    from scripts.video.conferir.base import ErroDeConferencia, Relatorio

POTEIRO = {"fonte": "grav_1", "texto": "Potato, Lauren Tan, obviously.", "de": 1730.7, "ate": 1736.0}
PERGUNTA = {"fonte": "grav_1", "texto": "What on earth is a sourdough starter?", "de": 759.3, "ate": 761.2}


def com_tempos(base, cena=2):
    palavras_dela = base["texto"].split()
    passo = (base["ate"] - base["de"]) / len(palavras_dela)
    return {**base, "cena": cena, "tempos": [[base["de"] + i * passo, base["de"] + (i + 1) * passo, p] for i, p in enumerate(palavras_dela)]}


ACHADAS = [com_tempos(d) for d in (POTEIRO, PERGUNTA)]
LONGA = {"fonte": "grav_1", "texto": " ".join(f"palavra{i}" for i in range(30)), "de": 100.0, "ate": 123.5}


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
        achada = com_tempos(POTEIRO, 5)
        self.assertEqual([], solta.sem_decisao([achada], [decisao(POTEIRO, de=1730.9, ate=1735.5)]))
        self.assertEqual(1, len(solta.sem_decisao([achada], [decisao(POTEIRO, de=1800.0, ate=1805.0)])))
        self.assertEqual(1, len(solta.sem_decisao([achada], [decisao(POTEIRO, fonte="grav_2")])))

    def test_decisao_curta_nao_cobre_a_fala_solta_longa(self):
        longa = com_tempos(LONGA, 3)
        curta = decisao(LONGA, de=100.0, ate=100.4, texto="Second part.")
        achados = solta.sem_decisao([longa], [curta])
        self.assertEqual(1, len(achados))
        self.assertIn("01:40.78–02:03.50", achados[0])
        self.assertIn("cena 3", achados[0])
        self.assertIn("“palavra1 palavra2", achados[0])
        self.assertIn("é o que sobra da fala de 01:40.00–02:03.50", achados[0])
        self.assertEqual([], solta.sem_decisao([longa], [decisao(LONGA)]))
        self.assertEqual(1, len(solta.sem_decisao([longa], [])))
        self.assertIn("palavra0", solta.sem_decisao([longa], [])[0])
        self.assertNotIn("sobra", solta.sem_decisao([longa], [])[0])

    def test_so_a_sobra_de_tres_palavras_ou_mais_pede_decisao(self):
        longa = com_tempos(LONGA, 3)

        def ate_de(n):
            return 100.0 + n * 23.5 / 30

        tres_sobram = decisao(LONGA, de=100.0, ate=ate_de(27))
        duas_sobram = decisao(LONGA, de=100.0, ate=ate_de(28))
        self.assertEqual(1, len(solta.sem_decisao([longa], [tres_sobram])))
        self.assertEqual([], solta.sem_decisao([longa], [duas_sobram]))
        meio = decisao(LONGA, de=ate_de(10), ate=ate_de(20))
        pontas = solta.sem_decisao([longa], [meio])
        self.assertEqual(2, len(pontas))
        self.assertIn("(01:40.00–01:47.83", pontas[0])
        self.assertIn("(01:55.67–02:03.50", pontas[1])
        duas_decisoes = [decisao(LONGA, de=100.0, ate=ate_de(15)), decisao(LONGA, de=ate_de(15), ate=123.5)]
        self.assertEqual([], solta.sem_decisao([longa], duas_decisoes))
        outra_gravacao = decisao(LONGA, fonte="grav_2")
        self.assertEqual(1, len(solta.sem_decisao([longa], [outra_gravacao])))

    def test_limites_exatos_da_decisao(self):
        self.assertEqual([], solta.defeitos_da_decisao(decisao(POTEIRO, motivo="abcdefgh")))
        self.assertEqual(1, len(solta.defeitos_da_decisao(decisao(POTEIRO, motivo="abcdefg"))))
        self.assertEqual(1, len(solta.defeitos_da_decisao(decisao(POTEIRO, de=5.0, ate=5.0))))
        palavra = {"fonte": "grav_1", "texto": "um dois tres quatro cinco seis", "cena": 1, "de": 0.0, "ate": 12.0, "tempos": [[2.0 * i, 2.0 * i + 2.0, str(i)] for i in range(6)]}
        for de, ate in ((5.0, 11.0), (1.0, 7.0)):
            self.assertEqual([], solta.sem_decisao([palavra], [decisao(POTEIRO, de=de, ate=ate)]), (de, ate))
        self.assertEqual(1, len(solta.sem_decisao([palavra], [decisao(POTEIRO, de=5.1, ate=11.0)])))
        self.assertEqual(1, len(solta.sem_decisao([palavra], [decisao(POTEIRO, de=1.0, ate=6.9)])))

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
    def conferir(self, decisoes, trechos, achadas=ACHADAS, experimental=False):
        c = SimpleNamespace(
            rel=Relatorio(), op=SimpleNamespace(soltas="d.json"), lembrar=lambda _, f: f(),
            parte=SimpleNamespace(cfg={}, pd=SimpleNamespace(regras=SimpleNamespace(cobertura_minima=0.6)), trechos=trechos, rel=str),
        )
        com_palavras = mock.patch.object(solta_parte, "palavras_das_fontes", return_value=palavras_da_gravacao(POTEIRO, PERGUNTA))
        com_regra = nullcontext() if experimental is None else mock.patch.object(solta_parte, "experimental", return_value=experimental)
        with mock.patch.object(solta_parte.solta, "ler_decisoes", return_value=decisoes), mock.patch.object(solta_parte, "soltas_da_parte", return_value=achadas), com_palavras, com_regra:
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
        self.assertIn("What on earth is a sourdough starter?", faltando[0]["detalhes"][0])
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
        self.assertEqual([], self.no_video(todas[1:], "what on earth is a chrome starter"))
        sem_pergunta = self.no_video(todas[1:], "nothing else here to hear")
        self.assertEqual(1, len(sem_pergunta))
        self.assertIn("What on earth", sem_pergunta[0])
        self.assertEqual(1, len(self.no_video(todas[:1], "")))
        self.assertEqual(1, len(solta.fica_fora_do_video([(todas[0], [])], 0.3)))
        so_sai = [decisao(POTEIRO, decisao="sai", quem="dono", motivo="ele mandou tirar")]
        self.assertEqual([], self.no_video(solta.fica(so_sai), "nada"))

    def caso_decisao_defeituosa_nao_quebra_o_conferir(self):
        sem_de = {k: v for k, v in decisao(POTEIRO).items() if k != "de"}
        defeituosas = {"de": sem_de, "de em texto": decisao(POTEIRO, de="1730.7"), "texto": decisao(POTEIRO, texto=5), "fonte": decisao(POTEIRO, fonte=["grav_1"])}
        for nome, ruim in defeituosas.items():
            itens = self.conferir([ruim, decisao(PERGUNTA)], self.trechos())
            self.assertEqual(["falha", "ok"], [i["estado"] for i in itens], nome)
            self.assertTrue(nome in ("texto", "fonte") or "Potato" in itens[0]["detalhes"][0], nome)
            self.assertTrue(any("falta de" in d or "devem ser" in d for d in itens[0]["detalhes"]), nome)
        self.assertEqual("falha", self.conferir([decisao(POTEIRO, de="a", ate="b")], self.trechos())[0]["estado"])

    def caso_limites_da_lista_de_cortes(self):
        cinco = {"fonte": "grav_1", "texto": "um dois tres quatro cinco", "de": 10.0, "ate": 15.0}
        trecho = [{"fonte": "grav_1", "inicio": 9.0, "fim": 13.0}]
        palavras_dela = {"grav_1": [{"s": i + 10.0, "e": i + 11.0, "w": p} for i, p in enumerate(cinco["texto"].split())]}
        self.assertEqual([], solta.fica_fora_da_lista([decisao(cinco)], trecho, palavras_dela, 0.6))
        self.assertEqual(1, len(solta.fica_fora_da_lista([decisao(cinco)], trecho, palavras_dela, 0.7)))
        no_centro = {"grav_1": [{"s": 0.0, "e": 2.0, "w": "um"}]}
        sozinha = decisao(cinco, de=1.0, ate=2.0)
        self.assertEqual([], solta.fica_fora_da_lista([sozinha], [{"fonte": "grav_1", "inicio": 0.0, "fim": 3.0}], no_centro, 0.6))

    def caso_experimental_reprova_no_relatorio_sem_mudar_a_saida(self):
        self.caso_limites_da_lista_de_cortes()
        itens = self.conferir([decisao(POTEIRO)], self.trechos(), experimental=True)
        self.assertEqual(["experimental", "ok"], [i["estado"] for i in itens])
        fora = self.conferir([decisao(POTEIRO), decisao(PERGUNTA)], [], experimental=True)
        self.assertEqual(["ok", "experimental"], [i["estado"] for i in fora])
        with mock.patch.object(regras, "experimental", return_value=False):
            self.assertEqual("falha", self.conferir([decisao(POTEIRO)], self.trechos(), experimental=None)[0]["estado"])
        rel = Relatorio()
        rel.itens = itens
        self.assertEqual([], rel.falhas())
        self.assertIn("experimental: reprovaria", principal.texto_do_relatorio(rel, "v.mp4"))
        self.assertEqual("falha", self.conferir([decisao(POTEIRO)], self.trechos(), experimental=False)[0]["estado"])
        self.assertTrue(regras.experimental("fala-solta-decidida"))
        self.assertFalse(regras.experimental("trava-que-nao-existe"))
        self.assertEqual("experimental", self.conferir([decisao(POTEIRO)], self.trechos(), experimental=None)[0]["estado"])
        with tempfile.TemporaryDirectory() as raiz:
            registros = [{"regras": [{"travas": [{"id": "a", "experimental": True}, {"id": "b", "experimental": "sim"}, {"id": "c"}, {"id": "e", "experimental": True}]}]}, {"regras": [{"travas": [{"id": "z", "experimental": True}]}]}]
            os.makedirs(os.path.join(raiz, regras.REGISTRO))
            caminhos = [os.path.join(regras.REGISTRO, "a.json"), regras.OUTRO_REGISTRO]
            for caminho, registro in zip(caminhos, registros):
                with open(os.path.join(raiz, caminho), "w", encoding="utf-8") as arquivo:
                    json.dump(registro, arquivo)
            self.assertEqual([True, False, False, False, True, True], [regras.experimental(t, raiz) for t in ("a", "b", "c", "d", "z", "e")])
            self.assertFalse(regras.experimental("a", os.path.join(raiz, "outra")))

    def test_mutante_fala_solta_sem_decisao_ou_fora_da_edicao(self):
        self.test_sem_arquivo_de_decisoes_e_dito_e_nao_passa_calado()
        self.caso_decisao_defeituosa_nao_quebra_o_conferir()
        self.caso_experimental_reprova_no_relatorio_sem_mudar_a_saida()
        self.caso_fala_solta_sem_decisao()
        self.caso_fica_fora_da_lista_de_cortes()
        self.caso_fica_fora_do_video_pronto()
        resultado = unittest.TestResult()
        for classe in (DecisoesDasFalasSoltas, test_soltas.FalasSoltas, test_solta_entrada.EntradaDaTrava, test_solta_ligacao.Ligacao, test_solta_ligacao.LigacaoNoConferir):
            unittest.defaultTestLoader.loadTestsFromTestCase(classe).run(resultado)
        self.assertGreater(resultado.testsRun, 0)
        self.assertEqual([], [teste.id() for teste, _ in resultado.failures + resultado.errors])

    def test_sem_arquivo_de_decisoes_e_dito_e_nao_passa_calado(self):
        c = SimpleNamespace(rel=Relatorio(), op=SimpleNamespace(soltas=None), parte=SimpleNamespace(cfg={}, rel=str))
        solta_parte.conferir_soltas(c)
        self.assertEqual("sem medida", c.rel.itens[0]["estado"])
