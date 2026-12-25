from scripts.test_crew_fila import SEM_DISCO, SEM_MEMORIA, FilaCase


class Fila(FilaCase):
    def test_o_quadro_diz_que_a_tarefa_foi_liberada(self):
        self.recursos(folga=False, motivo=SEM_MEMORIA)
        self.spawn()
        self.assertFalse(self.fila()[0]["liberada"])
        self.assertTrue(self.fila(liberar="t-job")[0]["liberada"])

    def test_merge_e_revisao_passam_na_frente_de_quem_chegou_antes(self):
        tarefas = [dict(tipo="implement", t=1), dict(tipo="review", t=2), dict(tipo="merge", t=3)]
        ordem = sorted(tarefas, key=self.crew.module("crew_fila").prioridade)
        self.assertEqual([t["tipo"] for t in ordem], ["review", "merge", "implement"])

    def test_a_rodada_troca_o_motivo_da_espera_pelo_de_agora(self):
        self.recursos(folga=False, motivo=SEM_MEMORIA)
        self.spawn()
        self.recursos(folga=False, motivo=SEM_DISCO)
        self.assertIn("disco", self.fila(andar=True)[0]["espera"])

    def test_uma_leitura_dos_clones_vale_para_todos_os_repos(self):
        fila = self.crew.module("crew_fila")
        self.crew.load = lambda nome: {"A": dict(path="~/a"), "B": dict(path="~/b")}
        for repo in ("~/a", "~/b"):
            fila.sem_clone_na_vps(dict(path=repo))
        self.assertEqual(self.ssh_feitos, ["vps"])
