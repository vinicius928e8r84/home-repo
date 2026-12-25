import json
import os

from scripts.test_crew import utc_minutes_ago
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

    def test_fila_que_nao_e_um_objeto_para_em_vez_de_virar_vazia(self):
        os.makedirs(self.state, exist_ok=True)
        with open(os.path.join(self.state, "_fila.json"), "w", encoding="utf-8") as f:
            f.write("[1]")
        with self.assertRaises(self.crew.Fail) as erro:
            self.fila()
        self.assertIn("_fila.json ilegível", erro.exception.error)

    def test_cota_recusada_sem_dizer_do_extra_segura_tudo(self):
        os.makedirs(self.state, exist_ok=True)
        with open(os.path.join(self.state, "_cota.json"), "w", encoding="utf-8") as f:
            json.dump(dict(at=utc_minutes_ago(0), status="rejected"), f)
        self.spawn()
        self.assertEqual(self.fila()[0]["espera"], "cota no limite: tudo espera o reset")

    def test_quem_entrou_durante_a_rodada_guarda_o_proprio_motivo(self):
        self.recursos(folga=False, motivo=SEM_MEMORIA)
        self.spawn()
        antes = self.fila()[0]["espera"]
        self.crew.module("crew_fila").anotar_a_rodada([], set())
        self.assertEqual(self.fila()[0]["espera"], antes)
