import contextlib
import io
import json
import os
import subprocess
import types
import unittest
from unittest import mock

from scripts.test_crew import CHIEF
from scripts.test_crew_empurrar import MaquinaEmpurra


class Repasse(MaquinaEmpurra):
    def setUp(self):
        super().setUp()
        self.frota = self.crew.module("crew_frota")
        self.enviados = []
        self.resposta = dict(ok=True)

    def ssh(self, comando, input=None, **_):
        self.enviados.append((comando, json.loads(input)["argv"]))
        return subprocess.CompletedProcess(comando, 0, json.dumps(self.resposta, indent=2), "")

    def na_vps_rodar(self, cmd, **campos):
        local = dict(fn=lambda a: dict(ok=True, local=True))
        padrao = dict(spawn=dict(host=None, request=None, request_file=None, type=None, model=None, done=None, frente=None, context=None,
                                 dry_run=False, start_timeout=90, prompt_timeout=20),
                      read=dict(lines=80), close=dict(force=False), retomar=dict(start_timeout=90, prompt_timeout=20))
        a = types.SimpleNamespace(cmd=cmd, **dict(dict(local, **padrao.get(cmd, {})), **campos))
        with self.na_vps(), mock.patch.object(self.frota.subprocess, "run", self.ssh):
            return self.frota.roteador(a)(a)

    def worker_no_pc(self, nome="pc-job"):
        self.add_worker(nome)
        self.watch()
        os.remove(self.crew.meta_path(nome))


class OChiefNaVpsMandaNaMaquina(Repasse):
    def test_spawn_com_host_pc_vai_pelo_ssh_ao_crew_do_pc(self):
        resposta = self.na_vps_rodar("spawn", repo="home", task="tarefa", host="pc", request="faça x", done="x feito")
        comando, argv = self.enviados[0]
        self.assertEqual(comando[-2:], ["windows-pc", "python %USERPROFILE%/home-repo/scripts/crew.py pela-vps"])
        self.assertEqual(argv[:5], ["spawn", "home", "tarefa", "--host", "local"])
        self.assertIn("faça x", argv)
        self.assertEqual(resposta["maquina"], "pc")

    def test_tell_read_close_e_retomar_de_worker_do_pc_vao_ao_pc(self):
        self.worker_no_pc()
        self.na_vps_rodar("tell", name="pc-job", message="oi")
        self.na_vps_rodar("read", name="pc-job", lines=5)
        self.na_vps_rodar("close", name="pc-job", force=True)
        self.na_vps_rodar("retomar", name="pc-job")
        self.assertEqual([a[:2] for _, a in self.enviados], [["tell", "pc-job"], ["read", "pc-job"], ["close", "pc-job"], ["retomar", "pc-job"]])
        self.assertIn("--force", self.enviados[2][1])

    def test_sem_o_chief_aqui_nada_e_repassado(self):
        with mock.patch.dict(os.environ, {"CREW_CHIEF_AQUI": "0"}):
            self.assertEqual(self.na_vps_rodar("spawn", repo="home", task="t", host="pc"), dict(ok=True, local=True))
            with self.na_vps():
                self.assertEqual(self.frota.local_se_aqui("vps"), "vps")
        self.assertEqual(self.enviados, [])

    def test_worker_da_vps_fica_na_vps(self):
        self.assertEqual(self.na_vps_rodar("tell", name="vps-job", message="oi"), dict(ok=True, local=True))
        self.assertEqual(self.na_vps_rodar("spawn", repo="home", task="t"), dict(ok=True, local=True))
        self.assertEqual(self.enviados, [])

    def test_worker_da_vps_e_o_chief_nao_saem_da_vps(self):
        self.assertIsNone(self.frota.maquina_do_worker("chief"))
        with self.na_vps():
            self.assertEqual(self.frota.local_se_aqui("vps"), "local")
            self.assertIsNone(self.frota.maquina_do_host("vps"))
            self.assertIsNone(self.frota.maquina_do_worker("nao-existe"))

    def test_erro_na_maquina_vira_erro_na_vps(self):
        self.worker_no_pc()
        self.resposta = dict(ok=False, step="tell", error="pane gone")
        with self.assertRaises(self.crew.Fail) as erro:
            self.na_vps_rodar("tell", name="pc-job", message="oi")
        self.assertIn("pc: pane gone", erro.exception.error)


class PedidoDaMaquina(Repasse):
    def pedir(self, para="chief"):
        self.add_worker("pc-job")
        conversa = self.crew.module("crew_conversa")
        local = conversa.register("pc-job", "home", dict(question="qual banco?", recommend="sqlite"), para)
        self.watch()
        return local["id"]

    def test_pergunta_de_worker_do_pc_chega_ao_chief_e_a_resposta_volta_ao_pc(self):
        local = self.pedir()
        avisos = " ".join(self.vigia_da_vps())
        self.assertIn("[pc] qual banco?", avisos)
        with self.na_vps():
            na_vps = [d for d in self.crew.decisions().values() if d.get("status") == "open"]
        self.assertEqual(len(na_vps), 1)
        self.na_vps_rodar("answer", id=na_vps[0]["id"], answer="postgres")
        self.assertEqual(self.enviados[-1][1], ["answer", local, "postgres"])
        with self.na_vps():
            self.assertEqual(self.crew.decisions()[na_vps[0]["id"]]["status"], "answered")

    def test_o_mesmo_pedido_entra_uma_vez_so(self):
        self.pedir("dono")
        self.watch(rounds=3)
        with self.na_vps():
            self.assertEqual(len(self.crew.decisions()), 1)

    def test_aviso_de_worker_do_pc_chega_ao_chief(self):
        self.add_worker("pc-job")
        with mock.patch.dict(os.environ, {"CREW_AGENT_NAME": "pc-job"}):
            self.crew.module("crew_conversa").tell(types.SimpleNamespace(message="terminei a parte 1"))
        with self.na_vps():
            self.crew.beat(CHIEF)
        self.watch()
        with open(os.path.join(self.vps, "_chief", "chief.inbox"), encoding="utf-8") as f:
            self.assertIn("pc-job (pc) avisa o chief: terminei a parte 1", f.read())


    def test_worker_aberto_sem_crew_chief_em_avisa_pelo_vigia_da_maquina(self):
        self.add_worker("pc-job")
        self.watch()
        with mock.patch.dict(os.environ, {"CREW_AGENT_NAME": "pc-job"}):
            os.environ.pop("CREW_CHIEF_EM", None)
            with open(self.crew.HEARTBEAT, "w", encoding="utf-8") as f:
                json.dump(dict(chief="maquina"), f)
            self.crew.module("crew_conversa").tell(types.SimpleNamespace(message="sem variável"))
        self.assertFalse(os.path.exists(os.path.join(self.crew.STATE, "_chief", "chief.inbox")))
        with self.na_vps():
            self.crew.beat(CHIEF)
        self.watch()
        with open(os.path.join(self.vps, "_chief", "chief.inbox"), encoding="utf-8") as f:
            self.assertIn("pc-job (pc) avisa o chief: sem variável", f.read())

class Board(Repasse):
    def test_o_board_da_vps_mostra_os_workers_do_pc_com_a_parada(self):
        self.parar(self.add_worker("pc-job"))
        self.watch()
        saida = io.StringIO()
        with self.na_vps(), contextlib.redirect_stdout(saida):
            self.crew.cmd_board(types.SimpleNamespace(json=False))
        texto = saida.getvalue()
        self.assertIn("## PC: estado de", texto)
        self.assertIn("**pc-job** [", texto)
        self.assertIn("parou, causa: disco", texto)


class PelaVps(Repasse):
    def test_comando_fora_da_lista_e_recusado(self):
        for pedido in ({"argv": ["watch"]}, {"argv": []}, {"argv": ["tell", 3]}, ["tell"]):
            with mock.patch("sys.stdin", io.StringIO(json.dumps(pedido))):
                with self.assertRaises(self.crew.Fail):
                    self.frota.pela_vps(types.SimpleNamespace())

    def test_roda_o_crew_da_maquina_no_modo_maquina(self):
        vistos = {}

        def rodar(argv, env=None, **_):
            vistos.update(argv=argv, env=env)
            return subprocess.CompletedProcess(argv, 0, '{\n  "ok": true\n}', "")
        with mock.patch("sys.stdin", io.StringIO(json.dumps({"argv": ["tell", "pc-job", "oi"]}))), mock.patch.object(self.frota.subprocess, "run", rodar),                 mock.patch.dict(os.environ):
            os.environ.pop("CREW_HERDR_SESSION", None)
            self.assertEqual(self.frota.pela_vps(types.SimpleNamespace()), {"ok": True})
        self.assertEqual(vistos["argv"][-3:], ["tell", "pc-job", "oi"])
        self.assertEqual((vistos["env"]["CREW_CHIEF_EM"], vistos["env"]["CREW_HERDR_SESSION"]), ("vps", "crew"))


class VigiaDaMaquina(Repasse):
    def test_no_windows_o_vigia_roda_num_painel_do_herdr_para_sobreviver_ao_fim_do_ssh(self):
        chamadas = []

        def herdr(step, *args):
            chamadas.append(args)
            return {"result": {"workspaces": [{"label": "crew", "workspace_id": "w9"}], "pane": {"pane_id": "w9:p7"}}}
        with mock.patch.object(self.frota.os, "name", "nt"), mock.patch.object(self.crew, "herdr", herdr):
            self.assertEqual(self.frota.iniciar_vigia(), "w9:p7")
        criar = next(c for c in chamadas if c[:2] == ("tab", "create"))
        self.assertIn("CREW_CHIEF_EM=vps", criar)
        self.assertTrue(chamadas[-1][-1].endswith("crew.py watch --chief maquina"))

if __name__ == "__main__":
    unittest.main()
