import json
import os

from scripts.test_crew_fila import SEM_DISCO, SEM_MEMORIA, FilaCase


class QuandoOSpawnNaoFixaAMaquina(FilaCase):
    def onde(self, **extra):
        return self.spawn(dry_run=True, **dict(dict(host=None), **extra))

    def test_tenta_a_vps_primeiro(self):
        self.assertEqual(self.onde()["host"], "vps")

    def test_vps_sem_folga_cai_no_pc(self):
        self.recursos("vps", folga=False, motivo=SEM_MEMORIA)
        self.assertNotIn("host", self.onde())

    def test_repo_que_nao_esta_clonado_na_vps_cai_no_pc(self):
        self.clonado = False
        self.assertNotIn("host", self.onde())

    def test_vps_que_nao_responde_cai_no_pc(self):
        self.vps_fora = True
        self.assertNotIn("host", self.onde())

    def test_nenhuma_com_folga_entra_na_fila_com_os_dois_motivos(self):
        self.recursos("vps", folga=False, motivo=SEM_MEMORIA)
        self.recursos("pc", folga=False, motivo=SEM_DISCO)
        feito = self.onde()
        self.assertTrue(feito["queued"])
        self.assertIn("VPS: sem Folga no VPS: " + SEM_MEMORIA, feito["espera"])
        self.assertIn("PC: sem Folga no PC: " + SEM_DISCO, feito["espera"])

    def test_vps_fora_do_ar_nao_e_tentada_de_novo_antes_de_um_minuto(self):
        self.vps_fora = True
        self.onde()
        self.clock.now += 59
        self.assertNotIn("host", self.onde())
        self.assertEqual(self.ssh_feitos, ["vps"])

    def test_na_vps_o_repo_sem_clone_espera_em_vez_de_cair_nela_mesma(self):
        self.crew.module("crew_recursos").aqui = lambda: "vps"
        self.clonado = False
        feito = self.onde()
        self.assertTrue(feito["queued"])
        self.assertIn("o repo não está clonado na VPS", feito["espera"])

    def test_host_local_prende_ao_pc_mesmo_com_a_vps_livre(self):
        self.assertNotIn("host", self.onde(host="local"))

    def test_host_local_espera_pelo_pc(self):
        self.recursos("pc", folga=False, motivo=SEM_MEMORIA)
        self.assertTrue(self.onde(host="local")["queued"])

    def test_host_do_repo_prende_a_tarefa(self):
        with open(os.environ["CREW_REPOS"], "w", encoding="utf-8") as f:
            json.dump({"Test": dict(path=self.repo, remote="none", short="t", branch="pi/{task}", default_branch="main", host="vps")}, f)
        self.recursos("vps", folga=False, motivo=SEM_MEMORIA)
        self.assertTrue(self.onde()["queued"])


class QuandoAFilaLeOsClonesNaVps(FilaCase):
    def test_a_rodada_le_a_vps_uma_vez_so_e_guarda_a_leitura_por_um_minuto(self):
        self.clonado = False
        self.recursos(folga=False, motivo=SEM_MEMORIA)
        for task in ("um", "dois", "tres"):
            self.spawn(task, host=None)
        fila = self.crew.module("crew_fila")
        self.clock.now += 60
        self.ssh_feitos.clear()
        fila.rodada()
        self.assertEqual(self.ssh_feitos, ["vps"])
        self.clock.now += 59
        fila.rodada()
        self.assertEqual(self.ssh_feitos, ["vps"])
        self.clock.now += 1
        fila.rodada()
        self.assertEqual(self.ssh_feitos, ["vps", "vps"])
        self.assertEqual(self.nomes_na_fila(), ["t-um", "t-dois", "t-tres"])
        self.assertIn("o repo não está clonado na VPS", self.fila()[0]["espera"])
