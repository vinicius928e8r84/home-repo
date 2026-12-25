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
                      read=dict(lines=80), close=dict(force=False, herdeira=None), retomar=dict(start_timeout=90, prompt_timeout=20))
        a = types.SimpleNamespace(cmd=cmd, **dict(dict(local, **padrao.get(cmd, {})), **campos))
        with self.na_vps(), mock.patch.object(self.frota.subprocess, "run", self.ssh):
            return self.frota.roteador(a)(a)

    def analisar(self, argv):
        visto = {}
        fluxo = io.TextIOWrapper(io.BytesIO(), encoding="utf-8")
        with mock.patch("sys.argv", ["crew.py"] + argv), mock.patch("sys.stdout", fluxo), mock.patch("sys.stderr", fluxo),                 mock.patch.object(self.frota, "roteador", lambda a: visto.setdefault("a", a) and (lambda a: None)):
            self.crew.main()
        return visto["a"]

    def worker_no_pc(self, nome="pc-job"):
        self.add_worker(nome)
        self.watch()
        os.remove(self.crew.meta_path(nome))


class OChiefNaVpsMandaNaMaquina(Repasse):
    def test_spawn_com_host_pc_vai_pelo_ssh_ao_crew_do_pc(self):
        resposta = self.na_vps_rodar("spawn", repo="home", task="tarefa", host="pc", request="faça x", done="x feito")
        comando, argv = self.enviados[0]
        self.assertEqual(comando[-2:], ["windows-pc", "python %USERPROFILE%/home-repo/scripts/crew.py pela-vps"])
        lido = self.analisar(argv)
        self.assertEqual((lido.repo, lido.task, lido.host, lido.request, lido.done), ("home", "tarefa", "local", "faça x", "x feito"))
        self.assertEqual(resposta["maquina"], "pc")

    def test_prs_e_liberacao_do_dono_viajam_com_o_recado_e_com_o_spawn(self):
        self.worker_no_pc()
        campos = dict(revisa=["home#7", "home#9"], outra_revisao_do_dono="pode, disse o dono")
        self.na_vps_rodar("tell", name="pc-job", message="oi", **campos)
        self.na_vps_rodar("spawn", repo="home", task="tarefa", host="pc", request="faça x", type="review", **campos)
        for _, argv in self.enviados:
            lido = self.analisar(argv)
            self.assertEqual(dict(revisa=lido.revisa, outra_revisao_do_dono=lido.outra_revisao_do_dono), campos)

    def test_close_repassado_leva_a_herdeira(self):
        self.worker_no_pc()
        self.na_vps_rodar("close", name="pc-job", herdeira=9)
        lido = self.analisar(self.enviados[-1][1])
        self.assertEqual((lido.cmd, lido.name, lido.force, lido.herdeira), ("close", "pc-job", False, 9))

    def test_tell_read_close_e_retomar_de_worker_do_pc_vao_ao_pc(self):
        self.worker_no_pc()
        self.na_vps_rodar("tell", name="pc-job", message="oi")
        self.na_vps_rodar("read", name="pc-job", lines=5)
        self.na_vps_rodar("close", name="pc-job", force=True)
        self.na_vps_rodar("retomar", name="pc-job")
        lidos = [self.analisar(argv) for _, argv in self.enviados]
        self.assertEqual([(a.cmd, a.name) for a in lidos], [("tell", "pc-job"), ("read", "pc-job"), ("close", "pc-job"), ("retomar", "pc-job")])
        self.assertEqual((lidos[0].message, lidos[1].lines, lidos[2].force), ("oi", 5, True))

    def test_mensagem_que_comeca_com_traco_chega_inteira(self):
        self.worker_no_pc()
        self.na_vps_rodar("tell", name="pc-job", message="--force")
        self.na_vps_rodar("spawn", repo="home", task="t", host="pc", request="-n", done="--lento")
        self.assertEqual(self.analisar(self.enviados[0][1]).message, "--force")
        lido = self.analisar(self.enviados[1][1])
        self.assertEqual((lido.request, lido.done), ("-n", "--lento"))

    def test_spawn_espera_o_tempo_do_spawn_alem_do_ssh(self):
        esperas = []
        self.ssh = lambda comando, input=None, timeout=None, **_: esperas.append(timeout) or subprocess.CompletedProcess(comando, 0, "{}", "")
        self.na_vps_rodar("spawn", repo="home", task="t", host="pc", start_timeout=600)
        self.assertEqual(esperas, [self.frota.ESPERA + 600 + 20])

    def test_spawn_repassado_liga_o_vigia_da_vps(self):
        ligados = []
        with mock.patch.object(self.crew, "start_watcher", ligados.append), mock.patch.object(self.crew, "watcher_alive", lambda: False), mock.patch.dict(os.environ, {"HERDR_PANE_ID": "w2:p1"}):
            self.na_vps_rodar("spawn", repo="home", task="t", host="pc")
        self.assertEqual(ligados, ["w2:p1"])

    def test_so_o_spawn_de_verdade_liga_o_vigia_da_vps(self):
        self.worker_no_pc()
        ligados = []
        with mock.patch.object(self.crew, "start_watcher", ligados.append), mock.patch.object(self.crew, "watcher_alive", lambda: False), mock.patch.dict(os.environ, {"HERDR_PANE_ID": "w2:p1"}):
            self.na_vps_rodar("spawn", repo="home", task="t", host="pc", dry_run=True)
            self.na_vps_rodar("tell", name="pc-job", message="oi")
        self.assertEqual(ligados, [])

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

    def test_close_repassado_so_fecha_a_pergunta_espelhada_com_merge(self):
        self.pedir()
        self.pedir("dono")
        for mesclado in (False, True):
            self.resposta = dict(ok=True, worker="pc-job", merged=mesclado)
            self.na_vps_rodar("close", name="pc-job", force=not mesclado)
            with self.na_vps():
                ds = self.crew.decisions()
            self.assertEqual(ds["D1"]["status"], "open")
            self.assertEqual(ds["P1"]["status"], "closed" if mesclado else "open")
        self.assertIn("PR mesclada", ds["P1"]["reason"])

    def test_pergunta_de_worker_do_pc_chega_ao_chief_e_a_resposta_volta_ao_pc(self):
        local = self.pedir()
        avisos = " ".join(self.vigia_da_vps())
        self.assertIn("[pc] qual banco?", avisos)
        with self.na_vps():
            na_vps = [d for d in self.crew.decisions().values() if d.get("status") == "open"]
        self.assertEqual(len(na_vps), 1)
        self.na_vps_rodar("answer", id=na_vps[0]["id"], answer="postgres")
        lido = self.analisar(self.enviados[-1][1])
        self.assertEqual((lido.cmd, lido.id, lido.answer), ("answer", local, "postgres"))
        with self.na_vps():
            self.assertEqual(self.crew.decisions()[na_vps[0]["id"]]["status"], "answered")

    def test_pedido_novo_da_maquina_que_refez_a_pasta_entra_mesmo_com_o_id_repetido(self):
        self.pedir()
        for arquivo in (self.crew.EVENTS, self.crew.DECISIONS):
            os.remove(arquivo)
        self.crew.module("crew_conversa").register("pc-job", "home", dict(question="segunda?"), "chief")
        self.watch()
        with self.na_vps():
            perguntas = sorted(d["question"] for d in self.crew.decisions().values())
        self.assertEqual(perguntas, ["[pc] qual banco?", "[pc] segunda?"])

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
            self.crew.module("crew_coracao").Coracao(CHIEF).bater(CHIEF)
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
            self.crew.module("crew_coracao").Coracao(CHIEF).bater(CHIEF)
        self.watch()
        with open(os.path.join(self.vps, "_chief", "chief.inbox"), encoding="utf-8") as f:
            self.assertIn("pc-job (pc) avisa o chief: sem variável", f.read())

    def test_aviso_do_pc_chega_a_caixa_do_chief_mesmo_com_o_vigia_da_vps_parado(self):
        self.add_worker("pc-job")
        with mock.patch.dict(os.environ, {"CREW_AGENT_NAME": "pc-job"}):
            self.crew.module("crew_conversa").tell(types.SimpleNamespace(message="vigia parado"))
        self.watch()
        with open(os.path.join(self.vps, "_chief", "chief.inbox"), encoding="utf-8") as f:
            self.assertIn("pc-job (pc) avisa o chief: vigia parado", f.read())


class VigiaDaVpsComWorkerSoNaMaquina(Repasse):
    def vigia_da_vps(self):
        args = types.SimpleNamespace(chief=CHIEF, every=700, stall=20, unstarted=4, rounds=2)
        with self.na_vps(), contextlib.redirect_stdout(io.StringIO()):
            return self.crew.cmd_watch(args)

    def test_o_vigia_da_vps_continua_com_worker_aberto_so_no_pc(self):
        self.worker_no_pc()
        self.assertEqual(self.vigia_da_vps(), dict(ok=True, rounds=2))

    def test_o_vigia_da_vps_para_quando_o_pc_ficou_sem_worker(self):
        self.worker_no_pc()
        maquinas = self.crew.module("crew_maquinas")
        with self.na_vps():
            maquinas.gravar_ficha("pc", dict(maquinas.ficha_de("pc"), abertos=[]))
        self.assertEqual(self.vigia_da_vps()["stopped"], "no open workers for 10 minutes")

    def abrir_no_pc(self):
        self.add_worker("pc-job")
        self.watch()

    def test_o_vigia_da_vps_nao_para_com_worker_aberto_no_pc(self):
        self.abrir_no_pc()
        with self.na_vps():
            self.assertEqual(self.frota.abertos_nas_maquinas(), ["pc-job"])
            self.assertEqual(self.crew.workers(), [])

    def test_guard_religa_o_vigia_da_vps_com_worker_aberto_no_pc(self):
        self.abrir_no_pc()
        ligados = []
        with self.na_vps(), mock.patch.object(self.crew, "start_watcher", ligados.append),                 mock.patch.object(self.crew, "watcher_alive", lambda: bool(ligados)), mock.patch.dict(os.environ, {"HERDR_PANE_ID": "w2:p1"}):
            resposta = self.crew.cmd_guard(types.SimpleNamespace(wait=1))
        self.assertEqual((resposta["revived"], ligados), (True, ["w2:p1"]))


class FilaDaMaquina(VigiaDaVpsComWorkerSoNaMaquina):
    def na_fila_do_pc(self, nome="t-job"):
        fila = self.crew.module("crew_fila")
        fila.gravar([dict(name=nome, tipo="implement", t=self.clock.now, desde="agora", espera="sem Folga no PC", pedido=dict(repo="Test", task="job"))])
        with mock.patch.object(fila, "rodada", lambda: None):
            self.watch()

    def spawn_na_vps(self):
        a = types.SimpleNamespace(repo="Test", task="job", host="vps")
        with self.na_vps(), self.assertRaises(self.crew.Fail) as erro:
            self.crew.cmd_spawn(a)
        return erro.exception.error

    def test_o_vigia_da_vps_continua_com_tarefa_so_na_fila_do_pc(self):
        self.na_fila_do_pc()
        with self.na_vps():
            self.assertEqual(self.frota.abertos_nas_maquinas(), ["t-job"])
        self.assertEqual(self.vigia_da_vps(), dict(ok=True, rounds=2))

    def test_a_vps_nao_abre_um_nome_que_espera_na_fila_do_pc(self):
        self.na_fila_do_pc()
        self.assertIn("'t-job' já está aberto ou na Fila do pc", self.spawn_na_vps())

    def test_a_vps_nao_abre_um_nome_aberto_no_pc(self):
        self.worker_no_pc("t-job")
        self.assertIn("'t-job' já está aberto ou na Fila do pc", self.spawn_na_vps())

    def test_o_spawn_repassado_recusa_nome_aberto_em_outra_maquina_ou_na_vps(self):
        self.worker_no_pc("t-job")
        with self.assertRaises(self.crew.Fail):
            self.na_vps_rodar("spawn", repo="Test", task="job", host="mac")
        with self.na_vps():
            os.makedirs(os.path.dirname(self.crew.meta_path("t-outro")))
            with open(self.crew.meta_path("t-outro"), "w", encoding="utf-8") as f:
                json.dump(dict(name="t-outro"), f)
        with self.assertRaises(self.crew.Fail) as erro:
            self.na_vps_rodar("spawn", repo="Test", task="outro", host="pc")
        self.assertIn("Fila do vps", erro.exception.error)
        self.assertEqual(self.enviados, [])


class Board(Repasse):
    def test_o_board_da_vps_mostra_os_workers_do_pc_com_a_parada(self):
        self.parar(self.add_worker("pc-job"))
        self.watch()
        saida = io.StringIO()
        with self.na_vps(), contextlib.redirect_stdout(saida):
            self.crew.cmd_mesa(types.SimpleNamespace(json=False))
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
