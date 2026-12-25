import hashlib
import json
import os
import unittest
from unittest import mock

from scripts.test_crew import CrewCase, minutes_ago, utc_minutes_ago

LINHA = chr(0x2500) * 12
FAIXA = "%s %s Working %s" % (chr(0x2500) * 2, chr(0x280b), LINHA)
RODAPE = "\n\n%s\n~\\worktrees\\Test-job (pi/job)\n" % LINHA


def rodando(comando):
    return "\n $ %s (timeout 2000s)\n\n Elapsed 25m 16s\n\n\n%s%s" % (comando, FAIXA, RODAPE)


def rodando_com_saida(comando, saida):
    return "\n $ %s\n\n %s\n\n Elapsed 25m 16s\n\n\n%s%s" % (comando, "\n ".join(saida), FAIXA, RODAPE)


def terminado(comando):
    return "\n $ %s\n\n Took 4.1s\n\n\n%s%s" % (comando, FAIXA, RODAPE)


OCIOSA = "\n Feito. O relatório está pronto.\n\n%s\n%s%s" % (LINHA, LINHA, RODAPE)


class Parado(CrewCase):
    def parado_com_a_tela(self, tela, relatorio=False):
        meta = self.add_worker(at=utc_minutes_ago(30))
        if relatorio:
            with open(meta["report"], "w") as f:
                f.write("pronto")
        self.herdr.screen = tela
        marca = hashlib.sha1(self.crew.progress_mark(meta).encode()).hexdigest()
        with open(os.path.join(self.state, "t-job", "watch.json"), "w") as f:
            json.dump(dict(progress=dict(mark=marca, at=minutes_ago(25))), f)
        return self.crew.snapshot(meta, False, 20)["stalled"]

    def test_laco_de_espera_do_ci_nao_e_parado(self):
        comando = 'for i in $(seq 1 40); do h=$(gh pr view 844 --json mergeable); [ "$h" = ok ] && break; sleep 45; done'
        self.assertFalse(self.parado_com_a_tela(rodando(comando)))

    def test_gh_pr_checks_watch_nao_e_parado(self):
        self.assertFalse(self.parado_com_a_tela(rodando("gh pr checks 21 --watch")))

    def test_esperar_o_dono_na_pagina_do_lavish_nao_e_parado(self):
        self.assertFalse(self.parado_com_a_tela(rodando("npx -y lavish-axi poll .lavish/plano.html 2>&1 | tail -25")))

    def test_espera_que_ja_imprimiu_algo_nao_e_parada(self):
        saida = ["... (12 earlier lines, ctrl+o to expand)", "build  pending  0", "test   pending  0"]
        self.assertFalse(self.parado_com_a_tela(rodando_com_saida("gh pr checks 21 --watch", saida)))

    def test_comando_travado_com_saida_continua_parado(self):
        self.assertTrue(self.parado_com_a_tela(rodando_com_saida("python -m unittest discover", ["Ran 3 tests"])))

    def test_comando_travado_que_nao_e_espera_continua_parado(self):
        self.assertTrue(self.parado_com_a_tela(rodando("python -m unittest discover")))

    def test_espera_que_ja_terminou_continua_parada(self):
        self.assertTrue(self.parado_com_a_tela(terminado("sleep 45")))

    def test_espera_antiga_na_tela_nao_esconde_comando_novo_travado(self):
        tela = terminado("sleep 45") + rodando("python -m unittest discover")
        self.assertTrue(self.parado_com_a_tela(tela))

    def test_ocioso_com_relatorio_pronto_nao_e_parado(self):
        self.assertFalse(self.parado_com_a_tela(OCIOSA, relatorio=True))

    def test_turno_vivo_com_relatorio_continua_parado(self):
        self.assertTrue(self.parado_com_a_tela(rodando("python -m unittest discover"), relatorio=True))

    def test_ocioso_sem_relatorio_continua_parado(self):
        self.assertTrue(self.parado_com_a_tela(OCIOSA))

    def test_tela_ilegivel_com_relatorio_continua_parada(self):
        self.assertTrue(self.parado_com_a_tela("", relatorio=True))


class ParadoSemRelatorio(CrewCase):
    def avisos(self, rodadas=1, minutos=31, **campos):
        meta = self.add_worker(state="idle", turns=3, at=utc_minutes_ago(minutos), **campos)
        self.watch(rounds=rodadas)
        return meta, [e for e in self.events() if e["kind"] == "stalled"]

    def test_parado_ha_31_min_avisa_uma_vez_com_a_ultima_ordem(self):
        for nome, ordem in (("t-job", "primeira"), ("t-job", "sem navegador\naté eu avisar"), ("outro", "de outro")):
            self.crew.emit("told", nome, message=ordem)
        with mock.patch.object(self.crew, "has_own_commit", return_value=False):
            _, avisos = self.avisos(rodadas=3)
        self.assertEqual([(e["minutes"], e["ordem"]) for e in avisos], [(30, "sem navegador até eu avisar")])
        self.assertIn("«sem navegador até eu avisar»", "".join(self.told_chief()))

    def test_parado_ha_pouco_nao_avisa(self):
        with mock.patch.object(self.crew, "has_own_commit", return_value=False):
            self.assertEqual(self.avisos(minutos=29)[1], [])

    def test_quem_entregou_relatorio_ou_tem_commit_nao_avisa(self):
        self.assertEqual(self.avisos()[1], [])
        meta = self.add_worker(state="idle", turns=3, at=utc_minutes_ago(31))
        with open(meta["report"], "w") as f:
            f.write("pronto")
        with mock.patch.object(self.crew, "has_own_commit", return_value=False):
            self.assertFalse(self.crew.snapshot(meta, False, 20)["stalled"])

    def test_prototipo_com_commit_avisa_porque_o_codigo_sem_pr_nao_olha_para_ele(self):
        self.assertEqual(len(self.avisos(type="prototype")[1]), 1)

    def test_falha_ao_ler_as_prs_nao_repete_nem_inventa_o_aviso(self):
        quebrado, inteiro = json.dumps(dict(prs={}, erros={"Test": "sem rede"})), json.dumps(dict(prs={}, erros={}))
        prs = self.crew.module("crew_prs").arquivo()
        os.makedirs(os.path.dirname(prs), exist_ok=True)
        self.crew.write_text(prs, quebrado)
        with mock.patch.object(self.crew, "has_own_commit", return_value=False):
            self.assertEqual(self.avisos()[1], [])
            for leitura in (inteiro, quebrado, inteiro, quebrado, inteiro):
                self.crew.write_text(prs, leitura)
                self.watch()
        self.assertEqual(len([e for e in self.events() if e["kind"] == "stalled"]), 1)

    def test_falha_ao_ler_as_prs_de_um_repo_nao_vale_para_outro(self):
        prs = self.crew.module("crew_prs").arquivo()
        os.makedirs(os.path.dirname(prs), exist_ok=True)
        self.crew.write_text(prs, json.dumps(dict(prs={}, erros={"Outro": "sem rede"})))
        with mock.patch.object(self.crew, "has_own_commit", return_value=False):
            self.assertEqual(len(self.avisos()[1]), 1)

    def test_quem_espera_resposta_ou_tem_pr_nao_avisa(self):
        meta = self.add_worker(state="idle", turns=3, at=utc_minutes_ago(31))
        with mock.patch.object(self.crew, "has_own_commit", return_value=False):
            self.assertTrue(self.crew.snapshot(meta, False, 20)["stalled"])
            with mock.patch.object(self.crew.module("crew_prs"), "com_pr", return_value={"t-job"}):
                self.assertFalse(self.crew.snapshot(meta, False, 20)["stalled"])
            self.crew.log_decision(dict(id="D1", at=minutes_ago(31), worker="t-job", repo="Test", question="q", recommend="r", status="open"))
            self.assertFalse(self.crew.snapshot(meta, False, 20)["stalled"])


class NuncaComecou(CrewCase):
    def tipos(self):
        return [e["kind"] for e in self.events()]

    def watch_com_turnos_antes(self, turnos):
        with open(os.path.join(self.state, "t-job", "watch.json"), "w") as f:
            json.dump(dict(state="idle", turns=turnos), f)
        self.watch()

    def test_worker_parado_em_zero_turnos_alem_do_prazo_acorda(self):
        self.add_worker(state="idle", turns=0, started=minutes_ago(10), at=utc_minutes_ago(10))
        self.watch()
        self.assertIn("never_started", self.tipos())
        self.assertEqual(len(self.told_chief()), 1)

    def test_worker_novo_tem_tempo_para_comecar(self):
        self.add_worker(state="idle", turns=0, started=minutes_ago(1), at=utc_minutes_ago(1))
        self.watch()
        self.assertNotIn("never_started", self.tipos())

    def test_worker_que_rodou_turno_nao_acorda(self):
        self.add_worker(state="idle", turns=2, started=minutes_ago(10), at=utc_minutes_ago(10))
        self.watch()
        self.assertNotIn("never_started", self.tipos())

    def test_relancado_com_session_volta_a_zero_turnos_e_nao_acorda(self):
        self.add_worker(state="idle", turns=0, started=minutes_ago(600), at=utc_minutes_ago(30))
        self.watch_com_turnos_antes(3)
        self.assertNotIn("never_started", self.tipos())

    def test_o_relancado_segue_sem_acordar_nas_rodadas_seguintes(self):
        self.add_worker(state="idle", turns=0, started=minutes_ago(600), at=utc_minutes_ago(30))
        self.watch_com_turnos_antes(3)
        self.watch(rounds=3)
        self.assertNotIn("never_started", self.tipos())

    def test_relancado_que_o_vigia_nunca_viu_com_turno_conta_do_ultimo_inicio_do_pi(self):
        self.add_worker(state="idle", turns=0, started=minutes_ago(600), at=utc_minutes_ago(1))
        self.watch()
        self.assertNotIn("never_started", self.tipos())


if __name__ == "__main__":
    unittest.main()
