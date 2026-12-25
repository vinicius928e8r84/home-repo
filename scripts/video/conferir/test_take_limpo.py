import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import take_limpo
    from scripts.video.conferir.base import Relatorio

TEXTO = "stale loaves, bake the fresh loaves. The question of the morning is what to bake."
LIMPO = "stale loaves bake the fresh loaves the question of the morning is what to bake"
SUJO = "stale loaves bake the fresh loaves is that the the question of the morning is what to bake"


def ouvido(texto, passo=0.3):
    return {"palavras": [{"inicio": 10 + i * passo, "fim": 10 + (i + 1) * passo, "palavra": w} for i, w in enumerate(texto.split())]}


def conferir(texto_ouvido, cfg=None, experimental=False, texto=TEXTO):
    trs = [{"num": 3, "t0": 9.9, "t1": 30.0, "texto": texto}, {"num": 4, "t0": 30.0, "t1": 31.0, "texto": ""}]
    c = SimpleNamespace(rel=Relatorio(), parte=SimpleNamespace(cfg=cfg or {}))
    with mock.patch.object(take_limpo, "trechos_no_video", return_value=trs), mock.patch.object(take_limpo, "experimental", return_value=experimental):
        take_limpo.conferir_take_limpo(c, ouvido(texto_ouvido))
    return c.rel.itens


@exige_numpy
class TakeLimpo(unittest.TestCase):
    def test_o_take_limpo_passa_e_o_sujo_reprova_com_a_minutagem(self):
        self.assertEqual([i["estado"] for i in conferir(LIMPO)], ["ok"])
        item = conferir(SUJO)[0]
        self.assertEqual(item["estado"], "falha")
        self.assertIn("falso começo “is that the” em 00:11.80 a 00:12.70 do vídeo", item["detalhes"][0])
        self.assertIn("trecho 3", item["detalhes"][0])

    def test_trava_experimental_nao_reprova_o_codigo_de_saida(self):
        self.assertEqual(conferir(SUJO, experimental=True)[0]["estado"], "experimental")

    def test_excecao_aprovada_pelo_dono_libera_so_aquela_sujeira(self):
        excecao = {"trecho": 3, "texto": "is that the", "aprovada_por": "dono", "em": "2026-12-17"}
        self.assertEqual(conferir(SUJO, {"excecoes_do_take": [excecao]})[0]["estado"], "ok")
        self.assertEqual(conferir(SUJO, {"excecoes_do_take": [{**excecao, "aprovada_por": "agente"}]})[0]["estado"], "falha")
        self.assertEqual(conferir(SUJO, {"excecoes_do_take": [{**excecao, "trecho": 4}]})[0]["estado"], "falha")
        self.assertEqual(conferir(SUJO, {"excecoes_do_take": [{**excecao, "texto": "the"}]})[0]["estado"], "falha")

    def test_sem_a_parte_nao_mede(self):
        c = SimpleNamespace(rel=Relatorio(), parte=None)
        take_limpo.conferir_take_limpo(c, ouvido(SUJO))
        self.assertEqual([i["estado"] for i in c.rel.itens], ["sem medida"])

    def test_mutante_desligar_a_deteccao_de_repeticao_deixa_o_what_to_build_passar(self):
        quem = "trecho 3 ('stale loaves, bake the fresh loaves. Th'): "
        casos = [
            (SUJO, TEXTO, "falso começo “is that the” em 00:11.80 a 00:12.70 do vídeo"),
            (LIMPO.replace("the question", "the the question"), TEXTO, "palavra repetida “the” em 00:11.80 a 00:12.10 do vídeo"),
            (LIMPO.replace("the question", "the question the question"), TEXTO, "palavra repetida “the question” em 00:11.80 a 00:12.40 do vídeo"),
            ("so I think we should go", "so we should go", "fora do texto “I think” em 00:10.30 a 00:10.90 do vídeo"),
        ]
        for ouvido_do_caso, texto, detalhe in casos:
            item = conferir(ouvido_do_caso, texto=texto)[0]
            self.assertEqual((item["estado"], item["detalhes"]), ("falha", [quem.replace("stale loaves, bake the fresh loaves. Th", texto[:40]) + detalhe]), ouvido_do_caso)
        self.assertEqual(conferir("so we should go", texto="so we should go")[0]["estado"], "ok")
        dono = {"trecho": 3, "texto": "is that the", "aprovada_por": "dono", "em": "2026-12-17"}
        self.assertEqual(conferir(SUJO, {"excecoes_do_take": [dono]})[0]["estado"], "ok")
        agente = conferir(SUJO, {"excecoes_do_take": [{**dono, "aprovada_por": "agente"}]})[0]
        self.assertEqual((agente["estado"], len(agente["detalhes"])), ("falha", 1))
