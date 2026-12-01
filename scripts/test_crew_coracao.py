import datetime
import json
import os
import time
import types
import unittest

from scripts.test_crew import CrewCase

PID_VIVO = 4242


class Coracao(CrewCase):
    def setUp(self):
        super().setUp()
        self.coracao = self.crew.module("crew_coracao")
        self.coracao.PULSO_SEGUNDOS = 0.05

    def batida(self):
        with open(self.crew.HEARTBEAT, encoding="utf-8") as f:
            return json.load(f)

    def envelhecer(self):
        velho = time.time() - 3600
        os.utime(self.crew.HEARTBEAT, (velho, velho))
        return velho

    def esperar_batida_nova(self, velho):
        limite = time.time() + 5
        while os.path.getmtime(self.crew.HEARTBEAT) <= velho + 1:
            self.assertLess(time.time(), limite, "the thread did not beat")
            time.sleep(0.02)

    def test_a_thread_bate_enquanto_a_volta_demora(self):
        with self.coracao.Coracao("w3:p3"):
            self.esperar_batida_nova(self.envelhecer())
            batida = self.batida()
        self.assertEqual(batida["pid"], os.getpid())
        self.assertEqual(batida["chief"], "w3:p3")
        self.assertIn("volta", batida)

    def test_com_a_volta_travada_a_thread_para_de_bater(self):
        with self.coracao.Coracao("w3:p3") as coracao:
            coracao.volta -= self.coracao.TRAVADO_MINUTOS * 60 + 1
            velho = self.envelhecer()
            time.sleep(0.3)
            self.assertEqual(os.path.getmtime(self.crew.HEARTBEAT), velho)

    def test_ao_sair_o_vigia_cala_e_a_thread_nao_recria_a_batida(self):
        with self.coracao.Coracao("w3:p3") as coracao:
            coracao.calar()
            time.sleep(0.2)
        self.assertFalse(os.path.exists(self.crew.HEARTBEAT))

    def test_o_laco_do_vigia_sai_sem_deixar_a_thread_viva(self):
        self.watch()
        self.assertTrue(os.path.exists(self.crew.HEARTBEAT))
        os.remove(self.crew.HEARTBEAT)
        time.sleep(0.2)
        self.assertFalse(os.path.exists(self.crew.HEARTBEAT))


class GuardaComPidVivo(CrewCase):
    def setUp(self):
        super().setUp()
        self.add_worker()
        self.crew.watcher_alive = lambda: False
        self.religados = []
        self.crew.start_watcher = lambda chief: self.religados.append(chief) or 0
        self.coracao = self.crew.module("crew_coracao")
        self.agora = datetime.datetime.now().astimezone()

    def bater(self, minutos_atras, volta=True):
        marca = (self.agora - datetime.timedelta(minutes=minutos_atras)).isoformat(timespec="seconds")
        batida = dict(at=marca, pid=PID_VIVO, chief="w3:p3", **(dict(volta=marca) if volta else {}))
        os.makedirs(self.state, exist_ok=True)
        with open(self.crew.HEARTBEAT, "w", encoding="utf-8") as f:
            json.dump(batida, f)

    def guardar(self, vivo=True):
        return self.coracao.guardar(15, vivo=lambda pid: vivo and pid == PID_VIVO, agora=self.agora)

    def test_pid_vivo_com_volta_recente_espera_em_vez_de_religar(self):
        self.bater(2)
        resposta = self.guardar()
        self.assertTrue(resposta["ok"])
        self.assertFalse(resposta["revived"])
        self.assertIn("waiting", resposta["note"])
        self.assertEqual(self.religados, [])

    def test_batida_antiga_sem_volta_usa_a_hora_da_batida(self):
        self.bater(2, volta=False)
        self.assertFalse(self.guardar()["revived"])
        self.assertEqual(self.religados, [])

    def test_pid_vivo_com_volta_parada_e_a_trava_presa_reprova_como_travado(self):
        self.bater(self.coracao.TRAVADO_MINUTOS + 5)
        with open(os.path.join(self.state, "watch.lock"), "a+b") as do_vigia:
            self.assertTrue(self.crew.module("crew_fila").tentar_travar(do_vigia))
            with self.assertRaises(self.crew.Fail) as caiu:
                self.guardar()
        self.assertIn("stuck", caiu.exception.error)
        self.assertEqual(self.religados, [])

    def test_pid_vivo_com_volta_parada_sem_a_trava_religa(self):
        self.bater(self.coracao.TRAVADO_MINUTOS + 5)
        with self.assertRaises(self.crew.Fail):
            self.guardar()
        self.assertEqual(self.religados, ["w3:p3"])

    def test_pid_morto_religa(self):
        self.bater(2)
        with self.assertRaises(self.crew.Fail) as caiu:
            self.guardar(vivo=False)
        self.assertEqual(self.religados, ["w3:p3"])
        self.assertIn("wrote no heartbeat", caiu.exception.error)

    def test_o_comando_guard_usa_o_coracao(self):
        self.bater(2)
        self.coracao.guardar = lambda espera: dict(ok=True, espera=espera)
        self.assertEqual(self.crew.cmd_guard(types.SimpleNamespace(wait=15)), dict(ok=True, espera=15))


if __name__ == "__main__":
    unittest.main()
