import io
import json
import os
import types
import unittest
from unittest import mock

from scripts.test_crew_vigia import VigiaCase

PARADA = dict(kind="stopped", worker="pc-job", at="2026-12-09T10:00:00-03:00", cause="disco")


def evento(kind, **campos):
    return dict(dict(kind=kind, worker="pc-job", at="2026-12-09T10:00:00-03:00"), **campos)


class Receptor(VigiaCase):
    def setUp(self):
        super().setUp()
        self.maquinas = self.crew.module("crew_maquinas")

    def empurrar(self, eventos=(), desde=0, maquina="pc", **extra):
        eventos = list(eventos)
        pacote = dict(maquina=maquina, desde=desde, total=desde + len(eventos), eventos=eventos, abertos=["pc-job"], workers={})
        with mock.patch("sys.stdin", io.StringIO(json.dumps(dict(pacote, **extra)))):
            return self.maquinas.receber(types.SimpleNamespace(maquina=maquina))

    def da_maquina(self, kind=None):
        return [e for e in self.events() if e.get("maquina") == "pc" and kind in (None, e["kind"])]

    def paradas_avisadas(self):
        return [a for a in self.avisos() if "parou, causa" in a]


class NenhumParouSePerde(Receptor):
    def test_parada_de_worker_da_maquina_acorda_o_chief_com_a_causa(self):
        self.empurrar([PARADA])
        avisos = self.rodada()
        self.assertEqual(len(avisos), 1)
        self.assertIn("pc-job: parou, causa: disco", avisos[0])

    def test_pacote_repetido_grava_uma_vez_so(self):
        self.empurrar([PARADA])
        resposta = self.empurrar([PARADA])
        self.assertEqual(len(self.da_maquina("stopped")), 1)
        self.assertEqual(resposta["cursor"], 1)
        self.assertEqual(len(self.rodada()), 1)

    def test_maquina_que_cai_e_volta_entrega_o_que_acumulou(self):
        self.empurrar([evento("turn_ended", turns=1)])
        segunda = evento("stopped", worker="pc-a", cause="disco")
        terceira = evento("stopped", worker="pc-b", cause="rede")
        self.clock.now += 3600
        resposta = self.empurrar([segunda, terceira], desde=1)
        self.assertEqual(resposta["cursor"], 3)
        avisos = " ".join(self.rodada())
        self.assertIn("pc-a: parou, causa: disco", avisos)
        self.assertIn("pc-b: parou, causa: rede", avisos)

    def test_maquina_que_reenvia_tudo_do_zero_nao_duplica(self):
        self.empurrar([PARADA, evento("turn_ended", turns=2)])
        resposta = self.empurrar([PARADA, evento("turn_ended", turns=2), dict(PARADA, worker="pc-b")])
        self.assertEqual(resposta["cursor"], 3)
        self.assertEqual([e["posicao"] for e in self.da_maquina()], [0, 1, 2])

    def test_buraco_nada_grava_e_o_cursor_diz_de_onde_reenviar(self):
        self.empurrar([PARADA])
        resposta = self.empurrar([evento("stopped", worker="pc-b", cause="disco")], desde=5)
        self.assertEqual((resposta["cursor"], resposta["gravados"]), (1, 0))
        resposta = self.empurrar([evento("stopped", worker="pc-b", cause="disco")], desde=1)
        self.assertEqual((resposta["cursor"], resposta["gravados"]), (2, 1))

    def test_pacote_pela_metade_do_cursor_nao_perde_o_que_vem_depois(self):
        self.empurrar([PARADA, evento("turn_ended", turns=2)])
        resposta = self.empurrar([evento("turn_ended", turns=2), dict(PARADA, worker="pc-b")], desde=1)
        self.assertEqual(resposta["cursor"], 3)
        self.assertEqual([e["worker"] for e in self.da_maquina("stopped")], ["pc-job", "pc-b"])

    def test_maquina_com_a_pasta_de_estado_refeita_avisa_o_chief(self):
        self.empurrar([PARADA, PARADA])
        resposta = self.empurrar([], desde=0, total=0)
        self.assertTrue(resposta["reiniciou"])
        self.assertIn("perdeu o histórico", " ".join(self.rodada()))
        self.assertEqual(self.empurrar([PARADA])["cursor"], 1)

    def test_maquina_refeita_entrega_a_parada_que_veio_no_pacote(self):
        self.empurrar([PARADA, PARADA, PARADA])
        self.rodada()
        resposta = self.empurrar([evento("stopped", worker="pc-novo", cause="disco")])
        self.assertEqual((resposta["cursor"], resposta["gravados"], resposta["reiniciou"]), (1, 1, True))
        avisos = " ".join(self.rodada())
        self.assertIn("pc-novo: parou, causa: disco", avisos)
        self.assertIn("perdeu o histórico", avisos)
        self.assertEqual(self.empurrar([evento("turn_ended")], desde=1)["gravados"], 1)

    def test_log_novo_do_tamanho_do_antigo_tambem_conta_como_refeito(self):
        self.empurrar([PARADA], log="log-a")
        self.rodada()
        x, y = evento("stopped", worker="pc-x", cause="disco"), evento("stopped", worker="pc-y", cause="rede")
        resposta = self.empurrar([x, y], log="log-b")
        self.assertEqual((resposta["cursor"], resposta["gravados"], resposta["reiniciou"]), (2, 2, True))
        avisos = " ".join(self.rodada())
        self.assertIn("pc-x: parou, causa: disco", avisos)
        self.assertIn("pc-y: parou, causa: rede", avisos)
        self.assertIn("perdeu o histórico", avisos)

    def test_mesmo_log_reenviado_nao_conta_como_refeito(self):
        self.empurrar([PARADA], log="log-a")
        resposta = self.empurrar([PARADA, evento("turn_ended")], log="log-a")
        self.assertEqual((resposta["gravados"], resposta["reiniciou"]), (1, False))

    def test_receptor_ocupado_diz_o_cursor_e_nao_grava(self):
        self.empurrar([PARADA])
        with self.maquinas.trava("pc") as livre:
            self.assertTrue(livre)
            resposta = self.empurrar([dict(PARADA, worker="pc-b")], desde=1)
        self.assertEqual((resposta["ocupado"], resposta["cursor"]), (True, 1))
        self.assertEqual(len(self.da_maquina("stopped")), 1)


class QuemEntra(Receptor):
    def test_pedido_da_maquina_nao_entra_no_log_da_vps(self):
        resposta = self.empurrar([evento("decision_needed", id="D1", question="q"), evento("question_for_chief", id="P1", question="q"), PARADA])
        self.assertEqual(resposta["cursor"], 3)
        self.assertEqual([e["kind"] for e in self.da_maquina()], ["stopped"])

    def test_pedido_da_maquina_chega_na_vps_com_o_motivo_de_login_mudou(self):
        base = dict(para="dono", worker="pc-job", repo="home", recommend="r", status="open")
        pedidos = [dict(base, id="D1", question="com", login_mudou="a senha foi trocada ontem"), dict(base, id="D2", question="sem")]
        self.empurrar([], pedidos=pedidos)
        vistos = {d["question"]: d for d in self.crew.decisions().values()}
        self.assertEqual(vistos["[pc] com"]["login_mudou"], "a senha foi trocada ontem")
        self.assertNotIn("login_mudou", vistos["[pc] sem"])

    def test_pacote_de_outra_maquina_ou_torto_e_recusado(self):
        for torto in ("nao e json", json.dumps([1]), json.dumps(dict(maquina="mac", desde=0, total=0, eventos=[])),
                      json.dumps(dict(maquina="pc", desde=0, total=0, eventos=[dict(sem="kind")]))):
            with mock.patch("sys.stdin", io.StringIO(torto)):
                with self.assertRaises(self.crew.Fail):
                    self.maquinas.receber(types.SimpleNamespace(maquina="pc"))

    def test_estado_dos_workers_fica_guardado_com_relatorio_cortado(self):
        workers = {"pc-job": dict(meta=dict(name="pc-job"), state=dict(state="idle"), relatorio="x" * 100000), "../fora": dict(meta={})}
        self.empurrar([], workers=workers)
        with open(os.path.join(self.state, "_maquinas", "pc", "workers.json"), encoding="utf-8") as f:
            guardado = json.load(f)
        self.assertEqual(list(guardado), ["pc-job"])
        self.assertEqual(len(guardado["pc-job"]["relatorio"]), self.maquinas.RELATORIO_MAXIMO)


class MaquinaMuda(Receptor):
    def avisos_de_silencio(self):
        return [a for a in self.avisos() if "não manda o estado" in a]

    def test_maquina_com_worker_aberto_que_para_de_empurrar_acorda_o_chief(self):
        self.empurrar([])
        self.assertEqual(self.rodada(9), [])
        avisos = self.rodada(2)
        self.assertEqual(len(avisos), 1)
        self.assertIn("pc: não manda o estado há 11 min (workers abertos lá: pc-job)", avisos[0])

    def test_o_aviso_de_silencio_nao_se_repete(self):
        self.empurrar([])
        self.rodada(11)
        self.rodada(30)
        self.assertEqual(len(self.avisos_de_silencio()), 1)
        self.assertEqual(self.kinds().count("maquina_muda"), 1)

    def test_maquina_sem_worker_aberto_pode_ficar_calada(self):
        self.empurrar([], abertos=[])
        self.assertEqual(self.rodada(120), [])

    def test_maquina_que_nunca_empurrou_nao_e_muda(self):
        self.assertEqual(self.rodada(120), [])

    def test_quando_volta_o_chief_fica_sabendo_e_o_silencio_rearma(self):
        self.empurrar([])
        self.rodada(11)
        self.empurrar([])
        self.assertIn("pc: voltou a mandar o estado", " ".join(self.rodada(1)))
        self.assertEqual(len(self.avisos_de_silencio()), 1)
        self.rodada(11)
        self.assertEqual(len(self.avisos_de_silencio()), 2)
        self.assertEqual(self.kinds().count("maquina_muda"), 2)

    def test_parada_que_a_maquina_guardou_chega_depois_do_silencio(self):
        self.empurrar([])
        self.rodada(11)
        self.empurrar([PARADA], desde=0, total=1)
        avisos = " ".join(self.rodada(1))
        self.assertIn("voltou a mandar", avisos)
        self.assertIn("pc-job: parou, causa: disco", avisos)


if __name__ == "__main__":
    unittest.main()
