import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts.video import cli
from scripts.video.observa import ciclo

DIA = "2026-12-18T"
FUSO = "+01:00"


def ev(kind, worker, hhmm, **mais):
    return {"at": f"{DIA}{hhmm}:00{FUSO}", "kind": kind, "worker": worker, **mais}


EVENTOS = [
    ev("fila_espera", "w-edita", "11:00", minutos=60),
    ev("spawned", "w-edita", "11:30", type="implement"),
    ev("pr_ready_review", "w-edita", "12:30"),
    ev("closed", "w-edita", "15:30"),
    ev("spawned", "w-revisa", "15:40", type="review"),
    ev("report_written", "w-revisa", "16:00"),
    ev("closed", "w-revisa", "16:01"),
    ev("spawned", "w-conserta", "16:30", type="fix"),
    ev("report_written", "w-conserta", "17:00"),
    ev("closed", "w-conserta", "17:00"),
]
VERSAO = {"versao": "v6", "notas_em": f"{DIA}09:30:00{FUSO}", "pronta_em": f"{DIA}17:45:00{FUSO}", "cadeia": ["w-edita", "w-revisa", "w-conserta"]}


def por_worker(eventos):
    saida = {}
    for e in eventos:
        saida.setdefault(e["worker"], []).append(e)
    return saida


def medida(versao=VERSAO, eventos=EVENTOS):
    return ciclo.medir_versao(versao, por_worker(eventos), ciclo.hora(f"{DIA}23:00:00{FUSO}"))


def etapas(m):
    return [(t["etapa"], t["minutos"]) for t in m["trechos"]]


class Trechos(unittest.TestCase):
    def test_a_cadeia_vira_trechos_que_somam_o_total(self):
        m = medida()
        self.assertEqual(etapas(m), [
            ("fila do crew", 90), ("espera do chief", 30), ("implementação", 60), ("parado sem relatório", 190),
            ("revisão", 20), ("espera do chief", 30), ("conserto", 30), ("merge, render, conferir e entrega", 45),
        ])
        self.assertEqual(sum(n for _, n in etapas(m)), m["total_min"])

    def test_versao_em_aberto_conta_ate_agora(self):
        m = medida({**VERSAO, "pronta_em": None})
        self.assertEqual(etapas(m)[-1], ("em aberto", 360))
        self.assertIsNone(m["pronta_em"])

    def test_as_tres_maiores_esperas(self):
        maiores = ciclo.maiores_esperas([medida()])
        self.assertEqual([(n, e) for n, _, e, _ in maiores], [(190, "parado sem relatório"), (90, "fila do crew"), (30, "espera do chief")])

    def test_linhas_dizem_o_total_e_as_esperas(self):
        texto = "\n".join(ciclo.linhas([medida()]))
        self.assertIn("v6: 8h15 das notas à versão", texto)
        self.assertIn("espera grande: 3h10 de parado sem relatório na v6, antes de w-revisa", texto)

    def test_mutante_trabalho_acaba_no_fechamento_quando_fecha_antes_do_pr(self):
        eventos = [e for e in EVENTOS if e["worker"] != "w-edita"] + [
            ev("spawned", "w-edita", "11:30", type="implement"), ev("closed", "w-edita", "12:00"), ev("pr_ready_review", "w-edita", "15:00")]
        self.assertIn(("implementação", 30), etapas(medida(eventos=eventos)))

    def test_mutante_fila_conta_da_entrada_e_nao_do_alarme(self):
        self.assertEqual(etapas(medida())[0], ("fila do crew", 90))

    def test_mutante_revisor_que_fecha_sem_relatorio_nao_vira_parado(self):
        eventos = [e for e in EVENTOS if not (e["worker"] == "w-revisa" and e["kind"] == "report_written")]
        nomes = [n for n, _ in etapas(medida(eventos=eventos))]
        self.assertEqual(nomes.count("parado sem relatório"), 1)

    def test_mutante_worker_aberto_antes_do_anterior_acabar_nao_conta_duas_vezes(self):
        eventos = EVENTOS + [ev("spawned", "w-par", "12:00", type="review"), ev("report_written", "w-par", "12:45")]
        m = medida({**VERSAO, "cadeia": ["w-edita", "w-par"], "pronta_em": f"{DIA}13:00:00{FUSO}"}, eventos)
        self.assertIn(("revisão", 15), etapas(m))
        self.assertEqual(sum(n for _, n in etapas(m)), m["total_min"])

    def test_mutante_tipo_fix_e_conserto(self):
        self.assertEqual(ciclo.ETAPA_DO_TIPO["fix"], "conserto")
        self.assertIn(("conserto", 30), etapas(medida()))


class Recusas(unittest.TestCase):
    def test_worker_sem_evento_e_recusado(self):
        with self.assertRaises(ciclo.ErroDoCiclo) as erro:
            medida({**VERSAO, "cadeia": ["fantasma"]})
        self.assertIn("fantasma", str(erro.exception))

    def test_hora_sem_fuso_e_recusada(self):
        with self.assertRaises(ciclo.ErroDoCiclo):
            ciclo.hora("2026-12-18T09:30:00")

    def test_ciclo_sem_cadeia_e_recusado(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "c.json")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump({"versoes": [{"versao": "v1", "notas_em": VERSAO["notas_em"]}]}, arquivo)
            with self.assertRaises(ciclo.ErroDoCiclo) as erro:
                ciclo.ler_ciclo(caminho)
        self.assertIn("cadeia", str(erro.exception))


class Comando(unittest.TestCase):
    def test_o_comando_le_o_estado_e_grava(self):
        with tempfile.TemporaryDirectory() as pasta:
            with open(os.path.join(pasta, "events.jsonl"), "w", encoding="utf-8") as arquivo:
                arquivo.write("".join(json.dumps(e) + "\n" for e in EVENTOS) + "linha quebrada\n")
            caminho = os.path.join(pasta, "c.json")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump({"versoes": [VERSAO]}, arquivo)
            saida, erro = io.StringIO(), io.StringIO()
            with redirect_stdout(saida), redirect_stderr(erro):
                codigo = cli.main(["observar", "ciclo", caminho, "--estado", pasta, "--saida", os.path.join(pasta, "m.json")])
            self.assertEqual((codigo, erro.getvalue()), (0, ""))
            self.assertIn("v6: 8h15", saida.getvalue())
            with open(os.path.join(pasta, "m.json"), encoding="utf-8") as arquivo:
                self.assertEqual(json.load(arquivo)[0]["total_min"], 495)

    def test_estado_sem_eventos_sai_com_codigo_2(self):
        with tempfile.TemporaryDirectory() as pasta:
            with open(os.path.join(pasta, "c.json"), "w", encoding="utf-8") as arquivo:
                json.dump({"versoes": [VERSAO]}, arquivo)
            saida, erro = io.StringIO(), io.StringIO()
            with redirect_stdout(saida), redirect_stderr(erro):
                codigo = cli.main(["observar", "ciclo", os.path.join(pasta, "c.json"), "--estado", pasta])
        self.assertEqual(codigo, 2)
        self.assertIn("events.jsonl", erro.getvalue())


if __name__ == "__main__":
    unittest.main()
