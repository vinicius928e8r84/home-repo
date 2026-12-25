import contextlib
import io
import os
import tempfile
import unittest
from unittest import mock

from scripts.video import portao, votar, votar_mutantes, votar_navegador, votar_regras, votar_roteiro
from scripts.video.laco_dados import mapa_com_prosodia, mapa_limpo, prosodia_limpa

SHA = "a" * 64
OUTRO = "b" * 64
MAPA = {"acusacoes": 0, "sha256": SHA, "mapa": "mapa_fala.json"}
BOM = {"itens": 1, "votos": 1, "problemas": [], "escritas_barradas": []}


class Alvo:
    def __init__(self, selo=None, marca=0):
        self.selo, self.marca = selo, marca

    def contar(self, atributo):
        return self.marca if atributo == votar_roteiro.MARCA else 0

    def atributos_de(self, atributo):
        return self.selo if atributo == votar_roteiro.SELO else None

    def valores(self, atributo):
        return []


def selo(acusacoes="0", sha=SHA):
    return {votar_roteiro.SELO: "", votar_roteiro.ACUSACOES: acusacoes, votar_roteiro.SHA: sha}


def faltas(pagina, **opcoes):
    return votar_roteiro.faltas(pagina, **{"mapa": MAPA, **opcoes})


def selo_do_mapa_com_acusacao(pasta):
    mapa = mapa_limpo()
    mapa[0]["pontos"][1]["modelo"] = ["So you do not need to open every file in the repo."]
    return mapa_com_prosodia(pasta, mapa, prosodia_limpa())


@contextlib.contextmanager
def navegador_de_mentira(pagina):
    @contextlib.contextmanager
    def endereco(origem):
        yield origem

    with mock.patch.object(votar_navegador, "endereco_da_pagina", endereco), mock.patch.object(votar_navegador, "escrita_permitida", lambda origem: False):
        with mock.patch.object(votar_navegador, "com_pagina", lambda url, funcao, barrar: funcao(pagina)):
            with mock.patch.object(votar_regras, "percorrer", lambda alvo: {**BOM, "problemas": []}):
                yield


def rodar(argv, pagina):
    saida, erro = io.StringIO(), io.StringIO()
    with mock.patch("os.nice"), navegador_de_mentira(pagina):
        with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
            codigo = votar.main(argv)
    return codigo, saida.getvalue(), erro.getvalue()


class Mutantes(unittest.TestCase):
    def confere_pagina_sem_o_resultado_do_voz(self):
        pronto = faltas(Alvo(None, marca=1))
        self.assertEqual(len(pronto), 1)
        self.assertIn("não traz o resultado do voz", pronto[0])
        self.assertEqual(len(faltas(Alvo(None), exigir=True)), 1)

    def confere_pagina_com_acusacao(self):
        for quantas in ("1", "393"):
            achadas = faltas(Alvo(selo(quantas), marca=1))
            self.assertEqual(len(achadas), 1, quantas)
            self.assertIn(f"declara {quantas}", achadas[0])
        self.assertTrue(faltas(Alvo(selo("muitas"), marca=1)))
        self.assertTrue(faltas(Alvo(selo(""), marca=1)))

    def confere_sha256_quebrado_ou_de_outro_mapa(self):
        for ruim in ("", "abc", "A" * 64, "g" * 64, SHA + "0", "0" + SHA):
            achadas = faltas(Alvo(selo(sha=ruim), marca=1))
            self.assertEqual(len(achadas), 1, ruim)
            self.assertIn("não é um sha256", achadas[0])
        self.assertIn("o mapa mudou depois do voz", faltas(Alvo(selo(sha=OUTRO), marca=1))[0])
        self.assertEqual(faltas(Alvo(selo(), marca=1)), [])
        self.assertIn("o mapa mudou depois do voz", faltas(Alvo(selo(), marca=1), mapa={**MAPA, "sha256": OUTRO})[0])

    def confere_quem_e_pagina_de_roteiro(self):
        self.assertEqual(faltas(Alvo(None, marca=0)), [])
        self.assertEqual(votar_roteiro.faltas(Alvo(None, marca=0), mapa=None), [])
        self.assertEqual(len(faltas(Alvo(None, marca=0), exigir=True)), 1)
        self.assertEqual(len(faltas(Alvo(None, marca=1))), 1)

    def confere_pagina_de_roteiro_sem_mapa_reprova(self):
        for marca, exigir in ((1, False), (0, True), (1, True)):
            achadas = votar_roteiro.faltas(Alvo(selo(), marca=marca), exigir=exigir)
            self.assertEqual(len(achadas), 1)
            self.assertIn("sem o mapa de fala", achadas[0])

    def confere_selo_forjado_com_mapa_que_o_voz_acusa(self):
        with tempfile.TemporaryDirectory() as pasta:
            sujo = portao.selo_do_mapa(selo_do_mapa_com_acusacao(pasta))
        self.assertGreaterEqual(sujo["acusacoes"], 1)
        forjada = Alvo(selo("0", sujo["sha256"]), marca=1)
        achadas = votar_roteiro.faltas(forjada, mapa=sujo)
        self.assertEqual(len(achadas), 1)
        self.assertIn("seja qual for o selo", achadas[0])
        self.assertEqual(votar_roteiro.faltas(forjada, mapa={**sujo, "acusacoes": 0}), [])
        with mock.patch.object(votar_regras, "percorrer", lambda alvo: {**BOM}):
            self.assertTrue(votar.percorrer(forjada, True, sujo)["problemas"])

    def confere_o_votar_liga_o_portao_do_roteiro(self):
        with mock.patch.object(votar_regras, "percorrer", lambda alvo: {**BOM}):
            self.assertTrue(votar.percorrer(Alvo(None, marca=1), True, MAPA)["problemas"])
            self.assertTrue(votar.percorrer(Alvo(selo(), marca=1), False, None)["problemas"])
            self.assertEqual(votar.percorrer(Alvo(selo(), marca=1), True, MAPA)["problemas"], [])
            self.assertEqual(votar.percorrer(Alvo(None, marca=0))["problemas"], [])

    def confere_o_verificar_entrega_roteiro_e_mapa_ao_percorrer(self):
        with navegador_de_mentira(Alvo(None, marca=1)):
            self.assertTrue(votar.verificar("p", roteiro=True, mapa=MAPA)["problemas"])
            self.assertTrue(votar.verificar("p")["problemas"])
        with navegador_de_mentira(Alvo(selo(), marca=1)):
            self.assertEqual(votar.verificar("p", roteiro=True, mapa=MAPA)["problemas"], [])
            self.assertTrue(votar.verificar("p", roteiro=True, mapa=None)["problemas"])
            self.assertTrue(votar.verificar("p", roteiro=True, mapa={**MAPA, "sha256": OUTRO})["problemas"])
            self.assertTrue(votar.verificar("p", roteiro=True, mapa={**MAPA, "acusacoes": 3})["problemas"])

    def confere_a_linha_de_comando(self):
        with tempfile.TemporaryDirectory() as pasta:
            sujo = selo_do_mapa_com_acusacao(pasta)
            forjada = Alvo(selo("0", portao.selo_do_mapa(sujo)["sha256"]), marca=1)
            self.assertEqual(rodar(["p", "--mapa", sujo], forjada)[0], 1)
            limpo = mapa_com_prosodia(os.path.join(pasta), None, None)
            honesta = Alvo(selo("0", portao.selo_do_mapa(limpo)["sha256"]), marca=1)
            self.assertEqual(rodar(["p", "--mapa", limpo], honesta)[0], 0)
            self.assertEqual(rodar(["p", "--mapa", limpo], Alvo(selo("0", SHA), marca=1))[0], 1)
            self.assertEqual(rodar(["p", "--mapa", limpo], Alvo(None, marca=0))[0], 1)
            self.assertEqual(rodar(["p", "--roteiro"], honesta)[0], 1)
            self.assertEqual(rodar(["p"], honesta)[0], 1)
            self.assertEqual(rodar(["p"], Alvo(None, marca=0))[0], 0)
            codigo, _, erro = rodar(["p", "--mapa", os.path.join(pasta, "nada-238.json")], honesta)
            self.assertEqual((codigo, "nada-238" in erro), (2, True))

    def confere_o_autoteste_leva_o_mapa_so_a_pagina_de_roteiro(self):
        vistos = {}

        def navegador(arquivo, **opcoes):
            vistos[os.path.basename(arquivo)] = opcoes
            return {**BOM}

        with mock.patch("os.nice"), mock.patch.object(votar, "verificar", navegador):
            with contextlib.redirect_stdout(io.StringIO()):
                votar.main(["--autoteste"])
        self.assertEqual(vistos["quadro.html"], {})
        self.assertEqual(vistos["roteiro.html"]["mapa"]["acusacoes"], 0)
        self.assertTrue(vistos["roteiro.html"]["roteiro"])
        self.assertTrue(all(o["roteiro"] for n, o in vistos.items() if n.startswith("roteiro")))
        self.assertEqual(votar.opcoes_do_caso("quadro (página boa)"), {})

    def test_mutante_pagina_com_acusacao_reprova(self):
        self.confere_pagina_sem_o_resultado_do_voz()
        self.confere_pagina_com_acusacao()
        self.confere_sha256_quebrado_ou_de_outro_mapa()
        self.confere_quem_e_pagina_de_roteiro()
        self.confere_pagina_de_roteiro_sem_mapa_reprova()
        self.confere_selo_forjado_com_mapa_que_o_voz_acusa()
        self.confere_o_votar_liga_o_portao_do_roteiro()
        self.confere_o_verificar_entrega_roteiro_e_mapa_ao_percorrer()
        self.confere_a_linha_de_comando()
        self.confere_o_autoteste_leva_o_mapa_so_a_pagina_de_roteiro()
        self.assertEqual(votar_roteiro.SELO, "data-voz-resultado")


class Pagina(unittest.TestCase):
    def test_a_fixture_de_roteiro_traz_o_selo_do_mapa_de_teste_e_cada_defeito_o_estraga(self):
        boa = votar_mutantes.FIXTURES["roteiro"]
        selo_do_mapa = portao.selo_do_mapa(votar_mutantes.MAPA_DO_ROTEIRO)
        self.assertEqual(selo_do_mapa["acusacoes"], 0)
        self.assertIn(f'{votar_roteiro.SHA}="{selo_do_mapa["sha256"]}"', boa)
        self.assertIn(votar_roteiro.MARCA, boa)
        for rotulo, trocas in votar_mutantes.DEFEITOS["roteiro"].items():
            with self.subTest(defeito=rotulo):
                self.assertNotEqual(votar_mutantes.mutante(boa, trocas), boa)

    def test_o_autoteste_da_pagina_de_roteiro_leva_o_mapa(self):
        self.assertEqual(votar.opcoes_do_caso("quadro (página boa)"), {})
        opcoes = votar.opcoes_do_caso("roteiro (página boa)")
        self.assertEqual((opcoes["roteiro"], opcoes["mapa"]["acusacoes"]), (True, 0))

    def test_sha256_do_arquivo_e_o_do_conteudo(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "m.json")
            with open(caminho, "wb") as arquivo:
                arquivo.write(b"abc")
            self.assertEqual(votar_roteiro.sha256_do_arquivo(caminho), "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad")


if __name__ == "__main__":
    unittest.main()
