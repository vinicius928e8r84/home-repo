import unittest

from scripts.test_crew import minutes_ago
from scripts.test_crew_vigia import VigiaCase, verde_com_registro


def pr_pronta(numero=12, head="a" * 40, worker="t-job"):
    return dict(kind="pr_ready_merge", worker=worker, repo="Test", number=numero, head=head, title="Titulo %d" % numero)


class RevisaoNaoTemPr(VigiaCase):
    def test_relatorio_de_revisao_de_pr_nao_acorda(self):
        self.add_worker(type="review", done_when="PRONTA PARA MESCLAR #12 <head>")
        self.add_events([dict(kind="report_written", worker="t-job")])
        self.assertEqual(self.rodada(), [])

    def test_relatorio_de_revisao_de_pr_vai_para_o_resumo(self):
        self.add_worker(type="review", done_when="PRONTA PARA MESCLAR #12 <head>")
        self.rodada(1)
        self.add_events([dict(kind="report_written", worker="t-job")])
        self.rodada(31)
        with open(self.state + "/resumo.md", encoding="utf-8") as f:
            self.assertIn("1 relatório de worker com PR ou de revisão de PR", f.read())

    def test_relatorio_de_revisao_sem_numero_de_pr_nao_acorda(self):
        self.add_worker(type="review", done_when="relatório HTML da arquitetura")
        self.add_events([dict(kind="report_written", worker="t-job")])
        self.assertEqual(self.rodada(), [])

    def test_relatorio_de_pesquisa_nao_acorda(self):
        self.add_worker(type="research", done_when="fatos reunidos")
        self.add_events([dict(kind="report_written", worker="t-job")])
        self.assertEqual(self.rodada(), [])

    def test_implement_cujo_pedido_diz_sem_pr_continua_acordando(self):
        for pedido in ("Só a análise, sem PR.", "Write the analysis. No PR."):
            self.add_worker(type="implement", request=pedido)
            self.add_events([dict(kind="report_written", worker="t-job")])
            self.assertIn("relatório sem PR: t-job", self.rodada()[0])

    def test_relatorio_que_diz_ainda_sem_pr_com_pedido_normal_acorda(self):
        meta = self.add_worker(type="implement", request="Implemente o item e abra a PR.")
        with open(meta["report"], "w", encoding="utf-8") as f:
            f.write("**Resultado**: parcial, ainda sem PR")
        self.add_events([dict(kind="report_written", worker="t-job")])
        self.assertIn("relatório sem PR: t-job", self.rodada()[0])

    def test_relatorio_de_implementacao_sem_pedido_de_sem_pr_acorda(self):
        self.add_worker(type="implement", request="Implemente o item.")
        self.add_events([dict(kind="report_written", worker="t-job")])
        self.assertIn("relatório sem PR: t-job", self.rodada()[0])


class PedidoRespondido(VigiaCase):
    def pedido(self, numero, respondido):
        self.crew.log_decision(dict(id=numero, at=minutes_ago(9), worker="t-job", repo="Test", question="q", recommend="r", status="open", para="chief"))
        if respondido:
            self.crew.log_decision(dict(id=numero, status="answered", answered_at=minutes_ago(1), answer="a"))
        self.add_events([dict(kind="question_for_chief", worker="t-job", id=numero, question="q")])

    def test_pergunta_e_pr_viram_um_item(self):
        self.add_worker()
        self.add_events([pr_pronta(), dict(kind="question_for_chief", worker="t-job", id="P1", question="PR #12 pronta?")])
        linhas = self.rodada()
        item, = self.crew.module("crew_vigia").entregar(linhas * 2).splitlines()
        self.assertIn("Test#12", item)
        self.assertEqual(item.count("P1"), 1)

    def test_pedido_ja_respondido_nao_acorda(self):
        self.add_worker()
        self.pedido("P4", respondido=True)
        self.assertEqual(self.rodada(), [])

    def test_pedido_em_aberto_acorda(self):
        self.add_worker()
        self.pedido("P4", respondido=False)
        self.assertIn("pergunta ao chief: P4", self.rodada()[0])

    def test_decisao_do_dono_respondida_nao_acorda(self):
        self.add_worker()
        self.crew.log_decision(dict(id="D9", at=minutes_ago(9), worker="t-job", repo="Test", question="q", status="open", para="dono"))
        self.crew.log_decision(dict(id="D9", status="answered", answered_at=minutes_ago(1), answer="a"))
        self.add_events([dict(kind="decision_needed", worker="t-job", id="D9", question="q")])
        self.assertEqual(self.rodada(), [])


class WorkerJaFechado(VigiaCase):
    def eventos(self, *extras):
        self.add_worker()
        self.add_events([dict(kind="spawned", worker="t-job")] + list(extras))

    def test_merge_depois_de_o_chief_fechar_o_worker_nao_acorda(self):
        self.eventos(dict(kind="closed", worker="t-job", merged=True), dict(kind="merged", worker="t-job"))
        self.assertEqual(self.rodada(), [])

    def test_merge_com_o_worker_aberto_acorda(self):
        self.eventos(dict(kind="merged", worker="t-job"))
        self.assertIn("branch mesclada: t-job", self.rodada()[0])

    def test_merge_de_worker_reaberto_com_o_mesmo_nome_acorda(self):
        self.eventos(dict(kind="closed", worker="t-job", merged=True), dict(kind="spawned", worker="t-job"), dict(kind="merged", worker="t-job"))
        self.assertIn("branch mesclada: t-job", self.rodada()[0])

    def test_pr_pronta_de_worker_fechado_e_mesclado_nao_acorda(self):
        self.eventos(pr_pronta(), dict(kind="closed", worker="t-job", merged=True))
        self.assertEqual(self.rodada(), [])

    def test_pr_pronta_de_worker_fechado_sem_merge_acorda(self):
        self.eventos(pr_pronta(), dict(kind="closed", worker="t-job", merged=False))
        self.assertIn("PR pronta para merge: Test#12", self.rodada()[0])


class PrJaEncerrada(VigiaCase):
    def test_pr_mesclada_no_github_nao_acorda_como_pronta(self):
        self.add_worker()
        self.prs = [dict(verde_com_registro(), state="MERGED")]
        self.add_events([pr_pronta()])
        self.assertEqual(self.rodada(), [])

    def test_pr_mesclada_ao_vivo_nao_acorda_mesmo_com_o_arquivo_velho(self):
        self.add_worker()
        self.prs = [verde_com_registro()]
        self.vivas[("Test", 12)] = dict(state="MERGED", head="a" * 40)
        self.add_events([pr_pronta()])
        self.assertEqual(self.rodada(), [])

    def test_pr_fechada_ao_vivo_nao_acorda(self):
        self.add_worker()
        self.prs = [verde_com_registro()]
        self.vivas[("Test", 12)] = dict(state="CLOSED", head="a" * 40)
        self.add_events([pr_pronta()])
        self.assertEqual(self.rodada(), [])

    def test_pr_aberta_ao_vivo_acorda_mesmo_com_o_arquivo_dizendo_mesclada(self):
        self.add_worker()
        self.prs = [dict(verde_com_registro(), state="MERGED")]
        self.vivas[("Test", 12)] = dict(state="OPEN", head="a" * 40)
        self.add_events([pr_pronta()])
        self.assertIn("PR pronta para merge: Test#12", self.rodada()[0])

    def test_pr_com_head_novo_nao_acorda_pelo_head_velho(self):
        self.add_worker()
        self.prs = [verde_com_registro("b" * 40)]
        self.add_events([pr_pronta()])
        self.assertEqual(self.rodada(), [])

    def test_pr_ainda_aberta_no_mesmo_head_acorda(self):
        self.add_worker()
        self.prs = [verde_com_registro()]
        self.add_events([pr_pronta()])
        self.assertIn("PR pronta para merge: Test#12", self.rodada()[0])


class AvisoVelho(VigiaCase):
    def fila(self, *nomes):
        self.crew.module("crew_fila").rodada = lambda: None
        self.crew.module("crew_fila").gravar([dict(name=n, tipo="implement", t=0, desde="", pedido=dict(repo="Test")) for n in nomes])

    def test_relatorio_de_worker_fechado_nao_acorda(self):
        for nome in ("home-fix290", "home-rev289"):
            self.add_worker(name=nome)
            self.add_events([dict(kind="spawned", worker=nome), dict(kind="report_written", worker=nome), dict(kind="closed", worker=nome)])
        self.assertEqual(self.rodada(), [])

    def test_relatorio_de_worker_aberto_continua_acordando(self):
        self.add_worker(name="home-fix290")
        self.add_events([dict(kind="spawned", worker="home-fix290"), dict(kind="report_written", worker="home-fix290")])
        self.assertIn("relatório sem PR: home-fix290", self.rodada()[0])

    def test_relatorio_de_worker_reaberto_com_o_mesmo_nome_acorda(self):
        self.add_worker(name="home-fix290")
        self.add_events([dict(kind="closed", worker="home-fix290"), dict(kind="spawned", worker="home-fix290"),
                         dict(kind="report_written", worker="home-fix290")])
        self.assertIn("relatório sem PR: home-fix290", self.rodada()[0])

    def test_espera_de_tarefa_que_ja_abriu_nao_acorda(self):
        self.fila()
        self.add_events([dict(kind="fila_espera", worker=nome, motivo="memória", minutos=70) for nome in ("home-fix291", "home-fix288")])
        self.assertEqual(self.rodada(), [])

    def test_espera_de_tarefa_ainda_na_fila_acorda(self):
        self.fila("home-fix291")
        self.add_events([dict(kind="fila_espera", worker=nome, motivo="memória", minutos=70) for nome in ("home-fix291", "home-fix288")])
        avisos = self.rodada()
        self.assertIn("home-fix291", avisos[0])
        self.assertNotIn("home-fix288", avisos[0])


if __name__ == "__main__":
    unittest.main()
