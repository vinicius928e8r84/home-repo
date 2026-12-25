import os
import subprocess
from unittest import mock

from scripts.test_crew import git
from scripts.test_crew_fila import SEM_MEMORIA, FilaCase

SSH_CAIU = "cannot reach vps: ssh exit 255"


class FilaQueCai(FilaCase):
    def encher(self, *tarefas, host="local", **campos):
        for maquina in ("pc", "vps"):
            self.recursos(maquina, folga=False, motivo=SEM_MEMORIA)
        for tarefa in tarefas:
            self.assertTrue(self.spawn(tarefa, host=host, **campos)["queued"])
            self.clock.now += 1
        for maquina in ("pc", "vps"):
            self.recursos(maquina)

    def rodadas(self, quantas=1):
        for _ in range(quantas):
            self.crew.module("crew_fila").rodada()

    def esperas(self):
        return {tarefa["name"]: tarefa["espera"] for tarefa in self.fila()}

    def dar_por_fechada(self, nome):
        self.crew.write_meta(dict(self.crew.read_meta(nome), closed=self.crew.now()))

    def quantos(self, tipo):
        return self.kinds().count(tipo)

    def tirar_o_github(self):
        self.origem = os.path.join(self.tmp, "origin.git")
        os.rename(self.origem, self.origem + ".fora")

    def devolver_o_github(self):
        os.rename(self.origem + ".fora", self.origem)


class VpsDeMentira(FilaQueCai):
    def setUp(self):
        super().setUp()
        self.cair_em = None
        self.remoto = self.crew.module("crew_remote")
        self.crew.module("crew_compactacao").mensagem = lambda *argumentos: None
        self.remoto.workspace_tab = self.abrir_aba
        self.remoto.wait_idle = lambda *argumentos: None
        for verbo, na_vps in (("run", self.rodar_o_pi), ("send-text", self.ouvir), ("send-keys", self.ouvir)):
            self.herdr.handlers[("pane", verbo)] = self.por_maquina(na_vps, self.herdr.handlers[("pane", verbo)])

    def passar_ou_cair(self, trecho):
        if self.vps_fora or (self.cair_em and self.cair_em in trecho):
            self.vps_fora = True
            raise self.crew.Fail("ssh", SSH_CAIU)

    def ssh(self, host, comando, step="remote", stdin=None):
        self.passar_ou_cair(comando)
        if "--cuidar" in comando:
            return "{}"
        feito = subprocess.run(["bash", "-c", comando], input=stdin or "", capture_output=True, text=True, check=False)
        if feito.returncode:
            raise self.crew.Fail(step, feito.stderr)
        return feito.stdout

    def abrir_aba(self, *argumentos):
        self.passar_ou_cair("tab create")
        return dict(pane_id="p1")

    def por_maquina(self, na_vps, aqui):
        return lambda step, *argumentos: (na_vps if argumentos[2].startswith("@vps:") else aqui)(step, *argumentos)

    def ouvir(self, step, *argumentos):
        return {}

    def rodar_o_pi(self, step, *argumentos):
        self.herdr.launched[argumentos[2]] = argumentos[3]
        self.passar_ou_cair("pane run")
        return {}

    def pasta(self, tarefa):
        return os.path.join(self.home, "worktrees", "Test-" + tarefa)

    def voltar(self):
        self.cair_em, self.vps_fora = None, False


class ProcessoSemPainel(VpsDeMentira):
    def setUp(self):
        super().setUp()
        self.painel = os.environ["HERDR_PANE_ID"]

    def sem_painel(self):
        os.environ.pop("HERDR_PANE_ID")

    def test_tarefa_local_fica_na_fila_para_o_vigia(self):
        self.encher("um", "dois")
        self.sem_painel()
        self.fila(andar=True)
        self.assertEqual(self.nomes_na_fila(), ["t-um", "t-dois"])
        self.assertIn("painel", self.esperas()["t-um"])
        self.assertEqual((self.abertos(), self.quantos("spawn_failed")), ([], 0))
        os.environ["HERDR_PANE_ID"] = self.painel
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], ["t-dois"]))

    def test_tarefa_de_maquina_remota_abre_sem_painel(self):
        self.encher("daqui")
        self.encher("de-la", host="vps")
        self.sem_painel()
        self.fila(andar=True)
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-de-la"], ["t-daqui"]))

    def test_na_vps_a_tarefa_presa_a_ela_tambem_precisa_de_painel(self):
        self.encher("um", host="vps")
        self.sem_painel()
        self.crew.module("crew_recursos").aqui = lambda: "vps"
        with mock.patch.dict(os.environ, CREW_CHIEF_AQUI="1"):
            self.fila(andar=True)
        self.assertEqual((self.abertos(), self.nomes_na_fila(), self.quantos("spawn_failed")), ([], ["t-um"], 0))

    def test_maquina_que_empurra_para_a_vps_abre_a_local_sem_painel(self):
        self.encher("um")
        self.sem_painel()
        abrir_de_mentira = mock.patch.object(self.crew, "cmd_spawn", lambda pedido: self.add_worker("t-" + pedido.task))
        with mock.patch.dict(os.environ, CREW_CHIEF_EM="vps"), abrir_de_mentira:
            self.fila(andar=True)
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], []))

    def test_sem_painel_nenhum_worker_ocioso_e_fechado(self):
        self.parado_com_relatorio("velho", "w4:p1", 300)
        self.encher("um")
        self.sem_painel()
        self.fila(andar=True)
        self.assertEqual(self.quantos("closed"), 0)


class FalhaDeAmbiente(VpsDeMentira):
    def test_sem_rede_a_tarefa_volta_ao_mesmo_lugar_com_o_motivo(self):
        self.encher("um", "dois", "tres")
        self.tirar_o_github()
        self.rodadas(2)
        self.assertEqual(self.nomes_na_fila(), ["t-um", "t-dois", "t-tres"])
        self.assertIn("fetch", self.esperas()["t-um"])
        self.assertEqual(self.quantos("spawn_failed"), 0)
        self.devolver_o_github()
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], ["t-dois", "t-tres"]))

    def test_a_mesma_queda_e_tentada_uma_vez_por_rodada(self):
        self.encher("um", "dois", "tres")
        self.tirar_o_github()
        with mock.patch.object(self.crew, "cmd_spawn", side_effect=self.crew.cmd_spawn) as abrir:
            self.rodadas()
        self.assertEqual(abrir.call_count, 1)
        self.assertEqual(["fetch" in espera for espera in self.esperas().values()], [True] * 3)

    def test_painel_que_o_herdr_nao_acha_devolve_a_tarefa(self):
        self.encher("um")
        self.herdr.panes[os.environ["HERDR_PANE_ID"]]["alive"] = False
        self.rodadas()
        self.assertEqual((self.nomes_na_fila(), self.quantos("spawn_failed")), (["t-um"], 0))
        self.assertIn("not found", self.esperas()["t-um"])

    def test_vps_fora_do_ar_devolve_as_duas_com_o_motivo(self):
        self.encher("um", "dois", host="vps")
        self.vps_fora = True
        self.rodadas(2)
        self.assertEqual(self.nomes_na_fila(), ["t-um", "t-dois"])
        self.assertIn(SSH_CAIU, self.esperas()["t-um"])
        self.voltar()
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], ["t-dois"]))

    def test_a_que_nao_abre_nao_segura_a_de_outro_repo(self):
        self.encher("um")
        self.encher("dois", host="vps")
        self.tirar_o_github()
        with mock.patch.object(self.crew, "cmd_spawn", self.so_a_remota(self.crew.cmd_spawn)):
            self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-dois"], ["t-um"]))

    def so_a_remota(self, abrir):
        return lambda pedido: self.add_worker("t-" + pedido.task, host="vps") if pedido.host == "vps" else abrir(pedido)

    def test_a_queda_que_demora_avisa_o_chief_uma_vez(self):
        self.encher("um")
        self.tirar_o_github()
        self.clock.now += 20 * 60
        self.rodadas(3)
        self.assertEqual((self.nomes_na_fila(), self.quantos("fila_espera")), (["t-um"], 1))


class AberturaPelaMetade(VpsDeMentira):
    def test_ssh_que_cai_depois_do_worktree_nao_deixa_tarefa_em_dobro(self):
        for ponto in ("rev-parse HEAD", "mkdir -p", "tab create"):
            with self.subTest(ponto):
                tarefa = "cai-" + ponto.split()[0].replace("-", "")
                self.encher(tarefa, host="vps")
                self.cair_em = ponto
                self.rodadas()
                self.assertTrue(os.path.isdir(self.pasta(tarefa)))
                self.assertEqual((self.nomes_na_fila(), self.abertos()), (["t-" + tarefa], []))
                self.voltar()
                self.rodadas(2)
                self.assertEqual((self.nomes_na_fila(), self.abertos()), ([], ["t-" + tarefa]))
                self.assertEqual(git(self.repo, "worktree", "list").count("Test-" + tarefa), 1)
                self.dar_por_fechada("t-" + tarefa)
        self.assertEqual((self.quantos("spawned"), self.quantos("spawn_failed")), (3, 0))

    def test_worktree_com_arquivo_ate_ignorado_nao_e_apagado(self):
        self.encher("um", host="vps")
        self.cair_em = "rev-parse HEAD"
        self.rodadas()
        self.voltar()
        with open(os.path.join(self.repo, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
            f.write("rascunho.txt\n")
        rascunho = os.path.join(self.pasta("um"), "rascunho.txt")
        with open(rascunho, "w", encoding="utf-8") as f:
            f.write("trabalho")
        self.rodadas()
        self.assertTrue(os.path.exists(rascunho))
        self.assertEqual((self.abertos(), self.nomes_na_fila(), self.quantos("spawn_failed")), ([], ["t-um"], 1))

    def test_worktree_com_commit_proprio_nao_e_apagado(self):
        self.encher("um", host="vps")
        self.cair_em = "rev-parse HEAD"
        self.rodadas()
        self.voltar()
        self.commit(self.pasta("um"), "trabalho")
        feito = git(self.pasta("um"), "rev-parse", "HEAD")
        self.rodadas()
        self.assertEqual(git(self.pasta("um"), "rev-parse", "HEAD"), feito)
        self.assertEqual((self.abertos(), self.nomes_na_fila(), self.quantos("spawn_failed")), ([], ["t-um"], 1))

    def test_ssh_que_cai_com_o_pi_ja_lancado_nao_lanca_outro(self):
        self.encher("um", host="vps")
        self.cair_em = "pane run"
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], []))
        self.voltar()
        self.rodadas(2)
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], []))
        self.assertEqual((len(self.herdr.launched), self.quantos("spawn_failed")), (1, 1))
