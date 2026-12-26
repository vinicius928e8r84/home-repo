import json
import os
import types
import unittest
from unittest import mock

from scripts import crew

PRONTA_AS = "2026-12-26T09:20:30Z"
EXIGIDOS = {"e2e (%d/12)" % n for n in range(1, 13)} | {"Testes rápidos", "Regras de revisão"}
FALTA = "falta o e2e, roda ao sair do rascunho"
RODADA = "51926986204"
CODESCENE = "CodeScene Code Health Review (pi/servico-fatia-3)"
DA_1359 = [
    dict(__typename="CheckRun", name=CODESCENE, status="COMPLETED", conclusion="FAILURE", workflowName="", startedAt="2026-12-26T09:40:14Z",
         detailsUrl="https://codescene.io/projects/88051/delta/results/9063474"),
    dict(__typename="CheckRun", name=CODESCENE, status="COMPLETED", conclusion="SUCCESS", workflowName="", startedAt="2026-12-26T09:40:15Z",
         detailsUrl="http://localhost:3003/1/delta-analysis/view/b787032b3db999e2373267ce3e2f717ca15e255a"),
]
with open(os.path.join(os.path.dirname(__file__), "test_crew_falta_e2e.json"), encoding="utf-8") as arquivo:
    REAIS = json.load(arquivo)


def check(nome, conclusao, em, execucao=RODADA):
    return dict(__typename="CheckRun", name=nome, status="COMPLETED" if conclusao else "QUEUED", conclusion=conclusao or "", startedAt=em,
                detailsUrl="https://github.com/x/y/actions/runs/%s/job/1" % execucao if execucao else "")


def real(numero, ate=None):
    dados = REAIS[str(numero)]
    return dict(number=numero, title="Real", state="OPEN", isDraft=dados["isDraft"], headRefName="pi/x", headRefOid=dados["headRefOid"],
                statusCheckRollup=[check(*linha) for linha in dados["checks"] if not ate or linha[2] < ate])


def com(pr, nome, conclusao):
    checks = [dict(c, conclusion=conclusao) if c["name"] == nome else c for c in pr["statusCheckRollup"]]
    return dict(pr, statusCheckRollup=checks)


def mais(pr, *checks):
    return dict(pr, statusCheckRollup=pr["statusCheckRollup"] + list(checks))


class FaltaE2e(unittest.TestCase):
    def setUp(self):
        self.prs, self.pronto = crew.module("crew_prs"), crew.module("crew_pronto")
        self.rascunho = real(1396, PRONTA_AS)

    def recusa(self, pr, nome):
        self.assertFalse(self.prs.so_falta_o_e2e(pr))
        self.assertEqual(self.prs.do_rascunho(pr), "espera conserto do CI")
        with self.assertRaises(crew.Fail) as erro:
            self.pronto.faltam(pr, EXIGIDOS)
        self.assertIn(nome, erro.exception.error)

    def test_rascunho_real_sem_e2e_pode_pedir_revisao(self):
        self.assertEqual(self.pronto.faltam(self.rascunho, EXIGIDOS), [])
        self.assertEqual(self.prs.do_rascunho(self.rascunho), "espera revisão")
        self.assertEqual(self.prs.estado(self.rascunho), "espera CI")

    def test_o_pedido_e_o_aviso_dizem_que_falta_o_e2e(self):
        avisos = []
        with mock.patch.object(self.pronto, "esperar", lambda _numero: self.rascunho), mock.patch.dict(os.environ, CREW_AGENT_NAME="x"), \
                mock.patch.object(crew, "read_meta", lambda _nome: dict(repo="PerpetualMiner")), \
                mock.patch.object(crew.module("crew_conversa"), "notice", lambda _quem, texto: avisos.append(texto)):
            self.pronto.comando(types.SimpleNamespace(pr=1396))
        self.assertIn(FALTA, avisos[0])
        self.assertIn(FALTA, crew.module("crew_rascunhos").citar(self.prs.resumir_pr(self.rascunho), True))

    def test_o_que_ainda_roda_ou_nao_apareceu_segura_o_pedido(self):
        rodando = mais(self.rascunho, check("Regras de revisão", None, "0001-01-01T00:00:00Z", "9"))
        self.assertEqual(self.pronto.faltam(rodando, EXIGIDOS | {"Outro"}), ["Outro", "Regras de revisão"])

    def test_e2e_que_falhou_de_verdade_continua_recusado(self):
        self.recusa(real(1269), "e2e (8/12)")
        so_o_e2e = com(real(1269), "Regras de revisão", "SUCCESS")
        self.recusa(so_o_e2e, "e2e (8/12)")

    def test_e2e_que_falhou_antes_no_mesmo_commit_continua_recusado(self):
        self.recusa(mais(self.rascunho, check("e2e (3/12)", "FAILURE", "2026-12-26T09:10:00Z", "9")), "e2e (3/12)")

    def test_pronto_pergunta_ao_github_se_e_rascunho(self):
        def gh(*comando):
            return json.dumps({campo: self.rascunho[campo] for campo in comando[comando.index("--json") + 1].split(",")})
        with mock.patch.object(self.pronto, "rodar", gh):
            self.assertEqual(self.pronto.faltam(self.pronto.ler(1396), EXIGIDOS), [])

    def test_qualquer_outro_vermelho_continua_recusado(self):
        for nome in ("Testes rápidos", "Regras do Firestore (emulador)", "Regras de revisão", "e2e com a Conexão real"):
            for conclusao in ("FAILURE", "CANCELLED", "TIMED_OUT"):
                with self.subTest(nome=nome, conclusao=conclusao):
                    self.recusa(com(self.rascunho, nome, conclusao), nome)

    def test_testes_ok_vermelho_por_outro_motivo_continua_recusado(self):
        sem_o_pulado = dict(self.rascunho, statusCheckRollup=[c for c in self.rascunho["statusCheckRollup"] if c["conclusion"] != "SKIPPED"])
        casos = {
            "nada foi pulado": sem_o_pulado,
            "outro job também foi pulado": com(self.rascunho, "Testes do complemento (Python 3.9)", "SKIPPED"),
            "só outro job foi pulado": com(sem_o_pulado, "Testes do complemento (Python 3.9)", "SKIPPED"),
            "o pulado é de outra rodada": mais(sem_o_pulado, check("e2e (${{ matrix.fatia }}/12)", "SKIPPED", "2026-12-26T09:19:00Z", "9")),
            "um e2e avulso pulado": mais(sem_o_pulado, check("e2e (1/12)", "SKIPPED", "2026-12-26T09:19:00Z")),
            "Testes ok cancelado": com(self.rascunho, "Testes ok", "CANCELLED"),
            "sem o link da rodada": dict(self.rascunho, statusCheckRollup=[dict(c, detailsUrl="") for c in self.rascunho["statusCheckRollup"]]),
        }
        for motivo, pr in casos.items():
            with self.subTest(motivo):
                self.recusa(pr, "Testes ok")

    def test_fora_do_rascunho_a_excecao_nao_vale(self):
        pronta = dict(self.rascunho, isDraft=False)
        self.assertFalse(self.prs.so_falta_o_e2e(pronta))
        self.assertEqual(self.prs.estado(pronta), "espera conserto do CI")
        with self.assertRaises(crew.Fail):
            self.pronto.faltam(pronta, EXIGIDOS)


class SoOMaisNovo(unittest.TestCase):
    def setUp(self):
        self.prs, self.pronto = crew.module("crew_prs"), crew.module("crew_pronto")

    def pede_conserto(self, pr, nome):
        self.assertEqual(self.prs.estado(pr), "espera conserto do CI")
        with self.assertRaises(crew.Fail) as erro:
            self.pronto.faltam(pr, set())
        self.assertIn(nome, erro.exception.error)

    def test_verde_de_outra_origem_nao_esconde_o_vermelho(self):
        for ordem in (DA_1359, DA_1359[::-1]):
            self.pede_conserto(mais(real(1261), *ordem), CODESCENE)
        um, outro = check("Conferir", "FAILURE", "2026-12-26T09:00:00Z"), check("Conferir", "SUCCESS", "2026-12-26T09:01:00Z")
        self.pede_conserto(mais(real(1261), dict(um, workflowName="A"), dict(outro, workflowName="B")), "Conferir")

    def test_contexto_de_status_tambem_tem_origem(self):
        def contexto(estado, em, link):
            return dict(__typename="StatusContext", context="Site", state=estado, startedAt=em, targetUrl=link)
        vermelho = contexto("FAILURE", "2026-12-26T09:00:00Z", "https://a.example/1")
        self.pede_conserto(mais(real(1261), vermelho, contexto("SUCCESS", "2026-12-26T09:01:00Z", "https://b.example/1")), "Site")
        novo = mais(real(1261), vermelho, contexto("SUCCESS", "2026-12-26T09:01:00Z", "https://a.example/2"))
        self.assertEqual(self.prs.estado(novo), "pronta para merge")

    def test_empate_de_horario_vale_o_vermelho(self):
        em = "2026-12-26T09:00:00Z"
        par = [check("Conferir", "FAILURE", em), check("Conferir", "SUCCESS", em)]
        for ordem in (par, par[::-1]):
            self.pede_conserto(mais(real(1261), *ordem), "Conferir")

    def test_vermelho_antigo_com_verde_novo_nao_pede_conserto(self):
        pronta = dict(real(1396), isDraft=False)
        self.assertEqual(self.prs.estado(pronta), "espera revisão")
        for numero in (1261, 1253):
            with self.subTest(numero):
                self.assertEqual(self.prs.estado(real(numero)), "pronta para merge")

    def test_vermelho_novo_com_verde_antigo_pede_conserto(self):
        pr = mais(real(1261), check("Testes rápidos", "FAILURE", "2027-01-01T00:00:00Z"))
        self.assertEqual(self.prs.estado(pr), "espera conserto do CI")

    def test_check_na_fila_e_o_mais_novo(self):
        for em in ("0001-01-01T00:00:00Z", None):
            with self.subTest(em):
                self.assertEqual(self.prs.estado(mais(real(1261), check("Testes rápidos", None, em))), "espera CI")


if __name__ == "__main__":
    unittest.main()
