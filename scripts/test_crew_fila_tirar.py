import json
import os
import subprocess
import sys
from unittest import mock

from scripts.test_crew import git
from scripts.test_crew_fila import SEM_MEMORIA
from scripts.test_crew_fila_vigia_morto import VigiaQueMorre

MOTIVO = "o dono desistiu"


class CasoDaSobra(VigiaQueMorre):
    def reescrever_repos(self, **campos):
        caminho = os.environ["CREW_REPOS"]
        repos = json.loads(self.crew.file_text(caminho))
        repos["Test"].update(campos)
        self.crew.write_text(caminho, json.dumps(repos))

    def morrer_com_a_pasta_pronta(self, tarefa):
        self.encher(tarefa)
        self.clock.now += 1
        self.morrer_na_rodada(self.crew, "write_meta")

    def ramos(self):
        return subprocess.run(["git", "-C", self.repo, "branch", "--format=%(refname:short)"], capture_output=True, text=True, check=True).stdout.split()

    def presa(self):
        self.assertEqual(self.abertos(), [])
        self.assertIn("already exists", " ".join(self.esperas().values()))


class LimpaPeloNomeCerto(CasoDaSobra):
    def test_nome_com_maiuscula_e_sublinhado(self):
        self.morrer_com_a_pasta_pronta("Conserto_Fila")
        self.assertTrue(os.path.isdir(self.pasta("conserto-fila")))
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-conserto-fila"], []))

    def test_branch_com_data_e_o_dia_virou(self):
        self.reescrever_repos(branch="agent/pi/{task}-{date}")
        self.morrer_com_a_pasta_pronta("um")
        nova, = [ramo for ramo in self.ramos() if ramo.startswith("agent/")]
        velha = "agent/pi/um-20200101"
        subprocess.run(["git", "-C", self.pasta("um"), "branch", "-m", velha], check=True)
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], []))
        self.assertEqual([ramo for ramo in self.ramos() if ramo.startswith("agent/")], [nova])

    def test_branch_de_outra_tarefa_na_mesma_pasta_fica(self):
        self.morrer_com_a_pasta_pronta("um")
        subprocess.run(["git", "-C", self.pasta("um"), "branch", "-m", "pi/um-outra"], check=True)
        self.rodadas()
        self.presa()
        self.assertIn("pi/um-outra", self.ramos())

    def test_o_atalho_do_eslint_que_o_crew_cria_nao_e_trabalho(self):
        os.makedirs(os.path.join(self.repo, "scripts", "freios"))
        self.commit(self.repo, "scripts/freios/regra")
        git(self.repo, "push", "-q", "origin", "main")
        self.morrer_com_a_pasta_pronta("um")
        os.symlink(self.tmp, os.path.join(self.pasta("um"), "scripts", "freios", "node_modules"))
        with open(os.path.join(self.repo, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
            f.write("/scripts/freios/node_modules\n")
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], []))
        self.assertTrue(os.path.isdir(self.tmp))

    def test_outro_arquivo_ignorado_ainda_segura(self):
        self.morrer_com_a_pasta_pronta("um")
        with open(os.path.join(self.repo, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
            f.write("/dados.bin\n")
        with open(os.path.join(self.pasta("um"), "dados.bin"), "w", encoding="utf-8") as f:
            f.write("x")
        self.rodadas()
        self.presa()
        self.assertTrue(os.path.exists(os.path.join(self.pasta("um"), "dados.bin")))


class TirarDaFila(CasoDaSobra):
    def tirar(self, nome, motivo=MOTIVO):
        return self.fila(tirar=nome, motivo=motivo)

    def recusa(self, *argumentos):
        with self.assertRaises(self.crew.Fail) as falha:
            self.tirar(*argumentos)
        return falha.exception.error

    def test_sai_so_ela_e_o_motivo_fica_gravado(self):
        self.encher("um", "dois")
        self.assertEqual([tarefa["name"] for tarefa in self.tirar("t-um")], ["t-dois"])
        evento, = [e for e in self.events() if e["kind"] == "fila_tirada"]
        self.assertEqual((evento["worker"], evento["motivo"]), ("t-um", MOTIVO))
        self.rodadas()
        self.assertEqual(self.abertos(), ["t-dois"])

    def test_sem_motivo_ou_sem_a_tarefa_recusa(self):
        self.encher("um")
        for motivo in (None, "  "):
            self.assertIn("--motivo", self.recusa("t-um", motivo))
        self.assertIn("nenhuma Tarefa 't-nada'", self.recusa("t-nada"))
        self.assertEqual(self.nomes_na_fila(), ["t-um"])

    def test_repo_que_nao_existe_mais_nao_segura(self):
        self.encher("um")
        repos = json.loads(self.crew.file_text(os.environ["CREW_REPOS"]))
        self.crew.write_text(os.environ["CREW_REPOS"], json.dumps({"Outro": repos["Test"]}))
        self.rodadas()
        self.assertIn("no repo 'Test'", self.esperas()["t-um"])
        self.assertEqual(self.tirar("t-um"), [])

    def test_a_pasta_vazia_sai_junto_e_o_nome_volta_a_servir(self):
        self.morrer_com_a_pasta_pronta("um")
        self.tirar("t-um")
        self.assertFalse(os.path.exists(self.pasta("um")))
        self.encher("um")
        self.rodadas()
        self.assertEqual(self.abertos(), ["t-um"])

    def test_a_pasta_com_trabalho_fica_e_o_aviso_diz_onde(self):
        self.morrer_com_a_pasta_pronta("um")
        with open(os.path.join(self.pasta("um"), "nota.md"), "w", encoding="utf-8") as f:
            f.write("x")
        self.tirar("t-um")
        self.assertTrue(os.path.exists(os.path.join(self.pasta("um"), "nota.md")))
        evento, = [e for e in self.events() if e["kind"] == "fila_tirada"]
        self.assertIn("Test-um", evento["sobrou"])

    def test_a_que_o_vigia_morto_ja_abriu_nao_e_tirada(self):
        self.encher("um")
        abrir = self.crew.cmd_spawn
        self.morrer_na_rodada(self.crew, "cmd_spawn", lambda pedido: (abrir(pedido), os.kill(os.getpid(), 9)))
        self.assertIn("close", self.recusa("t-um"))
        self.assertEqual(self.abertos(), ["t-um"])

    def falhar_ao_abrir(self, tarefa):
        self.encher(tarefa)
        with mock.patch.object(self.crew, "cmd_spawn", side_effect=self.crew.Fail("pane", "o herdr não respondeu")):
            self.rodadas()

    def sobrou(self):
        evento, = [e for e in self.events() if e["kind"] == "fila_tirada"]
        return evento["sobrou"]

    def test_a_que_alguem_abriu_a_mao_depois_da_falha_nao_e_tocada(self):
        self.falhar_ao_abrir("um")
        self.spawn("um")
        self.assertIn("close", self.recusa("t-um"))
        self.assertTrue(os.path.isdir(self.pasta("um")))
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], []))

    def test_a_que_esta_sendo_aberta_a_mao_agora_segura_o_tirar(self):
        self.falhar_ao_abrir("um")
        abrir, visto = self.crew.abrir_worker, []

        def no_meio(pedido):
            with mock.patch.object(self.crew.module("crew_fila"), "ESPERA_DA_TRAVA_SEGUNDOS", 0):
                visto.append(self.recusa("t-um"))
            return abrir(pedido)

        with mock.patch.object(self.crew, "abrir_worker", side_effect=no_meio):
            self.spawn("um")
        self.assertIn("t-um está sendo aberto", visto[0])
        self.assertEqual(self.abertos(), ["t-um"])

    def test_a_rodada_nao_limpa_a_pasta_de_quem_abriu_depois_que_ela_comecou(self):
        self.falhar_ao_abrir("um")
        tarefa, = self.fila_crua()
        self.spawn("um")
        self.crew.module("crew_fila_abrir").limpar_antes(tarefa, "local")
        self.assertTrue(os.path.isdir(self.pasta("um")))

    def fila_crua(self):
        return self.crew.module("crew_fila").ler_com_trava()

    def test_com_processo_na_pasta_ela_fica(self):
        self.morrer_com_a_pasta_pronta("um")
        with subprocess.Popen([sys.executable, "-c", "input()"], cwd=self.pasta("um"), stdin=subprocess.PIPE) as processo:
            self.tirar("t-um")
            processo.communicate(b"\n")
        self.assertIn("há processo rodando nela", self.sobrou())
        self.assertTrue(os.path.isdir(self.pasta("um")))
        self.assertEqual(self.nomes_na_fila(), [])

    def test_sem_como_listar_os_processos_ela_fica(self):
        self.morrer_com_a_pasta_pronta("um")
        with mock.patch.object(self.crew.module("crew_fila_abrir"), "PASTAS_DOS_PROCESSOS", 'cd "$1" && pwd -P'):
            self.tirar("t-um")
        self.assertIn("não consegui listar", self.sobrou())
        self.assertTrue(os.path.isdir(self.pasta("um")))

    def test_com_o_painel_vivo_ou_o_meta_ilegivel_ela_fica(self):
        for tarefa, meta, motivo in (("um", json.dumps(dict(name="t-um", closed="x", pane="w4:p1")), "o painel w4:p1"), ("dois", "{", "meta.json")):
            with self.subTest(motivo):
                self.morrer_com_a_pasta_pronta(tarefa)
                self.herdr.panes["w4:p1"] = dict(alive=True, agent="pi")
                self.crew.write_text(self.crew.meta_path("t-" + tarefa), meta)
                self.tirar("t-" + tarefa)
                self.assertIn(motivo, [e for e in self.events() if e["kind"] == "fila_tirada"][-1]["sobrou"])
                self.assertTrue(os.path.isdir(self.pasta(tarefa)))

    def test_pasta_mais_velha_que_a_tarefa_nao_e_sobra_dela(self):
        self.morrer_com_a_pasta_pronta("um")
        self.crew.module("crew_fila_abrir").mudar("t-um", desde="2999-01-01T00:00:00+00:00")
        self.tirar("t-um")
        self.assertIn("Test-um", self.sobrou())
        self.assertTrue(os.path.isdir(self.pasta("um")))

    def test_tirar_a_tarefa_de_merge_devolve_a_pr_para_a_etapa_de_antes(self):
        uma, pr = self.crew.module("crew_uma_revisao"), "dono/test#7"
        antes = {pr: dict(etapa="prova", historico=[dict(etapa="prova", worker="chief", antes="review", achou=None, at="x")])}
        uma.gravar_livro(antes)
        for maquina in ("pc", "vps"):
            self.recursos(maquina, folga=False, motivo=SEM_MEMORIA)
        self.cota("rejected", "rejected")
        with mock.patch.object(uma, "do_texto", return_value=[uma.Alvo("dono/test", 7, pr)]):
            self.spawn("junta", type="merge", pr="7")
        self.assertEqual(uma.ler_livro()[pr]["etapa"], "merge")
        self.tirar("t-junta")
        self.assertEqual(uma.ler_livro(), antes)

    def test_com_uma_rodada_andando_espera_a_vez_e_recusa(self):
        self.encher("um")
        abridor = self.crew.module("crew_fila_abrir")
        with abridor.vez(), mock.patch.object(abridor, "ESPERA_DA_VEZ_SEGUNDOS", 0):
            self.assertIn("abrindo", self.recusa("t-um"))
        self.assertEqual(self.nomes_na_fila(), ["t-um"])

    def test_solta_a_revisao_reservada_da_pr(self):
        for maquina in ("pc", "vps"):
            self.recursos(maquina, folga=False, motivo=SEM_MEMORIA)
        uma = self.crew.module("crew_uma_revisao")
        with mock.patch.object(self.crew.module("crew_fila"), "motivo_da_maquina", return_value="espera"):
            self.spawn("revisa", type="review")
        self.assertEqual([entrada["worker"] for entrada in uma.ler_livro().values()], ["t-revisa"])
        self.tirar("t-revisa")
        self.assertEqual(uma.ler_livro(), {})
