import argparse
import json
import os
import unittest
from unittest import mock

from scripts.test_crew import git
from scripts.test_crew_fila_sem_painel import VpsDeMentira
from scripts.test_crew_uma_revisao import Base, GhFalso, argumentos

PR = "dono/test#5"
LINK = "https://github.com/dono/test/pull/5"
FORA_DA_FILA = {"cmd", "fn", "help", "dry_run", "request_file"}


class ATarefaLevaOsCampos(VpsDeMentira):
    def setUp(self):
        super().setUp()
        triagem = self.crew.module("crew_triagem_pedido")
        triagem.conferir = triagem.conferir_original
        self.uma = self.crew.module("crew_uma_revisao")
        self.uma.chamar_gh = GhFalso()

    def test_registro_apagado_do_livro_nao_derruba_a_tarefa(self):
        self.encher("um", type="implement", triagem="fazer: vale para todos")
        self.uma.gravar_livro({})
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila(), self.quantos("spawn_failed")), (["t-um"], [], 0))
        self.assertEqual(self.uma.ler_livro()["tarefa:t-um"]["triagem"]["rota"], "fazer")
        self.assertEqual(self.crew.file_text(self.crew.read_meta("t-um")["brief"]).count("Rota: fazer."), 1)

    def test_ficha_de_antes_sem_o_campo_tambem_abre(self):
        self.encher("um", type="implement", triagem="fazer: vale para todos")
        fila = self.crew.module("crew_fila")
        tarefa, = fila.ler()
        for campo in ("triagem", "etapa", "pr", "outra_revisao_do_dono"):
            tarefa["pedido"].pop(campo, None)
        fila.gravar([tarefa])
        self.uma.gravar_livro({})
        self.rodadas()
        self.assertEqual((self.abertos(), self.nomes_na_fila()), (["t-um"], []))

    def test_conserto_de_pr_continua_conserto_ao_abrir(self):
        revisada = {PR: {"etapa": "review"}}
        self.uma.gravar_livro(revisada)
        self.encher("um", type="research", etapa="fix", pr=LINK, triagem="fazer: a revisão achou")
        self.uma.gravar_livro(revisada)
        self.rodadas()
        self.assertEqual(self.abertos(), ["t-um"])
        self.assertEqual(self.uma.ler_livro()[PR]["etapa"], "fix")

    def test_revisao_liberada_pelo_dono_continua_liberada_e_anotada_uma_vez(self):
        self.uma.chamar_gh.comentarios[("dono/test", 5)] = ["Registro de revisão independente\nRevisor: outro"]
        with mock.patch.object(self.crew.module("crew_fila"), "motivo_da_cota", lambda *argumentos: "cota perto do limite"):
            self.assertTrue(self.spawn("um", type="review", revisa=[PR], outra_revisao_do_dono="pode revisar de novo")["queued"])
        self.tirar_o_github()
        self.rodadas(2)
        self.assertEqual(len(self.uma.ler_livro()[PR]["autorizadas"]), 1)
        self.devolver_o_github()
        self.uma.gravar_livro({})
        self.rodadas()
        self.assertEqual((self.abertos(), len(self.uma.ler_livro()[PR]["autorizadas"])), (["t-um"], 1))

    def test_todo_campo_do_spawn_vai_no_pedido(self):
        self.encher("um", triagem="fazer: comum")
        campos = set()
        ler = argparse.ArgumentParser.parse_args

        def espiar(parser, *resto):
            spawn = next(acao for acao in parser._actions if isinstance(acao, argparse._SubParsersAction)).choices["spawn"]
            campos.update(acao.dest for acao in spawn._actions)
            return ler(parser, *resto)

        with mock.patch.object(argparse.ArgumentParser, "parse_args", espiar), mock.patch("sys.argv", ["crew.py", "fila"]), mock.patch("builtins.print"):
            self.crew.main()
        tarefa, = self.crew.module("crew_fila").ler()
        self.assertIn("triagem", campos)
        self.assertEqual(campos - FORA_DA_FILA - set(tarefa["pedido"]), set())


class QualquerFalhaDevolve(VpsDeMentira):
    def test_falha_que_nao_e_do_ambiente_volta_com_o_motivo_e_avisa_uma_vez(self):
        self.encher("um")
        os.rename(self.repo, self.repo + ".fora")
        self.rodadas(3)
        self.assertEqual((self.nomes_na_fila(), self.abertos(), self.quantos("spawn_failed")), (["t-um"], [], 1))
        self.assertIn("is missing", self.esperas()["t-um"])
        os.rename(self.repo + ".fora", self.repo)
        self.rodadas()
        self.assertEqual((self.nomes_na_fila(), self.abertos()), ([], ["t-um"]))

    def test_a_recusada_nao_segura_a_de_tras(self):
        self.encher("um", "dois")
        abrir = self.crew.cmd_spawn

        def recusar_a_primeira(pedido):
            if pedido.task == "um":
                raise self.crew.Fail("triagem", "Veio None.")
            return abrir(pedido)

        with mock.patch.object(self.crew, "cmd_spawn", recusar_a_primeira):
            self.rodadas()
        self.assertEqual((self.nomes_na_fila(), self.abertos()), (["t-um"], ["t-dois"]))
        self.assertIn("Veio None", self.esperas()["t-um"])

    def test_sem_aba_no_herdr_a_tarefa_nao_conta_como_aberta(self):
        self.encher("um")
        with mock.patch.object(self.crew, "crew_workspace", side_effect=self.crew.Fail("pane", "sem workspace")):
            self.rodadas(2)
        self.assertEqual((self.nomes_na_fila(), self.abertos(), self.quantos("spawn_failed")), (["t-um"], [], 1))
        self.rodadas()
        self.assertEqual((self.nomes_na_fila(), self.abertos()), ([], ["t-um"]))
        self.assertEqual(git(self.repo, "worktree", "list").count("Test-um"), 1)


    def test_erro_inesperado_com_o_painel_ja_criado_avisa_e_nao_abre_outro(self):
        self.encher("um")
        with mock.patch.object(self.crew, "deliver_brief", side_effect=ValueError("inesperado")):
            self.rodadas(2)
        self.assertEqual((self.nomes_na_fila(), self.abertos(), self.quantos("spawn_failed")), ([], ["t-um"], 1))
        self.assertEqual(len(self.herdr.launched), 1)


class OLivroComTrava(Base):
    def setUp(self):
        super().setUp()
        self.triagem = self.crew.module("crew_triagem_pedido")
        os.makedirs(self.state, exist_ok=True)

    def no_meio_do_gh(self, fazer):
        def chamar(pedido):
            if not self.ja_fez:
                self.ja_fez = True
                self.mod.chamar_gh = self.gh
                fazer()
            return self.gh(pedido)

        self.ja_fez = False
        self.mod.chamar_gh = chamar

    def em_outro_processo(self, fazer):
        filho = os.fork()
        if filho:
            return filho
        saida = 1
        try:
            fazer()
            saida = 0
        finally:
            os._exit(saida)

    @unittest.skipUnless(hasattr(os, "fork"), "sem fork não há dois processos no mesmo livro")
    def test_processos_ao_mesmo_tempo_nao_apagam_o_registro_um_do_outro(self):
        def registrar(processo):
            for vez in range(15):
                self.triagem.registrar("t-%d-%d" % (processo, vez), "fazer", "comum")

        filhos = [self.em_outro_processo(lambda processo=processo: registrar(processo)) for processo in range(4)]
        self.assertEqual([os.waitpid(filho, 0)[1] for filho in filhos], [0] * 4)
        self.assertEqual(len(self.livro()), 60)

    @unittest.skipUnless(hasattr(os, "fork"), "sem fork não há dois processos no mesmo livro")
    def test_dois_processos_gravando_sem_a_trava_nunca_deixam_o_livro_estragado(self):
        def gravar(tamanho):
            for _ in range(300):
                self.mod.gravar_livro({"tarefa:t-%d" % n: {"triagem": {"rota": "fazer"}} for n in range(tamanho)})

        self.mod.gravar_livro({})
        filhos = [self.em_outro_processo(lambda tamanho=tamanho: gravar(tamanho)) for tamanho in (5, 400)]
        for _ in range(300):
            self.assertIn(len(self.mod.ler_livro()), (0, 5, 400))
        self.assertEqual([os.waitpid(filho, 0)[1] for filho in filhos], [0, 0])
        self.assertEqual([nome for nome in os.listdir(self.state) if nome.endswith(".tmp")], [])

    def test_o_que_outro_grava_durante_a_revisao_nao_se_perde(self):
        self.no_meio_do_gh(lambda: self.triagem.registrar("t-outra", "fazer", "comum"))
        self.revisar("rev-1", 5)
        self.assertEqual(set(self.livro()), {PR, "tarefa:t-outra"})

    def test_o_que_outro_grava_durante_o_conserto_nao_se_perde(self):
        self.mod.gravar_livro({PR: {"etapa": "review"}})
        self.no_meio_do_gh(lambda: self.triagem.registrar("t-outra", "fazer", "comum"))
        self.spawn("fix-1", "Conserte", etapa="fix", pr="5")
        self.assertEqual((self.livro()[PR]["etapa"], "tarefa:t-outra" in self.livro()), ("fix", True))

    def test_dois_revisores_ao_mesmo_tempo_so_um_reserva(self):
        self.no_meio_do_gh(lambda: self.revisar("rev-2", 5))
        with self.assertRaises(self.crew.Fail) as recusado:
            self.revisar("rev-1", 5)
        self.assertEqual((recusado.exception.step, self.livro()[PR]["worker"]), ("revisao", "t-rev-2"))

    def test_conserto_e_recusado_se_a_pr_andou_enquanto_ele_conferia(self):
        self.mod.gravar_livro({PR: {"etapa": "review"}})
        self.no_meio_do_gh(lambda: self.mod.gravar_livro({PR: {"etapa": "merge"}}))
        with self.assertRaises(self.crew.Fail) as recusado:
            self.spawn("fix-1", "Conserte", etapa="fix", pr="5")
        self.assertEqual((recusado.exception.step, self.livro()[PR]["etapa"]), ("etapa", "merge"))

    def test_toda_gravacao_do_livro_acontece_com_a_trava(self):
        gravar, travadas = self.mod.gravar_livro, []

        def conferir(livro):
            with open(self.mod.caminho_do_livro() + ".lock", "a+b") as trava:
                travadas.append(not self.crew.module("crew_fila").tentar_travar(trava))
            gravar(livro)

        self.mod.gravar_livro = conferir
        self.triagem.registrar("t-um", "fazer", "comum")
        self.revisar("rev-1", 5)
        self.spawn("fix-1", "Conserte", etapa="fix", pr="5")
        self.crew.module("crew_etapas").comando(argumentos(alvo="Test#5", marcar="prova", achou=None, limpa=True))
        self.mod.liberar(argumentos(reserva_de_revisao=[PR]), "t-rev-1")
        self.assertEqual(travadas, [True] * 5)
        self.assertEqual(self.livro()[PR]["etapa"], "prova")

    def test_livro_no_formato_de_antes_continua_valendo(self):
        with open(os.path.join(self.state, "_revisoes.json"), "w", encoding="utf-8") as f:
            json.dump({"tarefa:t-velha": {"triagem": {"rota": "fazer", "motivo": "comum", "at": "2026-12-20T00:00:00+00:00"}}}, f)
        self.assertTrue(self.triagem.ja_registrada("t-velha"))
        self.triagem.registrar("t-nova", "fazer", "comum")
        self.assertEqual(set(self.livro()), {"tarefa:t-velha", "tarefa:t-nova"})
