import json
import os

from scripts.test_crew_vigia import VigiaCase


class Acorda(VigiaCase):
    def setUp(self):
        super().setUp()
        self.chief_com_turnos(5)

    def chief_com_turnos(self, n):
        pasta = os.path.join(self.state, "_chief")
        os.makedirs(pasta, exist_ok=True)
        with open(os.path.join(pasta, "chief.json"), "w") as f:
            json.dump(dict(state="idle", turns=n), f)

    def ask(self, ident="P1", worker="w"):
        with open(os.path.join(self.state, "decisions.jsonl"), "a") as f:
            f.write(json.dumps(dict(id=ident, worker=worker, status="open", question="q", repo="r", at="2026-01-01T00:00:00+00:00")) + "\n")

    def parados(self):
        return [a for a in self.avisos() if "esperando o chief" in a]

    def test_nao_acorda_antes_de_20_minutos(self):
        self.ask()
        self.rodada(10)
        self.assertEqual(self.parados(), [])

    def test_acorda_uma_vez_por_estado(self):
        self.ask()
        self.rodada(1)
        self.rodada(25)
        self.assertEqual(len(self.parados()), 1)
        self.assertIn("P1", self.parados()[0])
        self.rodada(30)
        self.assertEqual(len(self.parados()), 1)

    def test_item_novo_acorda_de_novo(self):
        self.ask()
        self.rodada(1)
        self.rodada(25)
        self.ask("P2")
        self.rodada(1)
        self.assertEqual(len(self.parados()), 2)

    def test_turno_do_chief_zera_o_relogio(self):
        self.ask()
        self.rodada(1)
        self.rodada(15)
        self.chief_com_turnos(6)
        self.rodada(15)
        self.assertEqual(self.parados(), [])

    def test_sem_trabalho_nao_acorda(self):
        self.rodada(1)
        self.rodada(60)
        self.assertEqual(self.parados(), [])

    def test_ask_para_o_dono_nao_acorda_o_chief(self):
        self.ask("D1")
        self.rodada(1)
        self.rodada(60)
        self.assertEqual(self.parados(), [])

    def relatorio(self, texto, nome="t-job"):
        meta = self.add_worker(nome)
        with open(meta["report"], "w", encoding="utf-8") as f:
            f.write(texto)

    def test_pergunta_no_relatorio_avisa_na_hora(self):
        self.relatorio("**Resultado**: parcial\n\n## Decisão que preciso\nUsamos A ou B?\n")
        self.rodada(1)
        self.assertIn("pergunta no relatório: t-job", self.parados()[0])

    def test_pergunta_no_relatorio_com_ask_aberto_nao_avisa(self):
        self.relatorio("## Opções\nA ou B?\n")
        self.ask(worker="t-job")
        self.rodada(1)
        self.assertEqual([a for a in self.parados() if "pergunta no" in a], [])

    def test_relatorio_sem_pergunta_nao_avisa(self):
        self.relatorio("## Falta\nnada\n\n## Sugestões\nnenhuma?\n\n## Decisão que preciso\nnenhuma\n")
        self.rodada(1)
        self.assertEqual(self.parados(), [])

    def test_pr_pronta_acorda_depois_de_20_minutos(self):
        self.add_worker()
        self.add_events([dict(kind="pr_ready_review", worker="t-job", repo="r", number=7, head="a" * 40, title="T")])
        self.rodada(1)
        self.rodada(25)
        self.assertTrue(any("PR pronta: r#7" in a for a in self.parados()))

    def test_opcoes_avaliadas_de_pesquisa_nao_e_pergunta(self):
        self.relatorio("## Opções avaliadas\nA e B foram descartadas.\n")
        self.rodada(1)
        self.assertEqual(self.parados(), [])

    def test_pergunta_em_lista_com_hifen_avisa(self):
        self.relatorio("## Decisão que preciso\n- Usamos A ou B?\n")
        self.rodada(1)
        self.assertIn("pergunta no relatório", self.parados()[0])

    def test_aviso_so_traz_o_que_e_novo(self):
        self.ask()
        self.rodada(1)
        self.rodada(25)
        self.ask("P2")
        self.rodada(1)
        self.assertNotIn("P1", self.parados()[1])
        self.assertIn("P2", self.parados()[1])

    def test_pergunta_urgente_nao_consome_o_ask_antes_dos_20_minutos(self):
        self.ask()
        self.relatorio("## Opções\nA ou B?\n")
        self.rodada(1)
        self.assertNotIn("P1", self.parados()[0])
        self.rodada(25)
        self.assertTrue(any("P1" in a for a in self.parados()[1:]))

    def test_pr_de_worker_fechado_nao_consulta_o_github(self):
        chamadas = []
        self.modulo.viva = lambda *a: chamadas.append(a)
        eventos = [dict(kind="pr_ready_review", worker="fechado%d" % n, repo="r", number=n, head="a" * 40, title="T") for n in range(50)]
        self.assertEqual(self.crew.module("crew_acorda").prs_prontas(eventos, {}), set())
        self.assertEqual(chamadas, [])

    def test_secao_sem_interrogacao_nao_e_pergunta(self):
        self.relatorio("## Opções\nA e B foram descartadas.\n")
        self.rodada(1)
        self.assertEqual(self.parados(), [])
