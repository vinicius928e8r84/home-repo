import contextlib
import io
import json
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

from scripts import crew, crew_pasta
from scripts.test_crew import CHIEF
from scripts.test_crew_vigia import VigiaCase

SHA = "c48322ea675c5b02f3ab1cc59467dc8a67de1c9b"
OUTRO = "b8fa4f887714434d1f0efece1d550bf4e9b0374f"
PR = "dono/perpetualminer#1205"


def check(nome, conclusao, execucao=1, fim=""):
    return dict(__typename="CheckRun", name=nome, status="COMPLETED" if conclusao else "IN_PROGRESS", conclusion=conclusao, completedAt=fim,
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
        self.refaz = True
        self.chamadas = []
        self.avisos = []
        self.agora = 1_000_000.0
        self.ligado = []
        self.trocar(crew.module("crew_fila"), "ligar_o_vigia", lambda: self.ligado.append(1))
        self.trocar(self.mesclar.subprocess, "run", self.gh)
        self.trocar(crew, "tell_chief", lambda _pane, texto: self.avisos.append(texto))
        self.trocar(crew.module("crew_conversa"), "chief_pane", lambda: "w1:p1")
        self.trocar(crew, "time", types.SimpleNamespace(time=lambda: self.agora))
        self.trocar(crew, "load", lambda _nome: {"PerpetualMiner": {"remote": "https://github.com/dono/PerpetualMiner.git"}})

    def trocar(self, onde, nome, valor):
        troca = mock.patch.object(onde, nome, valor)
        troca.start()
        self.addCleanup(troca.stop)

    def gh(self, comando, **_):
        if comando[1] == "run":
            return self.gh_run(comando)
        self.assertEqual((comando[:2], comando[3:6]), (["gh", "pr"], ["1205", "-R", "dono/perpetualminer"]))
        if self.fora:
            raise subprocess.TimeoutExpired(comando, 60)
        acao = comando[2]
        if acao != "view":
            self.chamadas.append([acao, *comando[6:]])
        if acao == "merge" and self.junta and not self.recusa:
            self.pr["state"] = "MERGED"
        recusou = acao == "merge" and self.recusa
        return types.SimpleNamespace(returncode=1 if recusou else 0, stdout=json.dumps(self.pr) if acao == "view" else "", stderr=self.recusa or "")

    def gh_run(self, comando):
        self.assertEqual((comando[2], comando[4:]), ("rerun", ["-R", "dono/perpetualminer"]))
        self.chamadas.append(["rerun", comando[3]])
        if self.refaz:
            velho = next(c for c in self.pr["statusCheckRollup"] if "/runs/%s/" % comando[3] in c["detailsUrl"])
            velho.update(status="IN_PROGRESS", conclusion="")
        return types.SimpleNamespace(returncode=0 if self.refaz else 1, stdout="", stderr="")

    def terminar_de_novo(self, conclusao, execucao):
        velho = next(c for c in self.pr["statusCheckRollup"] if "/runs/%d/" % execucao in c["detailsUrl"])
        velho.update(status="COMPLETED", conclusion=conclusao, completedAt="2026-12-25T20:00:00Z")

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
                self.pr["statusCheckRollup"] = [check("Freios da máquina", conclusao, 51592674281), check("Freios da máquina", "SUCCESS", 9), check("Freios", "SUCCESS")]
                self.pedir()
                self.rodadas(0, 4)
                self.assertEqual(self.avisos, [])
                self.rodadas(1)
                self.assertEqual(self.chamadas, [])
                self.assertIn("NÃO mesclada: check vermelho ou cancelado em Freios da máquina (execução 51592674281). Se for", self.avisos[0])
                self.assertIn("gh run rerun", self.avisos[0])
                self.assertEqual(self.mesclar.pedidos(), [])

    def com_registro_velho(self, *velhas):
        self.pr["statusCheckRollup"] = [check("Freios", "SUCCESS"), *(check("Registro da PR", "FAILURE", v, "2026-12-25T10:00:00Z") for v in velhas),
                                        check("Registro da PR", "SUCCESS", 99, "2026-12-25T12:00:00Z")]
        self.pedir()

    def test_registro_velho_vermelho_com_verde_mais_novo_roda_de_novo_e_junta(self):
        self.com_registro_velho(11, 12)
        self.rodadas(1, 1)
        self.assertEqual(self.chamadas, [["rerun", "11"]])
        self.terminar_de_novo("SUCCESS", 11)
        self.rodadas(1, 1)
        self.assertEqual(self.chamadas, [["rerun", "11"], ["rerun", "12"]])
        self.terminar_de_novo("SUCCESS", 12)
        self.pr["mergeStateStatus"] = "CLEAN"
        self.rodadas(1)
        self.assertEqual(self.chamadas[2:], [["merge", "--merge", "--match-head-commit", SHA]])
        self.assertEqual(self.avisos, ["[time] PR %s: MESCLADA." % PR])

    def test_registro_que_falha_de_novo_nao_roda_a_terceira_vez(self):
        self.com_registro_velho(11)
        self.rodadas(1)
        self.terminar_de_novo("FAILURE", 11)
        self.rodadas(1, 6)
        self.assertEqual(self.chamadas, [["rerun", "11"]])
        self.assertIn("NÃO mesclada: check vermelho ou cancelado em Registro da PR (execução 11)", self.avisos[0])

    def test_gh_que_recusa_rodar_de_novo_cai_no_aviso_de_sempre(self):
        self.refaz = False
        self.com_registro_velho(11)
        self.rodadas(1, 1, 6)
        self.assertEqual(self.chamadas, [["rerun", "11"]])
        self.assertIn("gh run rerun", self.avisos[0])

    def test_registro_vermelho_sem_verde_mais_novo_nao_roda_de_novo(self):
        depois = check("Registro da PR", "FAILURE", 11, "2026-12-25T13:00:00Z")
        for antes in ([], [check("Registro da PR", "SUCCESS", 9, "2026-12-25T12:00:00Z")]):
            with self.subTest(len(antes)):
                self.avisos.clear()
                self.pr["statusCheckRollup"] = [*antes, depois]
                self.pedir()
                self.rodadas(1, 6)
                self.assertEqual(self.chamadas, [])
                self.assertIn("NÃO mesclada: check vermelho", self.avisos[0])

    def test_outro_check_vermelho_nao_roda_de_novo(self):
        self.pr["statusCheckRollup"] = [check("Freios", "FAILURE", 11, "2026-12-25T10:00:00Z"), check("Freios", "SUCCESS", 12, "2026-12-25T12:00:00Z")]
        self.pedir()
        self.rodadas(1, 6)
        self.assertEqual(self.chamadas, [])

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
        self.assertEqual(self.mesclar.pedidos(), [])

    def durante_a_leitura(self, acao, depois_de="view"):
        def gh(comando, **kw):
            feito = self.gh(comando, **kw)
            if comando[2] == depois_de:
                self.mesclar.subprocess.run = self.gh
                acao()
            return feito

        self.mesclar.subprocess.run = gh

    def test_cancelar_durante_a_rodada_nao_junta_nem_volta_para_a_fila(self):
        for estado in ("CLEAN", "BLOCKED"):
            with self.subTest(estado):
                self.pr["mergeStateStatus"] = "BLOCKED"
                self.pedir()
                self.pr["mergeStateStatus"] = estado
                self.durante_a_leitura(lambda: self.pedir(cancelar=True))
                self.rodadas(1)
                self.assertEqual((self.chamadas, self.avisos, self.mesclar.pedidos()), ([], [], []))

    def test_pedido_novo_durante_a_rodada_nao_e_apagado_com_o_velho(self):
        self.pedir()
        self.pr["headRefOid"] = OUTRO
        self.durante_a_leitura(lambda: self.pedir(OUTRO))
        self.rodadas(1)
        self.assertEqual(self.avisos, [])
        self.pr["mergeStateStatus"] = "CLEAN"
        self.rodadas(1)
        self.assertEqual(self.chamadas, [["merge", "--merge", "--match-head-commit", OUTRO]])

    def test_cancelar_durante_o_merge_espera_e_nao_diz_cancelado(self):
        self.pedir()
        self.pr["mergeStateStatus"] = "CLEAN"
        self.trocar(crew.module("crew_fila"), "ESPERA_DA_TRAVA_SEGUNDOS", 0.1)
        respostas = []

        def cancelar():
            try:
                respostas.append(self.pedir(cancelar=True))
            except crew.Fail as e:
                respostas.append(e.error)

        self.durante_a_leitura(cancelar, depois_de="merge")
        self.rodadas(1)
        self.assertIn("trancados", respostas[0])
        self.assertIn("MESCLADA", self.avisos[0])

    def test_outro_commit_que_entrou_nao_vira_mesclada(self):
        self.pedir()
        self.pr.update(state="MERGED", headRefOid=OUTRO)
        self.rodadas(1)
        self.assertNotIn("MESCLADA", self.avisos[0])
        self.assertIn("OUTRO commit, b8fa4f88, e não o c48322ea", self.avisos[0])

    def test_outro_commit_que_entra_na_hora_do_merge_nao_vira_mesclada(self):
        self.pedir()
        self.pr["mergeStateStatus"] = "CLEAN"
        self.junta = False
        self.durante_a_leitura(lambda: self.pr.update(state="MERGED", headRefOid=OUTRO), depois_de="merge")
        self.rodadas(1)
        self.assertIn("OUTRO commit", self.avisos[0])

    def test_so_junta_em_clean(self):
        self.pedir()
        for estado in ("UNSTABLE", "BLOCKED", "UNKNOWN", "HAS_HOOKS"):
            self.pr["mergeStateStatus"] = estado
            self.rodadas(1)
        self.assertEqual(self.chamadas, [])

    def test_duas_horas_avisam_mesmo_com_o_gh_fora_do_ar(self):
        self.pedir()
        self.fora = True
        self.agora += 119 * 60
        self.assertIn("não respondeu", self.mesclar.rodada())
        self.assertEqual(self.avisos, [])
        self.rodadas(1, 1)
        self.assertEqual(len(self.avisos), 1)
        self.assertIn("depois de 120 min sem confirmar o merge: o gh não respondeu", self.avisos[0])
        self.assertEqual(self.mesclar.pedidos(), [])

    def test_ficha_estragada_e_erro_de_disco_viram_erro_sem_parar_os_outros(self):
        self.pedir()
        self.pr["mergeStateStatus"] = "CLEAN"
        for nome, texto in (("a-cortada", "{"), ("b-sem-campos", "{}"), ("c-lista", "[1]")):
            with open(os.path.join(self.mesclar.pasta(), nome + ".json"), "w", encoding="utf-8") as f:
                f.write(texto)
        erro = self.mesclar.rodada()
        for nome in ("a-cortada", "b-sem-campos", "c-lista"):
            self.assertIn(nome, erro)
        self.assertIn("MESCLADA", self.avisos[0])
        self.pr.update(state="OPEN", mergeStateStatus="BLOCKED")
        self.pedir()
        with mock.patch.object(crew, "write_text", side_effect=OSError("disco cheio")):
            self.assertIn("disco cheio", self.mesclar.rodada())

    def test_o_pedido_liga_o_vigia(self):
        self.pedir()
        self.assertEqual(self.ligado, [1])


class VigiaJunta(VigiaCase):
    def test_a_rodada_do_vigia_anda_a_fila_de_merge(self):
        rodadas = []
        self.crew.module("crew_mesclar").rodada = lambda: rodadas.append(1)
        self.rodada()
        self.assertTrue(rodadas)

    def test_erro_da_fila_de_merge_vai_para_o_log_do_vigia(self):
        self.crew.module("crew_mesclar").rodada = lambda: "não li a PR x"
        log = io.StringIO()
        with mock.patch.object(contextlib, "redirect_stdout", lambda _: contextlib.nullcontext()), mock.patch.object(sys, "stdout", log):
            self.rodada()
        self.assertIn(json.dumps(dict(ok=False, step="mesclar", error="não li a PR x")), log.getvalue().splitlines())

    def test_pedido_na_fila_mantem_o_vigia_de_pe(self):
        os.makedirs(os.path.join(self.state, "_mesclar"))
        with open(os.path.join(self.state, "_mesclar", "x-1.json"), "w", encoding="utf-8") as f:
            f.write("{")
        self.crew.module("crew_mesclar").rodada = lambda: self.clock.__setattr__("now", self.clock.now + 700)
        self.crew.watcher_alive = lambda: False
        self.assertNotIn("stopped", self.vigiar_ate(3))
        self.ligados = []
        self.crew.start_watcher = lambda chief: self.ligados.append(chief) or setattr(self.crew, "watcher_alive", lambda: True)
        self.crew.my_pane = lambda _: CHIEF
        self.assertTrue(self.crew.module("crew_coracao").guardar(15)["revived"])
        self.crew.watcher_alive = lambda: False
        with mock.patch.dict(os.environ, HERDR_PANE_ID=CHIEF):
            self.crew.ensure_watcher()
        self.assertEqual(len(self.ligados), 2)

    def vigiar_ate(self, voltas):
        args = types.SimpleNamespace(chief=CHIEF, every=0, stall=20, unstarted=4, rounds=voltas)
        with contextlib.redirect_stdout(io.StringIO()):
            return self.crew.watch_loop(args, lambda _: None, lambda: None)


del VigiaCase


if __name__ == "__main__":
    unittest.main()
