import contextlib
import io
import json
import os
import types

from scripts.test_crew_vigia import VigiaCase

ISSUE = (7, "Publicação atrasada")


class AtrasoCase(VigiaCase):
    def setUp(self):
        super().setUp()
        repos = os.environ["CREW_REPOS"]
        with open(repos, encoding="utf-8") as f:
            todos = json.load(f)
        todos["PerpetualMiner"] = dict(todos["Test"], remote="https://github.com/dono/PerpetualMiner")
        with open(repos, "w", encoding="utf-8") as f:
            json.dump(todos, f)
        self.logins = self.crew.module("logins")
        self.atraso = self.crew.module("crew_atraso")
        self.issues = []
        self.chamadas = []
        self.logins.gh = self.gh

    def gh(self, argv):
        if "issues?labels" not in argv[0]:
            return 1, "", "404"
        self.chamadas.append(argv)
        if isinstance(self.issues, Exception):
            raise self.issues
        return 0, "".join("%d\t%s\n" % issue for issue in self.issues), ""

    def board_text(self):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            self.crew.cmd_mesa(types.SimpleNamespace(json=False))
        return saida.getvalue()

    def avisos_de_atraso(self):
        return [e for e in self.events() if e["kind"] == "atraso_no_lead"]


class NoBoard(AtrasoCase):
    def test_sem_issue_aberta_nao_ha_linha(self):
        self.assertNotIn("ATRASO NO LEAD", self.board_text())

    def test_issue_aberta_vira_a_primeira_linha_do_board(self):
        self.issues = [ISSUE, (9, "Publicação atrasada")]
        self.assertEqual(self.board_text().splitlines()[0], "ATRASO NO LEAD: #7, #9")

    def test_pergunta_ao_github_pelo_rotulo_do_repo_certo(self):
        self.issues = [ISSUE]
        self.board_text()
        self.assertIn("labels=publicacao-atrasada&state=open", self.chamadas[0][0])
        self.assertTrue(self.chamadas[0][0].startswith("repos/"))

    def test_cache_de_dez_minutos(self):
        self.issues = [ISSUE]
        self.board_text()
        self.clock.now += 540
        self.board_text()
        self.assertEqual(len(self.chamadas), 1)
        self.clock.now += 120
        self.board_text()
        self.assertEqual(len(self.chamadas), 2)

    def test_github_fora_do_ar_mantem_o_que_ja_se_sabia(self):
        self.issues = [ISSUE]
        self.board_text()
        self.clock.now += 700
        self.issues = self.logins.Indisponivel("sem rede")
        self.assertEqual(self.board_text().splitlines()[0], "ATRASO NO LEAD: #7")
        self.assertEqual(self.crew.file_state(self.atraso.arquivo())["erro"], "sem rede")

    def test_issue_fechada_some_do_board(self):
        self.issues = [ISSUE]
        self.board_text()
        self.clock.now += 700
        self.issues = []
        self.assertNotIn("ATRASO NO LEAD", self.board_text())


class AvisoAoChief(AtrasoCase):
    def test_o_vigia_avisa_uma_vez_quando_a_issue_abre(self):
        self.issues = [ISSUE]
        avisos = self.rodada()
        self.assertEqual(len(avisos), 1)
        self.assertIn("ATRASO NO LEAD: PerpetualMiner#7 «Publicação atrasada»", avisos[0])
        self.clock.now += 700
        self.assertEqual(self.rodada(), avisos)
        self.assertEqual(len(self.avisos_de_atraso()), 1)

    def test_issue_nova_avisa_de_novo_so_ela(self):
        self.issues = [ISSUE]
        self.rodada()
        self.issues = [ISSUE, (9, "Publicação atrasada")]
        self.clock.now += 700
        self.assertIn("PerpetualMiner#9", self.rodada()[-1])
        self.assertEqual([e["number"] for e in self.avisos_de_atraso()], [7, 9])

    def test_issue_que_fechou_antes_do_aviso_nao_acorda_o_chief(self):
        self.add_events([dict(kind="atraso_no_lead", worker="PerpetualMiner", repo="PerpetualMiner", number=5, title="velha")])
        self.issues = []
        self.assertEqual(self.rodada(), [])
