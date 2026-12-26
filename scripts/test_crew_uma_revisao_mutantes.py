import os
import stat
import types
import unittest
from unittest import mock

from scripts import crew, crew_pasta


class Pedidos(unittest.TestCase):
    def test_cada_nome_ambiguo_de_nova_revisao_vale_quando_vem_com_o_verbo(self):
        modulo = crew.module("crew_uma_revisao")
        for texto in ("faça a revisão independente do head", "rode a rev2b", "faça a revisão B"):
            with self.subTest(texto):
                self.assertTrue(modulo.pede_nova_revisao(texto))


class Livro(unittest.TestCase):
    def setUp(self):
        crew_pasta.ambiente_isolado(self)
        pasta = mock.patch.object(crew, "STATE", crew_pasta.pasta_temporaria(self, "crew-livro-"))
        pasta.start()
        self.addCleanup(pasta.stop)
        self.modulo = crew.module("crew_uma_revisao")

    def test_a_recusa_diz_o_head_e_a_hora_da_revisao_que_ja_houve(self):
        alvo = self.modulo.Alvo("dono/test", 1, "dono/test#1")
        entrada = dict(worker="t-rev", head="abc", at="2026-11-27T10:00:00")
        with self.assertRaises(crew.Fail) as erro:
            self.modulo.conferir_uma(alvo, entrada, self.modulo.Quem("outro", None, False))
        self.assertIn("worker t-rev, head abc, em 2026-11-27T10:00:00", erro.exception.error)

    def test_desistir_da_revisao_nova_devolve_o_registro_da_anterior(self):
        anterior = dict(worker="velho", head="h1", at="t1")
        self.modulo.gravar_livro({"dono/test#1": dict(worker="novo", head="h2", at="t2", antes=[anterior])})
        self.modulo.liberar(types.SimpleNamespace(reserva_de_revisao=["dono/test#1"]), "novo")
        self.assertEqual(self.modulo.ler_livro(), {"dono/test#1": anterior})


@unittest.skipUnless(os.name == "posix", "o gh falso é um script de sh")
class GhDeVerdade(unittest.TestCase):
    def setUp(self):
        crew_pasta.ambiente_isolado(self)
        self.pasta = crew_pasta.pasta_temporaria(self, "crew-gh-")
        os.environ["PATH"] = self.pasta + os.pathsep + os.environ["PATH"]
        self.modulo = crew.module("crew_uma_revisao")

    def falso(self, corpo):
        caminho = os.path.join(self.pasta, "gh")
        with open(caminho, "w") as f:
            f.write("#!/bin/sh\n" + corpo)
        os.chmod(caminho, os.stat(caminho).st_mode | stat.S_IEXEC)

    def motivo(self, corpo):
        self.falso(corpo)
        with self.assertRaises(crew.Fail) as erro:
            self.modulo.chamar_gh(["repos/x/y"])
        return erro.exception.error

    def test_devolve_o_que_o_gh_imprimiu(self):
        self.falso('echo "$1 $2"\n')
        self.assertEqual(self.modulo.chamar_gh(["repos/x/y"]), "api repos/x/y\n")

    def test_falha_do_gh_conta_o_stderr_depois_a_saida_depois_o_codigo(self):
        self.assertEqual(self.motivo("echo fora; echo 'sem login' >&2; exit 4\n"), "sem login")
        self.assertEqual(self.motivo("echo 'HTTP 404'; exit 1\n"), "HTTP 404")
        self.assertEqual(self.motivo("exit 4\n"), "o gh saiu com código 4")

    def test_sem_gh_instalado_vira_falha_legivel(self):
        os.environ["PATH"] = self.pasta
        with self.assertRaises(crew.Fail) as erro:
            self.modulo.chamar_gh(["repos/x/y"])
        self.assertIn("o gh não respondeu", erro.exception.error)
