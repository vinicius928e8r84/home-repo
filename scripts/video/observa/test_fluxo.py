import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts.video import cli
from scripts.video.observa import ciclo, fluxo

DIA = "2026-12-18T"


def ev(kind, worker, hhmm, **mais):
    return {"at": f"{DIA}{hhmm}:00+01:00", "kind": kind, "worker": worker, **mais}


def pr(numero=300, ramo="pi/edita", titulo="Vídeo: parte 3 v2", **mais):
    criada, mesclada = mais.get("criada", "10:00"), mais.get("mesclada", "18:00")
    return {"number": numero, "headRefName": ramo, "title": titulo, "createdAt": f"{DIA}{criada}:00+01:00",
            "mergedAt": f"{DIA}{mesclada}:00+01:00" if mesclada else None, "state": mais.get("estado", "MERGED")}


FLUXO_DO_DONO = [
    ev("spawned", "home-edita", "09:00", type="implement"),
    ev("closed", "home-edita", "10:30"),
    ev("spawned", "home-rev300", "10:40", type="review"),
    ev("report_written", "home-rev300", "11:00"),
    ev("fila_espera", "home-fix300", "11:30", minutos=20),
    ev("spawned", "home-fix300", "11:40", type="fix"),
    ev("report_written", "home-fix300", "12:40"),
    ev("spawned", "home-fix300b", "14:00", type="fix"),
    ev("report_written", "home-fix300b", "14:30"),
]


def agrupar(eventos):
    saida = {}
    for e in eventos:
        saida.setdefault(e["worker"], []).append(e)
    return saida


def medir(p=None, eventos=FLUXO_DO_DONO):
    return fluxo.medir_pr(p or pr(), agrupar(eventos), ciclo.hora(f"{DIA}23:00:00+01:00"))


def etapas(m):
    return [(t["etapa"], t["minutos"]) for t in m["trechos"]]


class AsSeisEtapas(unittest.TestCase):
    def test_o_fluxo_do_dono_sai_nas_seis_etapas_com_as_esperas(self):
        m = medir()
        self.assertEqual(etapas(m), [
            ("implementar", 60), ("espera do chief", 40), ("revisar", 20), ("espera do chief", 10), ("fila do crew", 30),
            ("consertar", 60), ("provar", 80), ("consertar de novo", 30), ("provar e mesclar", 210)])
        self.assertEqual(sum(n for _, n in etapas(m)), m["total_min"])

    def test_o_fluxo_do_dono_sem_desvio_alem_da_espera(self):
        self.assertEqual(medir()["desvios"], ["espera pelo chief de 0h40 antes de home-rev300"])

    def test_pr_aberta_conta_ate_agora(self):
        self.assertEqual(etapas(medir(pr(mesclada=None, estado="OPEN")))[-1], ("em aberto", 510))

    def test_so_as_prs_de_video(self):
        prs = [pr(), pr(301, "pi/pi110", "Pi do crew sobe de versão")]
        self.assertEqual([m["pr"] for m in fluxo.medir(prs, agrupar(FLUXO_DO_DONO), ciclo.hora(f"{DIA}23:00:00+01:00"))], [300])

    def test_linhas_somam_por_etapa_e_contam_desvios(self):
        texto = "\n".join(fluxo.linhas([medir()]))
        self.assertIn("#300 9h00: implementar 1h00", texto)
        self.assertIn("PRs com desvio: segunda revisão 0, PR nova para o conserto 0, espera pelo chief 1", texto)

    def test_mutante_segunda_revisao_e_desvio(self):
        eventos = FLUXO_DO_DONO + [ev("spawned", "home-rev300b", "15:00", type="review"), ev("report_written", "home-rev300b", "15:20")]
        self.assertIn("2 revisões (home-rev300, home-rev300b)", medir(eventos=eventos)["desvios"])

    def test_mutante_conserto_em_pr_nova_e_desvio(self):
        m = medir(pr(301, "pi/fix300"), [ev("spawned", "home-fix300", "11:40", type="fix"), ev("report_written", "home-fix300", "12:40")])
        self.assertIn("PR nova para o conserto da #300", m["desvios"])
        self.assertEqual(medir(pr(300, "pi/fix300"), [])["desvios"], [])

    def test_mutante_espera_curta_do_chief_nao_e_desvio(self):
        m = medir(pr(criada="10:30"), [ev("spawned", "home-edita", "09:00", type="implement"), ev("closed", "home-edita", "10:30"),
                           ev("spawned", "home-rev300", "10:44", type="review"), ev("report_written", "home-rev300", "11:00")])
        self.assertEqual(m["desvios"], [])

    def test_mutante_fila_conta_da_entrada(self):
        self.assertIn(("fila do crew", 30), etapas(medir()))

    def test_mutante_vao_entre_dois_consertos_e_provar(self):
        self.assertIn(("provar", 80), etapas(medir()))

    def test_mutante_implementador_que_conserta_entre_revisoes(self):
        eventos = [ev("spawned", "home-edita", "09:00", type="implement"), ev("closed", "home-edita", "10:30"),
                   ev("spawned", "home-rev300", "10:40", type="review"), ev("report_written", "home-rev300", "11:00"),
                   ev("told", "home-edita", "11:10"), ev("pr_ready_review", "home-edita", "12:10", number=300),
                   ev("spawned", "home-rev300b", "12:30", type="review"), ev("report_written", "home-rev300b", "12:50")]
        self.assertEqual(etapas(medir(eventos=eventos))[3:6], [("espera do chief", 10), ("consertar (o implementador)", 60), ("espera do chief", 20)])

    def test_mutante_pronta_antes_da_revisao_estende_a_implementacao(self):
        eventos = [ev("spawned", "home-edita", "09:00", type="implement"), ev("report_written", "home-edita", "09:30"),
                   ev("pr_ready_review", "home-edita", "10:20", number=300), ev("pr_ready_review", "home-edita", "12:00", number=300),
                   ev("spawned", "home-rev300", "10:40", type="review"), ev("report_written", "home-rev300", "11:00")]
        self.assertEqual(etapas(medir(eventos=eventos))[0], ("implementar", 80))

    def test_mutante_pr_aberta_fica_fora_da_soma(self):
        abertas = medir(pr(mesclada=None, estado="OPEN"))
        self.assertNotIn("em aberto", fluxo.soma_por_etapa([abertas]))


class Comando(unittest.TestCase):
    def test_o_comando_le_as_prs_e_o_estado(self):
        with tempfile.TemporaryDirectory() as pasta:
            with open(os.path.join(pasta, "events.jsonl"), "w", encoding="utf-8") as arquivo:
                arquivo.write("".join(json.dumps(e) + "\n" for e in FLUXO_DO_DONO))
            prs = os.path.join(pasta, "prs.json")
            with open(prs, "w", encoding="utf-8") as arquivo:
                json.dump([dict(pr(), createdAt="2026-12-18T09:00:00Z", mergedAt="2026-12-18T17:00:00Z")], arquivo)
            saida, erro = io.StringIO(), io.StringIO()
            with redirect_stdout(saida), redirect_stderr(erro):
                codigo = cli.main(["observar", "fluxo", prs, "--estado", pasta, "--saida", os.path.join(pasta, "f.json")])
            self.assertEqual((codigo, erro.getvalue()), (0, ""))
            self.assertIn("#300 9h00", saida.getvalue())

    def test_lista_que_nao_e_do_gh_sai_com_codigo_2(self):
        with tempfile.TemporaryDirectory() as pasta:
            prs = os.path.join(pasta, "prs.json")
            with open(prs, "w", encoding="utf-8") as arquivo:
                json.dump([{"number": 1}], arquivo)
            open(os.path.join(pasta, "events.jsonl"), "w").close()
            saida, erro = io.StringIO(), io.StringIO()
            with redirect_stdout(saida), redirect_stderr(erro):
                codigo = cli.main(["observar", "fluxo", prs, "--estado", pasta])
        self.assertEqual(codigo, 2)
        self.assertIn("gh pr list", erro.getvalue())


if __name__ == "__main__":
    unittest.main()
