import json
import os
import stat
import types
import unittest
from unittest import mock

from scripts import crew, crew_pasta
from scripts import test_crew_mesclar as base


class Caso(unittest.TestCase):
    setUp = base.Mesclar.setUp
    trocar = base.Mesclar.trocar
    gh = base.Mesclar.gh
    pedir = base.Mesclar.pedir
    rodadas = base.Mesclar.rodadas

    def responder(self, acao, returncode=1, stdout="", stderr=""):
        def gh(comando, **kw):
            if comando[2] == acao:
                return types.SimpleNamespace(returncode=returncode, stdout=stdout, stderr=stderr)
            return self.gh(comando, **kw)

        self.mesclar.subprocess.run = gh

    def falha_ao_pedir(self):
        with self.assertRaises(crew.Fail) as erro:
            self.pedir()
        return erro.exception.error


class Leitura(Caso):
    def test_gh_que_nao_le_a_pr_diz_o_motivo_do_stderr_cortado_em_300(self):
        self.responder("view", stdout="da saida", stderr=" " + "e" * 400)
        self.assertEqual(self.falha_ao_pedir(), "não li a PR %s: %s" % (base.PR, "e" * 300))

    def test_gh_que_so_fala_no_stdout_ainda_diz_o_motivo(self):
        self.responder("view", stdout="HTTP 404\n")
        self.assertEqual(self.falha_ao_pedir(), "não li a PR %s: HTTP 404" % base.PR)

    def test_resposta_que_nao_e_json_vira_falha_legivel(self):
        self.responder("view", returncode=0, stdout="<html>")
        self.assertIn("resposta do gh ilegível para a PR %s" % base.PR, self.falha_ao_pedir())

    def test_rascunho_que_o_gh_nao_tira_recusa_o_pedido(self):
        self.pr["isDraft"] = True
        self.responder("ready")
        self.assertIn("não consegui tirar %s do rascunho" % base.PR, self.falha_ao_pedir())
        self.assertEqual(self.mesclar.pedidos(), [])

    def test_so_arquivo_json_e_pedido(self):
        self.pedir()
        open(os.path.join(self.mesclar.pasta(), "sobra.json.tmp"), "w").close()
        self.assertEqual([os.path.basename(p) for p in self.mesclar.pedidos()], ["dono_perpetualminer-1205.json"])

    def test_pasta_que_nao_se_le_vira_erro_da_rodada(self):
        self.trocar(self.mesclar, "pedidos", mock.Mock(side_effect=OSError("disco fora")))
        self.assertEqual(self.mesclar.rodada(), "disco fora")

    def test_numero_solto_e_pr_do_home_repo(self):
        self.trocar(crew, "load", lambda _nome: {"home-repo": {"remote": "https://github.com/dono/home-repo.git"}})
        for texto in ("12", " #12 "):
            with self.subTest(texto):
                self.assertEqual(self.mesclar.alvo_de(texto).chave, "dono/home-repo#12")

    def test_cancelar_responde_ok_com_a_pr(self):
        self.pedir()
        self.assertEqual(self.pedir(cancelar=True), dict(ok=True, pr=base.PR, cancelado=True))


class Avisos(Caso):
    def test_check_de_status_sem_link_aparece_pelo_contexto_e_sem_execucao(self):
        self.pr["statusCheckRollup"] = [dict(__typename="StatusContext", context="ci/externo", state="FAILURE")]
        self.pedir()
        self.rodadas(0, 5)
        self.assertIn("check vermelho ou cancelado em ci/externo. Se for", self.avisos[0])

    def test_aviso_de_check_vermelho_lista_no_maximo_seis(self):
        self.pr["statusCheckRollup"] = [base.check("c%d" % n, "FAILURE", n) for n in range(1, 9)]
        self.pedir()
        self.rodadas(0, 5)
        self.assertIn("c6 (execução 6). Se for", self.avisos[0])
        self.assertNotIn("c7", self.avisos[0])

    def test_pr_sem_nenhum_check_so_espera(self):
        self.pr["statusCheckRollup"] = None
        self.pedir()
        self.rodadas(1)
        self.assertEqual(self.avisos, [])

    def test_parada_depois_de_uma_recusa_diz_a_recusa(self):
        self.responder("merge", stdout="r" * 400)
        self.pr["mergeStateStatus"] = "CLEAN"
        self.pedir()
        self.rodadas(1)
        self.pr["mergeStateStatus"] = "BLOCKED"
        self.rodadas(120)
        self.assertEqual(self.avisos, ["[time] PR %s: NÃO mesclada: parou em BLOCKED por 120 min; o gh recusou: %s." % (base.PR, "r" * 300)])

    def test_head_que_muda_cita_os_dois_com_oito_letras(self):
        self.pedir()
        self.pr["headRefOid"] = base.OUTRO
        self.rodadas(1)
        self.assertIn("o head mudou de c48322ea para b8fa4f88. Confira", self.avisos[0])

    def test_outro_commit_juntado_por_fora_cita_o_conferido_com_oito_letras(self):
        self.pedir()
        self.pr.update(state="MERGED", headRefOid=base.OUTRO)
        self.rodadas(1)
        self.assertIn("e não o c48322ea que você conferiu", self.avisos[0])


@unittest.skipUnless(os.name == "posix", "o gh falso é um script de sh")
class GhDeVerdade(unittest.TestCase):
    def setUp(self):
        crew_pasta.ambiente_isolado(self)
        self.pasta = crew_pasta.pasta_temporaria(self, "crew-gh-")
        self.mesclar = crew.module("crew_mesclar")
        os.environ["PATH"] = self.pasta + os.pathsep + os.environ["PATH"]

    def falso(self, corpo):
        caminho = os.path.join(self.pasta, "gh")
        with open(caminho, "w") as f:
            f.write("#!/bin/sh\n" + corpo)
        os.chmod(caminho, os.stat(caminho).st_mode | stat.S_IEXEC)

    def ler(self):
        return self.mesclar.ler(dict(pr=base.PR, slug="dono/perpetualminer", numero=1205))

    def test_le_o_json_que_o_gh_imprime(self):
        self.falso("echo '%s'\n" % json.dumps(dict(state="OPEN")))
        self.assertEqual(self.ler(), dict(state="OPEN"))

    def test_saida_de_erro_do_gh_vira_o_motivo(self):
        self.falso("printf 'sem login \\377' >&2\nexit 4\n")
        with self.assertRaises(crew.Fail) as erro:
            self.ler()
        self.assertEqual(erro.exception.error, "não li a PR %s: sem login �" % base.PR)


if __name__ == "__main__":
    unittest.main()
