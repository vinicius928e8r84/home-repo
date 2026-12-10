import contextlib
import datetime
import io
import json
import os
import types
import unittest
from unittest import mock

from scripts.test_crew import CHIEF
from scripts.test_crew_vigia import VigiaCase

GLOBAIS = {"STATE": "", "EVENTS": "events.jsonl", "CURSOR": "events.cursor", "HEARTBEAT": "watch.heartbeat",
           "DECISIONS": "decisions.jsonl", "NOTIFIED": "notify.cursor"}
SEM_ESPACO = dict(type="error", message="ENOSPC: no space left on device, write")


class MaquinaEmpurra(VigiaCase):
    def setUp(self):
        super().setUp()
        self.vps = os.path.join(self.tmp, "vps")
        os.makedirs(self.vps)
        with open(os.path.join(self.vps, "notify.cursor"), "w") as f:
            f.write("0")
        self.rede_caiu = False
        self.pacotes = []
        self.empurrar = self.crew.module("time_empurrar")
        os.environ["CREW_CHIEF_EM"] = "vps"
        self.addCleanup(os.environ.pop, "CREW_CHIEF_EM", None)
        mock.patch.object(self.empurrar, "enviar", self.enviar).start()
        mock.patch.object(self.empurrar, "INTERVALO", 0).start()
        self.lugar = "pc"
        mock.patch.object(self.crew.module("time_recursos"), "aqui", lambda: self.lugar).start()
        self.addCleanup(mock.patch.stopall)

    @contextlib.contextmanager
    def na_vps(self):
        antes = {nome: getattr(self.crew, nome) for nome in GLOBAIS}
        for nome, arquivo in GLOBAIS.items():
            setattr(self.crew, nome, os.path.join(self.vps, arquivo) if arquivo else self.vps)
        with mock.patch.dict(os.environ, {"CREW_STATE_DIR": self.vps, "CREW_CHIEF_AQUI": os.environ.get("CREW_CHIEF_AQUI", "1")}):
            os.environ.pop("CREW_CHIEF_EM", None)
            self.lugar = "vps"
            try:
                yield
            finally:
                os.environ["CREW_CHIEF_EM"] = "vps"
                self.lugar = "pc"
                for nome, valor in antes.items():
                    setattr(self.crew, nome, valor)

    def enviar(self, pacote):
        if self.rede_caiu:
            raise OSError("ssh: connect to host vps: Network is unreachable")
        self.pacotes.append(pacote)
        with self.na_vps(), mock.patch("sys.stdin", io.StringIO(json.dumps(pacote))):
            return self.crew.module("time_maquinas").receber(types.SimpleNamespace(maquina="pc"))

    def vigia_da_vps(self, minutos=1):
        self.clock.now += minutos * 60
        with self.na_vps(), contextlib.redirect_stdout(io.StringIO()):
            self.crew.module("time_vigia").rodada(CHIEF)
        caixa = os.path.join(self.vps, "_chief", "chief.inbox")
        if not os.path.exists(caixa):
            return []
        with open(caixa, encoding="utf-8") as f:
            return [linha for linha in f.read().splitlines() if not linha.startswith("[resumo]")]

    def parar(self, meta):
        with open(meta["state_file"], "w", encoding="utf-8") as f:
            json.dump(dict(state="idle", turns=2, pid=os.getpid(), outcome=SEM_ESPACO, at=datetime.datetime.now(datetime.timezone.utc).isoformat()), f)

    def eventos_na_vps(self, kind):
        with open(os.path.join(self.vps, "events.jsonl"), encoding="utf-8") as f:
            return [e for e in map(json.loads, f) if e["kind"] == kind]


class NenhumParouSePerde(MaquinaEmpurra):
    def test_a_parada_no_pc_acorda_o_chief_na_vps_com_a_causa(self):
        self.parar(self.add_worker("pc-job"))
        self.watch()
        self.assertEqual(self.told_chief(), [])
        avisos = self.vigia_da_vps()
        self.assertEqual(len(avisos), 1)
        self.assertIn("pc-job: parou, causa: disco", avisos[0])

    def test_sem_rede_o_pc_guarda_e_reenvia_tudo_quando_volta(self):
        primeiro, segundo = self.add_worker("pc-a", pane="w4:p1"), self.add_worker("pc-b", pane="w4:p2")
        self.watch()
        self.rede_caiu = True
        self.parar(primeiro)
        self.watch()
        self.parar(segundo)
        self.watch()
        self.assertEqual(self.vigia_da_vps(5), [])
        self.rede_caiu = False
        self.watch()
        self.assertEqual(sorted(e["worker"] for e in self.eventos_na_vps("stopped")), ["pc-a", "pc-b"])
        avisos = " ".join(self.vigia_da_vps())
        self.assertIn("pc-a: parou, causa: disco", avisos)
        self.assertIn("pc-b: parou, causa: disco", avisos)

    def test_pc_mudo_acorda_o_chief_e_a_parada_guardada_chega_depois(self):
        meta = self.add_worker("pc-job")
        self.watch()
        self.rede_caiu = True
        self.parar(meta)
        self.watch()
        self.assertIn("pc: não manda o estado há 11 min (workers abertos lá: pc-job)", " ".join(self.vigia_da_vps(11)))
        self.rede_caiu = False
        self.watch()
        avisos = " ".join(self.vigia_da_vps())
        self.assertIn("pc: voltou a mandar o estado", avisos)
        self.assertIn("pc-job: parou, causa: disco", avisos)

    def test_cada_evento_vai_uma_vez_so(self):
        self.parar(self.add_worker("pc-job"))
        self.watch(rounds=3)
        self.assertEqual(len(self.eventos_na_vps("stopped")), 1)
        self.assertEqual([p["desde"] for p in self.pacotes], [0, 2, 2])

class LogDaMaquinaDanificado(MaquinaEmpurra):
    def escrever(self, bruto):
        with open(self.crew.EVENTS, "ab") as f:
            f.write(bruto)

    def test_linha_ilegivel_no_log_do_pc_nao_derruba_o_vigia_da_vps(self):
        self.escrever(b"{quebrada\n")
        self.parar(self.add_worker("pc-job"))
        self.watch()
        avisos = self.vigia_da_vps()
        self.assertEqual(len(avisos), 1)
        self.assertIn("pc-job: parou, causa: disco", avisos[0])
        self.assertEqual(self.eventos_na_vps("linha_ilegivel"), [])

    def test_linha_ilegivel_nao_desloca_o_que_vem_depois(self):
        self.parar(self.add_worker("pc-a", pane="w4:p1"))
        self.watch()
        self.escrever(b"{quebrada\n")
        self.parar(self.add_worker("pc-b", pane="w4:p2"))
        self.watch(rounds=2)
        self.assertEqual(sorted(e["worker"] for e in self.eventos_na_vps("stopped")), ["pc-a", "pc-b"])

    def test_linha_pela_metade_no_fim_do_log_espera_ela_se_completar(self):
        meia = json.dumps(dict(at="2026-01-01T00:00:00Z", kind="stopped", worker="pc-meio", cause="disco"))
        self.escrever(meia[:-1].encode("utf-8"))
        self.watch()
        self.assertEqual(self.pacotes[-1]["total"], self.empurrar.pacote({})["total"])
        self.assertNotIn("pc-meio", json.dumps(self.pacotes[-1]["eventos"]))
        self.escrever(meia[-1:].encode("utf-8") + b"\n")
        self.watch()
        self.assertEqual([e["worker"] for e in self.eventos_na_vps("stopped")], ["pc-meio"])
        self.assertIn("pc-meio: parou, causa: disco", " ".join(self.vigia_da_vps()))

    def test_linha_cortada_no_meio_de_uma_letra_nao_derruba_o_pacote(self):
        self.escrever('{"kind": "stopped", "worker": "pc-ç'.encode("utf-8")[:-1])
        self.assertEqual(self.empurrar.pacote({})["total"], 0)


class LogRefeito(MaquinaEmpurra):
    def test_pc_com_o_log_refeito_entrega_as_paradas_do_log_novo(self):
        self.parar(self.add_worker("pc-job"))
        self.watch(rounds=3)
        os.remove(self.crew.EVENTS)
        self.crew.emit("stopped", "pc-x", cause="disco")
        self.crew.emit("stopped", "pc-y", cause="rede")
        self.empurrar.rodada()
        avisos = " ".join(self.vigia_da_vps())
        self.assertIn("pc-x: parou, causa: disco", avisos)
        self.assertIn("pc-y: parou, causa: rede", avisos)
        self.assertIn("perdeu o histórico", avisos)

    def test_primeira_linha_pela_metade_nao_conta_como_log_refeito(self):
        with open(self.crew.EVENTS, "wb") as f:
            f.write(b'{"kind": "spaw')
        self.watch()
        with open(self.crew.EVENTS, "ab") as f:
            f.write(b'ned", "worker": "pc-a"}\n')
        self.watch()
        self.assertEqual(self.eventos_na_vps("maquina_reiniciada"), [])
        self.assertEqual([p["log"] for p in self.pacotes][0], None)


class OQueVai(MaquinaEmpurra):
    def test_o_pacote_leva_o_estado_e_o_relatorio_dos_workers_abertos(self):
        meta = self.add_worker("pc-job")
        with open(meta["report"], "w", encoding="utf-8") as f:
            f.write("feito")
        self.watch()
        with open(os.path.join(self.vps, "_maquinas", "pc", "workers.json"), encoding="utf-8") as f:
            guardado = json.load(f)
        self.assertEqual(guardado["pc-job"]["relatorio"], "feito")
        self.assertEqual(guardado["pc-job"]["meta"]["name"], "pc-job")
        self.assertEqual(self.pacotes[-1]["abertos"], ["pc-job"])

    def test_vps_que_recusa_nao_avanca_o_cursor(self):
        self.add_worker("pc-job")
        with mock.patch.object(self.empurrar, "enviar", lambda pacote: dict(ok=False, error="pacote inválido")):
            self.watch()
        self.assertEqual(self.empurrar.pacote({})["desde"], 0)
        self.assertFalse(os.path.exists(self.empurrar.arquivo()))

    def test_sem_o_destino_o_vigia_nao_empurra(self):
        os.environ.pop("CREW_CHIEF_EM")
        self.parar(self.add_worker("pc-job"))
        self.watch()
        self.assertEqual(self.pacotes, [])
        self.assertEqual(len(self.told_chief()), 1)


class UmEnvioPorMinuto(MaquinaEmpurra):
    def setUp(self):
        super().setUp()
        mock.patch.object(self.empurrar, "INTERVALO", 60).start()

    def voltas(self, quantas, segundos=20):
        for _ in range(quantas):
            self.watch()
            self.clock.now += segundos

    def test_o_pc_empurra_uma_vez_por_minuto_e_nao_a_cada_volta_de_20_s(self):
        self.add_worker("pc-job")
        self.voltas(3)
        self.assertEqual(len(self.pacotes), 1)
        self.voltas(3)
        self.assertEqual(len(self.pacotes), 2)

    def test_envio_que_falhou_espera_o_minuto_como_os_outros(self):
        self.add_worker("pc-job")
        self.rede_caiu = True
        self.voltas(1)
        self.rede_caiu = False
        self.voltas(2)
        self.assertEqual(self.pacotes, [])
        self.voltas(1)
        self.assertEqual(len(self.pacotes), 1)


if __name__ == "__main__":
    unittest.main()
