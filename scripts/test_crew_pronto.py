import json
import os
import types
import unittest
from unittest import mock

from scripts import crew

HEAD = "4bd4d838aa"
OUTRO = "2518650411"


def check(nome, conclusao="SUCCESS", em="2026-12-25T10:00:00Z"):
    return dict(__typename="CheckRun", name=nome, status="COMPLETED" if conclusao else "IN_PROGRESS", conclusion=conclusao, startedAt=em)


class Pronto(unittest.TestCase):
    def setUp(self):
        self.pronto = crew.module("crew_pronto")
        self.pr = dict(number=582, title="Robô do X", state="OPEN", headRefOid=HEAD, statusCheckRollup=[check("Freios"), check("Registro da PR", "FAILURE")])
        self.soltos, self.aqui, self.leituras, self.avisos, self.sonos = "", HEAD, [], [], []
        self.protecao = json.dumps(dict(contexts=["Freios", "Registro da PR"]))
        self.agora, self.sem_protecao = 0.0, ""
        relogio = types.SimpleNamespace(monotonic=lambda: self.agora, sleep=self.dormir)
        for alvo, nome, valor in ((self.pronto, "rodar", self.rodar), (self.pronto, "time", relogio),
                                  (crew, "read_meta", lambda _nome: dict(repo="home-repo")),
                                  (crew.module("crew_conversa"), "notice", lambda quem, texto: self.avisos.append((quem, texto)))):
            troca = mock.patch.object(alvo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)
        ambiente = mock.patch.dict(os.environ, CREW_AGENT_NAME="home-x-hora")
        ambiente.start()
        self.addCleanup(ambiente.stop)

    def dormir(self, segundos):
        self.agora += segundos
        self.sonos.append(segundos)
        if self.leituras:
            self.leituras.pop(0)()

    def rodar(self, *comando):
        if comando[:2] == ("git", "status"):
            return self.soltos
        if comando[:2] == ("git", "rev-parse"):
            return self.aqui + "\n"
        if comando[:3] == ("gh", "repo", "view"):
            return "main\n"
        if comando[:2] == ("gh", "api"):
            if self.sem_protecao:
                raise crew.Fail("pronto", "gh api: " + self.sem_protecao)
            return self.protecao
        self.assertEqual(comando[:4], ("gh", "pr", "view", "582"))
        return json.dumps(self.pr)

    def pedir(self):
        return self.pronto.comando(types.SimpleNamespace(pr=582))

    def recusa(self, trecho):
        with self.assertRaises(crew.Fail) as erro:
            self.pedir()
        self.assertIn(trecho, erro.exception.error)
        self.assertEqual(self.avisos, [])

    def test_tudo_enviado_e_verde_pede_a_revisao_com_o_head(self):
        self.assertEqual(self.pedir()["head"], HEAD)
        quem, texto = self.avisos[0]
        self.assertEqual(quem, "home-x-hora")
        self.assertIn("home-repo#582 no head %s" % HEAD, texto)
        self.assertEqual(self.sonos, [])

    def test_arquivo_fora_do_commit_recusa_e_diz_qual(self):
        self.soltos = " M scripts/robo.py\n?? scripts/novo.py\n"
        self.recusa("2 arquivo(s) fora do commit: scripts/robo.py, scripts/novo.py")

    def test_commit_sem_push_recusa(self):
        self.aqui = OUTRO
        self.recusa("faça push")

    def test_pr_fechada_recusa(self):
        self.pr["state"] = "MERGED"
        self.recusa("não está aberta")

    def test_ci_vermelho_recusa_na_hora_mesmo_com_outro_rodando(self):
        self.pr["statusCheckRollup"] = [check("Freios", "FAILURE"), check("Auditoria", "")]
        self.recusa("falhou em Freios")
        self.assertEqual(self.sonos, [])

    def test_a_execucao_mais_nova_de_um_check_e_a_que_vale(self):
        self.pr["statusCheckRollup"] = [check("Freios", "SUCCESS", "2026-12-25T11:00:00Z"), check("Freios", "FAILURE")]
        self.assertTrue(self.pedir()["ok"])

    def test_espera_o_ci_e_so_entao_avisa(self):
        self.pr["statusCheckRollup"] = [check("Freios", "")]
        self.leituras = [lambda: None, lambda: self.pr.update(statusCheckRollup=[check("Freios")])]
        self.assertTrue(self.pedir()["ok"])
        self.assertEqual(len(self.sonos), 2)

    def test_check_exigido_que_ainda_nao_apareceu_conta_como_rodando(self):
        self.pr["statusCheckRollup"] = [check("Testes (1 de 4)")]
        self.leituras = [lambda: self.pr["statusCheckRollup"].append(check("Freios"))]
        self.assertTrue(self.pedir()["ok"])
        self.assertEqual(len(self.sonos), 1)

    def test_arquivo_mexido_durante_a_espera_recusa(self):
        self.pr["statusCheckRollup"] = [check("Freios", "")]
        self.leituras = [lambda: setattr(self, "soltos", " M a.py\n")]
        self.recusa("a.py")

    def test_ci_que_nao_acaba_tem_limite(self):
        self.pr["statusCheckRollup"] = [check("Freios", "")]
        self.recusa("não terminou em 60 min: Freios")

    def test_repo_sem_protecao_vale_o_que_rodou_mas_nunca_zero_checks(self):
        for resposta in ("HTTP 404", "Upgrade to GitHub Pro or make this repository public to enable this feature. (HTTP 403)"):
            with self.subTest(resposta):
                self.sem_protecao = resposta
                self.assertTrue(self.pedir()["ok"])
        self.avisos.clear()
        self.pr["statusCheckRollup"] = []
        self.recusa("nenhum check começou")

    def test_outro_403_ao_ler_a_protecao_recusa(self):
        self.sem_protecao = "Resource not accessible by personal access token (HTTP 403)"
        self.recusa("Resource not accessible")

    def test_so_o_worker_pede(self):
        with mock.patch.dict(os.environ, CREW_AGENT_NAME=""):
            self.recusa("é o worker que pede")


if __name__ == "__main__":
    unittest.main()
