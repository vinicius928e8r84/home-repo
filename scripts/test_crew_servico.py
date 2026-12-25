import contextlib
import io
import json
import os
import types
import unittest

from scripts.test_crew import CHIEF
from scripts.test_crew_chief import MORTO, NOVO, ChiefCase
from scripts.test_crew_fila_sem_painel import FilaQueCai


class Servico:
    def servir(self, rounds=1):
        os.environ.pop("HERDR_PANE_ID", None)
        args = types.SimpleNamespace(chief=None, servico=True, every=1, stall=20, unstarted=4, rounds=rounds)
        with contextlib.redirect_stdout(io.StringIO()):
            return self.crew.cmd_watch(args)

    def batida(self):
        with open(self.crew.HEARTBEAT, encoding="utf-8") as f:
            return json.load(f)

    def bater_antes(self, painel):
        os.makedirs(self.state, exist_ok=True)
        with open(self.crew.HEARTBEAT, "w", encoding="utf-8") as f:
            json.dump(dict(chief=painel, pid=MORTO), f)

    def ao_esperar(self, *acoes):
        passos, dormir = iter(acoes), self.clock.sleep
        self.addCleanup(lambda: self.assertEqual(list(passos), [], "o serviço não esperou todos os passos do teste"))

        def esperar(segundos):
            dormir(segundos)
            acao = next(passos, None)
            if acao is None:
                raise AssertionError("o serviço continuou esperando depois do último passo do teste")
            acao()

        self.clock.sleep = esperar


class ServicoReabreOChief(Servico, ChiefCase):
    def test_sem_painel_no_ambiente_reabre_o_chief_e_vigia_no_painel_novo(self):
        self.escrever_chief()
        self.assertEqual(self.servir()["rounds"], 1)
        self.assertEqual(len(self.herdr.abertas), 1)
        self.assertEqual(self.batida()["chief"], self.herdr.painel_novo)
        self.assertEqual(os.environ["HERDR_PANE_ID"], self.herdr.painel_novo)

    def test_reabre_mesmo_quando_o_painel_velho_sumiu(self):
        self.escrever_chief()
        self.herdr.panes[CHIEF]["alive"] = False
        self.herdr.tab_create = self.herdr.handlers[("tab", "create")] = lambda step, *args: self.abrir_noutro_workspace(args)
        self.assertEqual(self.servir()["rounds"], 1)
        self.assertEqual(self.batida()["chief"], self.herdr.painel_novo)

    def abrir_noutro_workspace(self, args):
        self.herdr.abertas.append(args)
        self.herdr.painel_novo = "w9:p1"
        self.herdr.panes["w9:p1"] = dict(alive=True, agent=None)
        return {"result": {"pane": {"pane_id": "w9:p1"}}}

    def test_chief_de_pe_nao_e_reaberto(self):
        self.escrever_chief(pid=NOVO)
        self.servir()
        self.assertEqual(self.herdr.abertas, [])
        self.assertEqual(self.batida()["chief"], CHIEF)

    def test_chief_que_nao_subiu_e_tentado_de_novo_so_depois_da_folga_da_trava(self):
        self.escrever_chief()
        self.herdr.panes[CHIEF]["alive"] = False
        self.sobe = False
        self.herdr.handlers[("tab", "create")] = lambda step, *args: self.abrir_noutro_workspace(args)
        inicio, dormir = self.clock.now, self.clock.sleep

        def esperar(segundos):
            dormir(segundos)
            self.sobe = self.clock.now - inicio > 200
            self.vivos.add(os.getpid())

        self.clock.sleep = esperar
        self.servir()
        self.assertEqual(len(self.herdr.abertas), 2)
        self.assertGreater(self.clock.now - inicio, self.chief.TRAVA_SEGUNDOS)


class UmVigiaPorVez(Servico, ChiefCase):
    def prender(self):
        os.makedirs(self.state, exist_ok=True)
        self.outro = open(os.path.join(self.state, "watch.lock"), "a+b")
        self.addCleanup(self.outro.close)
        self.assertTrue(self.crew.module("crew_fila").tentar_travar(self.outro))

    def sem_mexer(self):
        self.assertEqual(self.herdr.abertas, [])
        self.assertFalse(os.path.exists(self.crew.HEARTBEAT))

    def test_com_um_vigia_aberto_a_mao_o_servico_espera_e_assume_quando_ele_cai(self):
        self.escrever_chief()
        self.prender()
        self.ao_esperar(self.sem_mexer, self.sem_mexer, self.outro.close)
        self.assertEqual(self.servir()["rounds"], 1)
        self.assertEqual(len(self.herdr.abertas), 1)

    def test_com_o_servico_vigiando_o_vigia_a_mao_nao_abre(self):
        self.escrever_chief(pid=NOVO)
        vistos = []
        self.crew.module("crew_autopull").rodada = lambda: vistos.append(self.crew.watcher_holds_lock())
        self.servir()
        self.assertEqual(vistos, [True])

    def test_chief_que_saiu_limpo_nao_volta_e_nao_prende_a_trava(self):
        self.escrever_chief(state="gone")
        livre = lambda: self.assertFalse(self.crew.watcher_holds_lock())
        self.ao_esperar(livre, self.sem_mexer, lambda: self.escrever_chief(pid=NOVO))
        self.assertEqual(self.servir()["rounds"], 1)
        self.assertEqual(self.herdr.abertas, [])

    def test_sem_herdr_o_servico_espera_em_vez_de_gastar_a_reabertura(self):
        self.escrever_chief()
        listar = self.herdr.handlers[("workspace", "list")]

        def fora(step, *args):
            raise self.crew.Fail(step, "connection refused")

        self.herdr.handlers[("workspace", "list")] = fora
        self.ao_esperar(self.sem_mexer, lambda: self.herdr.handlers.update({("workspace", "list"): listar}))
        self.assertEqual(self.servir()["rounds"], 1)
        self.assertEqual(len(self.herdr.abertas), 1)


class ReaberturaInterrompida(Servico, ChiefCase):
    def setUp(self):
        super().setUp()
        self.escrever_chief()
        self.crew.write_text(self.chief.arquivo("trava"), json.dumps(dict(pid=MORTO, at=self.clock.now)))

    def nada_aberto(self):
        self.assertEqual(self.herdr.abertas, [])

    def test_o_pi_que_o_vigia_morto_abriu_ganha_tempo_de_subir_e_nao_nasce_um_segundo_chief(self):
        self.ao_esperar(self.nada_aberto, lambda: self.escrever_chief(pid=NOVO))
        self.assertEqual(self.servir()["rounds"], 1)
        self.nada_aberto()

    def test_se_o_pi_nao_subiu_no_prazo_dele_reabre(self):
        inicio = self.clock.now
        self.assertEqual(self.servir()["rounds"], 1)
        self.assertEqual(len(self.herdr.abertas), 1)
        self.assertGreaterEqual(self.clock.now - inicio, self.chief.ESPERA_DO_PI)
        self.assertLess(self.clock.now - inicio, 120)


class CodigoNovo(Servico, ChiefCase):
    def setUp(self):
        super().setUp()
        self.versao = 1
        self.crew.module("crew_recarga").carimbos = lambda: self.versao
        self.ligados = []
        self.crew.start_watcher = lambda *a, **k: self.ligados.append(a)

    def trocar(self):
        self.versao += 1

    def test_na_espera_sai_para_o_systemd_ligar_o_codigo_novo(self):
        self.ao_esperar(self.trocar)
        self.assertIn("reload", self.servir())
        self.assertFalse(os.path.exists(self.crew.HEARTBEAT))

    def test_vigiando_sai_sem_abrir_um_vigia_fora_do_systemd(self):
        self.escrever_chief(pid=NOVO)
        self.crew.module("crew_autopull").rodada = self.trocar
        self.assertIn("reload", self.servir(rounds=0))
        self.assertEqual(self.ligados, [])
        self.assertFalse(self.crew.watcher_holds_lock())


class FilaPeloServico(Servico, FilaQueCai):
    def test_a_tarefa_local_da_fila_abre_sem_painel_no_ambiente(self):
        self.encher("um")
        self.bater_antes(CHIEF)
        self.servir()
        self.assertEqual(self.abertos(), ["t-um"])


if __name__ == "__main__":
    unittest.main()
