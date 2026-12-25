import json
import os
import signal
import unittest
from unittest import mock

from scripts.test_crew_fila_sem_painel import FilaQueCai, VpsDeMentira


def morrer(*_):
    os.kill(os.getpid(), signal.SIGKILL)


@unittest.skipUnless(hasattr(os, "fork"), "sem fork não há processo do Vigia para matar no meio")
class OVigiaMorreAbrindo(VpsDeMentira):
    def folgar(self):
        caminho = self.crew.module("crew_recursos").arquivo("pc")
        leitura = dict(self.crew.file_state(caminho), cpu=dict(carga_5m=1.0), memoria=dict(livre_mb=20000))
        self.crew.write_text(caminho, json.dumps(leitura))

    def morrer_na_rodada(self, dono, nome, substituto=morrer):
        filho = os.fork()
        if not filho:
            setattr(dono, nome, substituto)
            try:
                self.rodadas()
            finally:
                os._exit(0)
        self.assertEqual(os.WTERMSIG(os.waitpid(filho, 0)[1]), signal.SIGKILL)

    def test_morto_ao_abrir_a_primeira_nao_perde_nenhuma(self):
        self.encher("um", "dois", "tres")
        self.folgar()
        self.morrer_na_rodada(self.crew, "cmd_spawn")
        self.assertEqual(sorted(self.nomes_na_fila()), ["t-dois", "t-tres", "t-um"])
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-dois", "t-tres", "t-um"], []))

    def test_a_que_matou_o_vigia_deixa_as_outras_irem_antes(self):
        self.encher("um", "dois")
        self.morrer_na_rodada(self.crew, "cmd_spawn")
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-dois"], ["t-um"]))

    def test_morto_depois_de_abrir_nao_abre_a_mesma_de_novo(self):
        self.encher("um", "dois")
        abrir = self.crew.cmd_spawn
        self.morrer_na_rodada(self.crew, "cmd_spawn", lambda pedido: morrer(abrir(pedido)))
        self.assertEqual(self.abertos(), ["t-um"])
        self.rodadas()
        self.assertEqual((self.nomes_na_fila(), self.quantos("spawned"), self.quantos("spawn_failed")), (["t-dois"], 1, 0))

    def test_aberta_e_fechada_antes_do_vigia_voltar_nao_abre_de_novo(self):
        self.encher("um")
        abrir = self.crew.cmd_spawn
        self.morrer_na_rodada(self.crew, "cmd_spawn", lambda pedido: morrer(abrir(pedido)))
        meta = self.crew.read_meta("t-um")
        self.crew.write_meta(dict(meta, closed=self.crew.now()))
        self.rodadas()
        self.assertEqual((self.nomes_na_fila(), self.quantos("spawned"), self.quantos("spawn_failed")), ([], 1, 0))

    def test_morto_com_o_worktree_pronto_abre_uma_vez_na_volta(self):
        for tarefa, dono, nome in (("sem-meta", self.crew, "write_meta"), ("sem-aba", self.crew, "crew_workspace")):
            with self.subTest(tarefa):
                self.encher(tarefa)
                self.clock.now += 1
                self.morrer_na_rodada(dono, nome)
                self.assertTrue(os.path.isdir(self.pasta(tarefa)))
                self.rodadas()
                self.assertEqual((self.nomes_na_fila(), self.quantos("spawn_failed")), ([], 0))
                self.assertIn("t-" + tarefa, self.abertos())
                self.crew.write_meta(dict(self.crew.read_meta("t-" + tarefa), closed=self.crew.now()))


class DuasRodadasJuntas(FilaQueCai):
    def test_a_segunda_rodada_nao_abre_o_que_a_primeira_esta_abrindo(self):
        self.encher("um", "dois")
        pedidos = []

        def abrir(pedido):
            pedidos.append(pedido.task)
            if len(pedidos) == 1:
                self.rodadas()
            self.add_worker("t-" + pedido.task)

        with mock.patch.object(self.crew, "cmd_spawn", abrir):
            self.rodadas()
        self.assertEqual(pedidos.count("um"), 1)

    def test_a_fila_no_formato_de_antes_continua_abrindo(self):
        self.encher("um")
        caminho = self.crew.module("crew_fila").arquivo()
        tarefa, = json.loads(self.crew.file_text(caminho))["tarefas"]
        self.assertEqual(set(tarefa), {"name", "tipo", "t", "desde", "espera", "pedido"})
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], []))


class SoAFilaPedeOVigia(FilaQueCai):
    def setUp(self):
        super().setUp()
        self.ligados = []
        self.crew.start_watcher = self.ligados.append
        self.crew.watcher_alive = lambda: bool(self.ligados)

    def so_a_fila(self):
        self.encher("um")
        self.ligados.clear()

    def test_o_guard_religa_o_vigia(self):
        self.so_a_fila()
        self.assertTrue(self.crew.module("crew_coracao").guardar(5)["revived"])
        self.assertEqual(len(self.ligados), 1)

    def test_o_ensure_watcher_religa_o_vigia(self):
        self.so_a_fila()
        self.crew.ensure_watcher()
        self.assertEqual(len(self.ligados), 1)

    def test_sem_fila_e_sem_worker_ninguem_religa(self):
        self.crew.ensure_watcher()
        self.assertFalse(self.crew.module("crew_coracao").guardar(5)["revived"])
        self.assertEqual(self.ligados, [])
