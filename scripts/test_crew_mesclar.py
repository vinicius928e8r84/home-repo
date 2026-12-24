import json
import os
import subprocess
import types
import unittest
from unittest import mock

from scripts import crew, crew_pasta
from scripts.test_crew_vigia import VigiaCase

SHA = "c48322ea675c5b02f3ab1cc59467dc8a67de1c9b"
OUTRO = "b8fa4f887714434d1f0efece1d550bf4e9b0374f"
PR = "vinicius928e8r84/perpetualminer#1205"


def check(nome, conclusao, execucao=1):
    return dict(__typename="CheckRun", name=nome, status="COMPLETED" if conclusao else "IN_PROGRESS", conclusion=conclusao,
                detailsUrl="https://github.com/x/y/actions/runs/%d/job/2" % execucao)


class Mesclar(unittest.TestCase):
    def setUp(self):
        crew_pasta.ambiente_isolado(self)
        self.antes = crew.STATE
        crew.STATE = crew_pasta.pasta_temporaria(self, "crew-mesclar-")
        self.addCleanup(setattr, crew, "STATE", self.antes)
        self.mesclar = crew.module("crew_mesclar")
        self.pr = dict(state="OPEN", isDraft=False, headRefOid=SHA, mergeStateStatus="BLOCKED", statusCheckRollup=[check("e2e", "")])
        self.recusa = None
        self.junta = True
        self.fora = False
        self.chamadas = []
        self.avisos = []
        self.agora = 1_000_000.0
        self.trocar(self.mesclar.subprocess, "run", self.gh)
        self.trocar(crew, "tell_chief", lambda _pane, texto: self.avisos.append(texto))
        self.trocar(crew.module("crew_conversa"), "chief_pane", lambda: "w1:p1")
        self.trocar(crew, "time", types.SimpleNamespace(time=lambda: self.agora))
        self.trocar(crew, "load", lambda _nome: {"PerpetualMiner": {"remote": "https://github.com/vinicius928e8r84/PerpetualMiner.git"}})

    def trocar(self, onde, nome, valor):
        troca = mock.patch.object(onde, nome, valor)
        troca.start()
        self.addCleanup(troca.stop)

    def gh(self, comando, **_):
        self.assertEqual((comando[:2], comando[3:6]), (["gh", "pr"], ["1205", "-R", "vinicius928e8r84/perpetualminer"]))
        if self.fora:
            raise subprocess.TimeoutExpired(comando, 60)
        acao = comando[2]
        if acao != "view":
            self.chamadas.append([acao, *comando[6:]])
        if acao == "merge" and self.junta and not self.recusa:
            self.pr["state"] = "MERGED"
        recusou = acao == "merge" and self.recusa
        return types.SimpleNamespace(returncode=1 if recusou else 0, stdout=json.dumps(self.pr) if acao == "view" else "", stderr=self.recusa or "")

    def pedir(self, sha=SHA, cancelar=False):
        return self.mesclar.comando(types.SimpleNamespace(alvo="PerpetualMiner#1205", sha=sha, cancelar=cancelar))

    def rodadas(self, *minutos):
        for passou in minutos:
            self.agora += passou * 60
            self.assertEqual(self.mesclar.rodada(), "")

    def test_espera_o_verde_e_junta_so_o_commit_conferido(self):
        self.assertTrue(self.pedir()["ok"])
        self.rodadas(1, 30)
        self.assertEqual((self.chamadas, self.avisos), ([], []))
        self.pr.update(mergeStateStatus="CLEAN")
        self.rodadas(1, 1)
        self.assertEqual(self.chamadas, [["merge", "--merge", "--match-head-commit", SHA]])
        self.assertEqual(self.avisos, ["[time] PR %s: MESCLADA." % PR])

    def test_execucao_antiga_vermelha_avisa_em_vez_de_passar_por_cima(self):
        for conclusao in ("CANCELLED", "FAILURE"):
            with self.subTest(conclusao):
                self.avisos.clear()
                self.pr["statusCheckRollup"] = [check("Registro da PR", conclusao, 51592674281), check("Registro da PR", "SUCCESS", 9), check("Freios", "SUCCESS")]
                self.pedir()
                self.rodadas(0, 4)
                self.assertEqual(self.avisos, [])
                self.rodadas(1)
                self.assertEqual(self.chamadas, [])
                self.assertIn("NÃO mesclada: check vermelho ou cancelado em Registro da PR (execução 51592674281). Se for", self.avisos[0])
                self.assertIn("gh run rerun", self.avisos[0])
                self.assertEqual(self.mesclar.fichas(), [])

    def test_check_que_volta_a_rodar_zera_a_conta_da_falha(self):
        self.pr["statusCheckRollup"] = [check("Registro da PR", "FAILURE")]
        self.pedir()
        self.rodadas(0, 4)
        self.pr["statusCheckRollup"].append(check("Registro da PR", ""))
        self.rodadas(4)
        self.pr["statusCheckRollup"].pop()
        self.rodadas(1, 4)
        self.assertEqual(self.avisos, [])

    def test_cada_fim_sem_merge_avisa_uma_vez_com_o_motivo(self):
        casos = {"o head mudou de c48322ea para b8fa4f88": dict(headRefOid=OUTRO, mergeStateStatus="CLEAN"), "conflito": dict(mergeStateStatus="DIRTY"),
                 "atrás da main": dict(mergeStateStatus="BEHIND"), "fechada": dict(state="CLOSED")}
        original = dict(self.pr)
        for motivo, mudanca in casos.items():
            with self.subTest(motivo):
                self.pr = dict(original)
                self.avisos.clear()
                self.pedir()
                self.pr.update(mudanca)
                self.rodadas(1, 1)
                self.assertEqual(len(self.avisos), 1)
                self.assertIn(motivo, self.avisos[0])
        self.assertEqual(self.chamadas, [])

    def test_recusa_do_github_chega_ao_chief_na_terceira_vez(self):
        self.recusa = "the base branch policy prohibits the merge"
        self.pr["mergeStateStatus"] = "CLEAN"
        self.pedir()
        self.rodadas(1, 1)
        self.assertEqual(self.avisos, [])
        self.rodadas(1, 1)
        self.assertEqual(len(self.avisos), 1)
        self.assertIn("policy prohibits", self.avisos[0])
        self.assertNotIn("--admin", str(self.chamadas))

    def test_so_diz_mesclada_quando_o_github_confirma(self):
        self.junta = False
        self.pr["mergeStateStatus"] = "CLEAN"
        self.pedir()
        self.rodadas(1)
        self.assertEqual(self.avisos, [])
        self.rodadas(1, 1)
        self.assertIn("NÃO mesclada: o gh recusou: sem motivo", self.avisos[0])

    def test_parada_sem_motivo_avisa_em_duas_horas(self):
        self.pedir()
        self.rodadas(119)
        self.assertEqual(self.avisos, [])
        self.rodadas(1)
        self.assertIn("parou em BLOCKED por 120 min", self.avisos[0])

    def test_github_fora_do_ar_nao_perde_o_pedido(self):
        self.pedir()
        self.fora = True
        self.assertIn("não respondeu", self.mesclar.rodada())
        self.fora = False
        self.pr["mergeStateStatus"] = "CLEAN"
        self.rodadas(1)
        self.assertIn("MESCLADA", self.avisos[0])

    def test_pedido_tira_do_rascunho_e_pode_ser_cancelado(self):
        self.pr["isDraft"] = True
        self.pedir()
        self.assertEqual(self.chamadas, [["ready"]])
        self.assertTrue(self.pedir(cancelar=True)["cancelado"])
        self.pr["mergeStateStatus"] = "CLEAN"
        self.rodadas(1)
        self.assertEqual((len(self.chamadas), self.avisos), (1, []))
        with self.assertRaisesRegex(crew.Fail, "não há pedido"):
            self.pedir(cancelar=True)

    def test_recusa_pedido_de_worker_sha_curto_e_commit_que_nao_e_o_head(self):
        for sha, motivo in ((None, "SHA inteiro"), (SHA[:8], "SHA inteiro"), (OUTRO, "o head mudou")):
            with self.subTest(motivo), self.assertRaisesRegex(crew.Fail, motivo):
                self.pedir(sha)
        with mock.patch.dict(os.environ, CREW_AGENT_NAME="pm-x"), self.assertRaisesRegex(crew.Fail, "quem junta PR é o chief"):
            self.pedir()
        self.assertEqual(self.mesclar.fichas(), [])


class VigiaJunta(VigiaCase):
    def test_a_rodada_do_vigia_anda_a_fila_de_merge(self):
        rodadas = []
        self.crew.module("crew_mesclar").rodada = lambda: rodadas.append(1)
        self.rodada()
        self.assertTrue(rodadas)


del VigiaCase


if __name__ == "__main__":
    unittest.main()
