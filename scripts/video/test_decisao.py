import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video import decisao
from scripts.video.montar import comando
from scripts.video.montar.base import ErroDeMontagem

V4 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "dados_de_teste", "decisao", "parte-1-v4")
LIM = {"limiar": {c: 0.8 for c in decisao.CATEGORIAS}, "graduar": {"concordancia_pct": 95, "minimo": 30, "janela": 100}}


def item(id_, confianca, categoria="take", **extra):
    return {"id": id_, "categoria": categoria, "confianca": confianca, "proposta": "A", "chave": id_, **extra}


def voto(id_, escolha="A", categoria="take", **extra):
    return {"id": id_, "categoria": categoria, "chave": id_, "proposta": "A", "escolha": escolha, "motivo": "porque sim", "origem": "dono", **extra}


def escrever_pasta(pasta, itens, decisoes=None):
    with open(os.path.join(pasta, decisao.PERGUNTAS), "w", encoding="utf-8") as arquivo:
        json.dump({"itens": itens}, arquivo)
    if decisoes is not None:
        with open(os.path.join(pasta, decisao.DECISOES), "w", encoding="utf-8") as arquivo:
            json.dump({"decisoes": decisoes}, arquivo)


def rodar(argv):
    saida, erro = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
        codigo = decisao.main(argv)
    return codigo, saida.getvalue(), erro.getvalue()


def votos_do_placar(acertos, total, categoria="take"):
    return [voto(f"d{n}", "A" if n < acertos else "B", categoria) for n in range(total)]


class Mutantes(unittest.TestCase):
    def test_mutante_pergunta_aberta_sem_decisao_reprova_e_a_decidida_passa_ou_se_reaproveita(self):
        self.assertEqual([i["id"] for i in decisao.abertas([item("a", 0.0)], [], LIM)], ["a"])
        self.abertas_reuso_e_graduacao()
        self.decisao_incompleta()
        self.montar_para()

    def abertas_reuso_e_graduacao(self):
        itens = [item("a", 0.79), item("b", 0.8), item("c", 0.1), item("d", 0.0, "corte")]
        abertas = decisao.abertas(itens, [voto("c")], LIM)
        self.assertEqual([i["id"] for i in abertas], ["a", "d"])
        self.assertEqual(decisao.abertas(itens, [voto("c", escolha=" ")], LIM)[1]["id"], "c")
        pontos = lambda decisoes: decisao.placar(decisoes, LIM)["take"]
        self.assertEqual(pontos(votos_do_placar(94, 100)), {"decisoes": 100, "concordou": 94, "graduada": False})
        self.assertTrue(pontos(votos_do_placar(95, 100))["graduada"])
        self.assertFalse(pontos(votos_do_placar(29, 29))["graduada"])
        self.assertTrue(pontos(votos_do_placar(30, 30))["graduada"])
        recentes = votos_do_placar(0, 40) + votos_do_placar(100, 100)
        self.assertTrue(pontos(recentes)["graduada"])
        caiu = votos_do_placar(100, 30) + votos_do_placar(0, 3)
        self.assertEqual(pontos(caiu)["decisoes"], 33)
        self.assertFalse(pontos(caiu)["graduada"])
        self.assertEqual(decisao.placar(votos_do_placar(30, 30, "corte"), LIM)["take"]["decisoes"], 0)
        outras = [voto(f"g{n}", origem="graduada") for n in range(40)] + [voto(f"r{n}", origem="reaproveitada") for n in range(40)]
        self.assertEqual(pontos(outras)["decisoes"], 0)
        historico = [voto("x", "B", chave="K")]
        novas = decisao.preencher([item("n", 0.1, chave="K")], historico, decisao.placar([], LIM), lambda d: "outra-parte")
        self.assertEqual([(n["id"], n["escolha"], n["origem"], n["fonte"]) for n in novas], [("n", "B", "reaproveitada", "outra-parte")])
        sem_chave = {**item("n", 0.1), "chave": ""}
        self.assertEqual(decisao.preencher([sem_chave], [{**voto("x", "B"), "chave": ""}], decisao.placar([], LIM), str), [])
        recente = decisao.preencher([item("n", 0.1, chave="K")], [voto("x", "B", chave="K"), voto("y", "C", chave="K")], decisao.placar([], LIM), str)
        self.assertEqual(recente[0]["escolha"], "C")
        for diferente in (item("n", 0.1, chave="Q"), item("n", 0.1, chave="K", proposta="Z"), item("n", 0.1, "corte", chave="K"), item("n", 0.1, chave="")):
            self.assertEqual(decisao.preencher([diferente], historico, decisao.placar([], LIM), str), [])
        self.assertEqual(decisao.preencher([item("n", 0.1, chave="K")], [voto("x", "B", chave="K", origem="reaproveitada")], decisao.placar([], LIM), str), [])
        graduada = decisao.placar(votos_do_placar(30, 30), LIM)
        feita = decisao.preencher([item("g", 0.0)], [], graduada, str)[0]
        self.assertEqual((feita["escolha"], feita["origem"]), ("A", "graduada"))
        self.assertEqual(decisao.preencher([item("g", 0.0, "corte")], [], graduada, str), [])

    def decisao_incompleta(self):
        self.assertEqual(decisao.problemas_das_decisoes([voto("a")]), [])
        semmotivo = {**voto("a"), "motivo": ""}
        self.assertIn("sem motivo", decisao.problemas_das_decisoes([semmotivo])[0])
        self.assertIn("sem escolha", decisao.problemas_das_decisoes([{**voto("a"), "escolha": ""}])[0])
        self.assertIn("origem", decisao.problemas_das_decisoes([{**voto("a"), "origem": "chute"}])[0])
        self.assertIn("categoria", decisao.problemas_das_decisoes([{**voto("a"), "categoria": "x"}])[0])
        self.assertEqual(decisao.problemas_das_decisoes([{**voto("a", origem="graduada"), "motivo": ""}]), [])
        self.assertEqual(decisao.problemas_dos_itens([item("a", 0.5)]), [])
        for ruim in (item("a", 1.5), item("a", True), item("a", None), item("a", 0.5, "x"), item("a", 0.5, proposta=" "), item("", 0.5)):
            self.assertTrue(decisao.problemas_dos_itens([ruim]))
        self.assertIn("repetido", decisao.problemas_dos_itens([item("a", 0.5), item("a", 0.5)])[0])

    def montar_para(self):
        with tempfile.TemporaryDirectory() as raiz:
            pasta = Path(raiz) / decisao.PASTA_DAS_DECISOES / "parte-9"
            pasta.mkdir(parents=True)
            P = SimpleNamespace(raiz=Path(raiz), nome="parte-9", fontes={})
            with mock.patch("scripts.video.regras.experimental", return_value=False):
                comando._decisoes(P, False)
            escrever_pasta(pasta, [item("a", 0.1), item("b", 0.99)])
            with mock.patch("scripts.video.regras.experimental", return_value=False), contextlib.redirect_stdout(io.StringIO()) as dito:
                with self.assertRaises(ErroDeMontagem):
                    comando._decisoes(P, False)
                self.assertIn("a (take", dito.getvalue())
                self.assertNotIn("b (take", dito.getvalue())
                comando._decisoes(P, True)
                escrever_pasta(pasta, [item("a", 0.1), item("b", 0.99)], [voto("a", "B")])
                comando._decisoes(P, False)
                escrever_pasta(pasta, [item("a", 0.1)], [{**voto("a", "B"), "motivo": ""}])
                with self.assertRaises(ErroDeMontagem):
                    comando._decisoes(P, False)
            escrever_pasta(pasta, [item("a", 0.1)])
            (pasta / decisao.DECISOES).unlink()
            with mock.patch("scripts.video.regras.experimental", return_value=True), contextlib.redirect_stdout(io.StringIO()) as dito:
                comando._decisoes(P, False)
                self.assertIn("experimental", dito.getvalue())
            escrever_pasta(pasta, [item("a", 0.1)])
            (pasta / decisao.DECISOES).unlink(missing_ok=True)
            modulos = mock.MagicMock()
            modulos.regras.return_value = 0
            with mock.patch("scripts.video.regras.experimental", return_value=False), mock.patch.object(comando, "_modulo", return_value=modulos):
                with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ErroDeMontagem):
                    comando.executar(P, "tudo", [], False)
                modulos.plano.assert_not_called()
            (pasta / decisao.PERGUNTAS).write_text("{", encoding="utf-8")
            with mock.patch("scripts.video.regras.experimental", return_value=False), contextlib.redirect_stdout(io.StringIO()), self.assertRaises(ErroDeMontagem):
                comando._decisoes(P, False)


class Comando(unittest.TestCase):
    def test_parte_1_v4_tem_placar_de_sete_em_dez_e_dezoito_perguntas_abertas(self):
        codigo, saida, _ = rodar([V4])
        self.assertEqual(codigo, 1)
        self.assertIn("placar take: 7/10 iguais ao sistema", saida)
        self.assertIn("ABERTA frase-12 (take, confiança 0.10 < 0.8)", saida)
        self.assertNotIn("ABERTA frase-2 ", saida)
        self.assertIn("116 itens, 18 abaixo do limiar sem decisão, 18 ainda abertos", saida)

    def test_gravar_reaproveita_a_decisao_de_outro_video_e_depois_passa(self):
        with tempfile.TemporaryDirectory() as velho, tempfile.TemporaryDirectory() as novo:
            escrever_pasta(velho, [item("a", 0.1, chave="K")], [voto("a", "B", chave="K")])
            escrever_pasta(novo, [item("z", 0.1, chave="K")])
            self.assertEqual(rodar([novo])[0], 1)
            codigo, saida, _ = rodar([novo, "--historico", velho])
            self.assertEqual(codigo, 1)
            self.assertIn("a gravar: z (reaproveitada) -> B", saida)
            codigo, saida, _ = rodar([novo, "--historico", velho, "--gravar"])
            self.assertEqual(codigo, 0)
            with open(os.path.join(novo, decisao.DECISOES), encoding="utf-8") as arquivo:
                gravada = json.load(arquivo)["decisoes"]
            self.assertEqual([(g["id"], g["escolha"], g["origem"]) for g in gravada], [("z", "B", "reaproveitada")])
            self.assertEqual(decisao.portao(novo), (False, []))

    def test_entrada_ruim_sai_com_2(self):
        self.assertEqual(rodar([])[0], 2)
        with tempfile.TemporaryDirectory() as pasta:
            self.assertEqual(rodar([pasta])[0], 2)
            escrever_pasta(pasta, [item("a", 0.1)])
            self.assertEqual(rodar([pasta, "--historico"])[0], 2)
            self.assertEqual(rodar([pasta, "--historico", os.path.join(pasta, "nao-existe")])[0], 2)


if __name__ == "__main__":
    unittest.main()
