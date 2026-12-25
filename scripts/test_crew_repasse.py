import ast
import contextlib
import datetime
import glob
import io
import json
import os
import types
import unittest

from scripts import crew
from scripts.crew_pasta import pasta_temporaria

repasse = crew.module("crew_repasse")
AQUI = os.path.dirname(os.path.abspath(__file__))
COMECO = datetime.datetime(2030, 1, 7, 8, 0, tzinfo=datetime.timezone.utc)
NUNCA = {
    "spawn_failed", "gone", "never_started", "not_pi", "stalled", "stopped", "maquina_muda", "maquina_reiniciada", "main_vermelha", "autopull_falhou",
    "retomada_esgotada", "atraso_no_lead", "pr_conflito", "codigo_sem_pr", "decision_needed", "question_for_chief", "told_chief", "firstmate_reply",
    "chief_resume_failed"}
FEITO = "**Resultado**: feito — inventado"


def pr(numero, head="a"):
    return dict(repo="Loja", number=numero, head=head * 40, title="PR inventada")


def dia(relatorio):
    acoes = [(1, "told", dict(message="siga"))]
    urgentes = [
        ("spawn_failed", dict(step="agent", error="x")), ("gone", {}), ("never_started", {}), ("not_pi", dict(agent="bash")), ("stalled", dict(minutes=20)),
        ("stopped", dict(cause="Pi saiu")), ("maquina_muda", dict(maquina="mac", minutos=9, abertos=[])), ("maquina_reiniciada", dict(maquina="pc")),
        ("main_vermelha", dict(url="u", titulo="t")), ("autopull_falhou", dict(motivo="colisão")), ("retomada_esgotada", dict(causa="rede", tentativas=3)),
        ("atraso_no_lead", dict(repo="Loja", number=90, title="atrasou")), ("pr_conflito", dict(prs=[])), ("codigo_sem_pr", {}),
        ("firstmate_reply", dict(note="a", reply="b")), ("told_chief", dict(message="achei um risco")),
        ("revisao_auto", dict(resultado="Neon não abriu; abra à mão: x")), ("fila_espera", dict(motivo="cota ilegível: tudo espera", minutos=16))]
    passos = [(kind, "urgente-%d" % i, campos, acoes) for i, (kind, campos) in enumerate(urgentes)]
    passos += [
        ("decision_needed", "duvida-1", dict(id="D1", question="A ou B?"), [(2, "decision_answered", dict(id="D1", answer="A"))]),
        ("question_for_chief", "duvida-2", dict(id="P1", question="C ou D?"), [(2, "decision_answered", dict(id="P1", answer="C"))]),
        ("told_chief", "conversa", dict(message="só para saber"), []),
        ("stopped", "sozinho", dict(cause="rede"), [(1, "resumed", dict(causa="rede"))]),
        ("chief_resume_failed", "chief", dict(error="sem painel"), [(1, "chief_resumed", {}), (2, "told", dict(message="voltei"))]),
        ("pr_ready_merge", "loja-a", pr(1), [(2, "merged", {}), (3, "closed", dict(merged=True))]),
        ("report_written", "estudo", dict(report=relatorio), [(3, "closed", dict(merged=False))]),
        ("pr_ready_review", "loja-b", pr(2), [(18, "spawned", dict(type="review", repo="Loja"))]),
        ("revisao_auto", "home-auto-r5-aaaaaaaa", dict(resultado="ACHADOS em x/report.md; registro e merge com o chief"), [(2, "told", dict(message="conserte"))]),
        ("fila_espera", "espera-1", dict(motivo="respiro: outro abriu no VPS", minutos=16), [(5, "spawned", dict(type="implement", repo="Loja"))]),
        ("handoff", "longo", dict(compactacoes=2), [(17, "told", dict(message="escreva o handoff"))]),
        ("pr_orfa", "PR #4", pr(4), [(4, "spawned", dict(type="fix", repo="Loja"))])]
    for i in range(8):
        passos += [("maquina_voltou", "mac", dict(maquina="mac"), []), ("report_written", "auto-%d" % i, dict(report=relatorio), [(1, "merged", {})])]
    passos += [("main_verde", "main", dict(url="u"), [])] * 4
    quietos = ("turn_ended", "pesado", "secondmate_acordado", "secondmate_rerun", "secondmate_mesclou")
    eventos = [dict(minuto=0, kind="spawned", worker="estudo", type="implement", repo="Loja")]
    eventos += [dict(minuto=0, kind="pr_ready_merge", worker="auto-%d" % i, **pr(100 + i)) for i in range(8)]
    eventos += [dict(minuto=1, kind="told", worker="auto-0", message="siga")] + [dict(minuto=2, kind=k, worker="quieto") for k in quietos]
    for n, (kind, worker, campos, depois) in enumerate(passos, 1):
        eventos.append(dict(campos, minuto=40 * n, kind=kind, worker=worker))
        eventos += [dict(c, minuto=40 * n + m, kind=k, worker=c.pop("quem", worker)) for m, k, c in ((m, k, dict(c)) for m, k, c in depois)]
    for kind in sorted(tipos_emitidos() - {e["kind"] for e in eventos}):
        minuto = eventos[-1]["minuto"] + 40
        eventos += [dict(minuto=minuto, kind=kind, worker="novo"), dict(minuto=minuto + 1, kind="told", worker="novo", message="vi")]
    return [dict(e, at=(COMECO + datetime.timedelta(minutes=e.pop("minuto"))).isoformat()) for e in map(dict, eventos)]


def valores(no, constantes):
    if isinstance(no, ast.Constant):
        return {no.value}
    if isinstance(no, ast.IfExp):
        return valores(no.body, constantes) | valores(no.orelse, constantes)
    if isinstance(no, ast.Dict):
        return set().union(*(valores(v, constantes) for v in no.values))
    return valores(constantes[no.value.id if isinstance(no, ast.Subscript) else no.id], constantes)


def tipos_emitidos():
    tipos = set()
    for caminho in glob.glob(os.path.join(AQUI, "*.py")):
        if os.path.basename(caminho).startswith("test_"):
            continue
        with open(caminho, encoding="utf-8") as f:
            arvore = ast.parse(f.read())
        constantes = {n.targets[0].id: n.value for n in arvore.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)}
        for no in ast.walk(arvore):
            if isinstance(no, ast.Call) and getattr(no.func, "attr", getattr(no.func, "id", None)) == "emit":
                tipos |= valores(no.args[0], constantes)
    return tipos


class Repasse(unittest.TestCase):
    def setUp(self):
        self.pasta = pasta_temporaria(self, "crew-repasse-")
        self.relatorio = os.path.join(self.pasta, "relatorio.md")
        with open(self.relatorio, "w", encoding="utf-8") as f:
            f.write(FEITO)

    def medir(self, *eventos):
        return repasse.medir([dict(e, at=(COMECO + datetime.timedelta(minutes=m)).isoformat()) for m, e in eventos])

    def test_o_dia_inventado_cobre_todo_tipo_que_o_codigo_emite(self):
        emitidos = tipos_emitidos()
        self.assertLessEqual(NUNCA | {"pr_ready_merge", "pr_ready_review", "merged", "main_verde", "spawned"}, emitidos)
        self.assertEqual(emitidos - {e["kind"] for e in dia(self.relatorio)}, set())

    def test_no_dia_inventado_as_voltas_sem_acao_caem_para_menos_de_um_decimo(self):
        medida = repasse.medir(dia(self.relatorio))
        antes, depois = (len(repasse.ociosas(medida, lado)) / len(medida[lado].voltas) for lado in ("antes", "depois"))
        self.assertGreaterEqual(antes, 0.4)
        self.assertLess(depois, 0.1)
        self.assertGreater(depois, 0)

    def test_no_dia_inventado_nada_que_nunca_espera_e_segurado(self):
        medida = repasse.medir(dia(self.relatorio))
        lista = repasse.segurados(medida)
        self.assertEqual([s["e"]["kind"] for s in lista if s["e"]["kind"] in NUNCA], [])
        self.assertEqual([s for s in lista if "abra à mão" in s["e"].get("resultado", "") or "ilegível" in s["e"].get("motivo", "")], [])
        self.assertEqual(repasse.nao_podiam(medida), [])
        listados = {s["n"] for s in lista}
        for n, chegou, e in medida["numerados"]:
            if n in medida["antes"].entregues and n not in listados:
                self.assertEqual(medida["depois"].entregues[n], medida["antes"].entregues[n], e)
                self.assertLessEqual(medida["depois"].entregues[n] - chegou, repasse.JUNTA_SEGUNDOS)

    def test_tipo_desconhecido_passa_na_hora(self):
        medida = self.medir((0, dict(kind="nunca_visto", worker="w")))
        self.assertEqual((len(medida["antes"].voltas), len(medida["depois"].voltas)), (0, 1))
        self.assertEqual(repasse.segurados(medida), [])

    def test_lote_espera_15_minutos_ou_sai_com_o_urgente(self):
        pronta = dict(pr(1), kind="pr_ready_merge", worker="a")
        medida = self.medir((0, pronta), (5, dict(pr(2), kind="pr_ready_merge", worker="b")), (60, dict(kind="turn_ended", worker="c")))
        self.assertEqual([len(v[1]) for v in medida["antes"].voltas], [1, 1])
        self.assertEqual([len(v[1]) for v in medida["depois"].voltas], [2])
        self.assertEqual([s["espera"] for s in repasse.segurados(medida)], [900, 600])
        medida = self.medir((0, pronta), (5, dict(kind="gone", worker="b")))
        self.assertEqual([s["espera"] for s in repasse.segurados(medida)], [300])

    def test_aviso_que_perde_a_validade_no_lote_entra_na_lista(self):
        parado = dict(kind="fila_espera", worker="a", minutos=16, motivo="respiro: outro abriu no VPS")
        medida = self.medir((0, parado), (5, dict(kind="spawned", worker="a", type="fix", repo="Loja")), (60, dict(kind="turn_ended", worker="c")))
        self.assertEqual(medida["depois"].voltas, [])
        self.assertIn("caducou no lote", [s["motivo"] for s in repasse.segurados(medida)])

    def test_aviso_que_causou_a_acao_do_chief_nao_caduca_por_causa_dela(self):
        pronta = dict(pr(1), kind="pr_ready_merge", worker="a")
        fechado = dict(kind="closed", worker="a", merged=True)
        medida = self.medir((0, pronta), (2, dict(kind="merged", worker="a")), (3, fechado), (60, dict(kind="turn_ended", worker="c")))
        self.assertEqual([n for _, avisos in medida["depois"].voltas for n, _ in avisos][:1], [0])
        self.assertIn(("atrasado", 0), [(s["motivo"], s["n"]) for s in repasse.segurados(medida)])

    def test_calado_que_o_chief_atendeu_fica_marcado(self):
        medida = self.medir((0, dict(kind="maquina_voltou", worker="mac", maquina="mac")), (2, dict(kind="told", worker="mac", message="siga")))
        self.assertIn("o chief agiu depois dele", repasse.relatar(medida, 0))
        self.assertIn("confira um a um): 1", repasse.relatar(medida, 0))

    def test_projeto_com_secondmate_nao_acorda_o_chief(self):
        aberto = dict(kind="spawned", worker="sm", type="secondmate", repo="Loja")
        medida = self.medir((0, aberto), (5, dict(pr(1), kind="pr_ready_merge", worker="a")), (30, dict(kind="turn_ended", worker="b")))
        self.assertEqual((medida["antes"].voltas, medida["depois"].voltas), ([], []))

    def test_evento_que_chega_atrasado_de_outra_maquina_conta_na_chegada(self):
        medida = self.medir((60, dict(kind="turn_ended", worker="a")), (0, dict(kind="gone", worker="b", maquina="mac")))
        self.assertEqual(medida["depois"].voltas[0][0], (COMECO + datetime.timedelta(minutes=60)).timestamp())

    def test_o_comando_le_o_arquivo_e_nao_escreve_nada(self):
        caminho = os.path.join(self.pasta, "events.jsonl")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("\n".join(json.dumps(e) for e in dia(self.relatorio)) + '\n{"cortada\n[]\n')
        estado = crew.STATE
        self.addCleanup(setattr, crew, "STATE", estado)
        crew.STATE = os.path.join(self.pasta, "estado")
        antes = {nome: os.stat(os.path.join(self.pasta, nome)).st_mtime_ns for nome in os.listdir(self.pasta)}
        with contextlib.redirect_stderr(io.StringIO()):
            texto = repasse.comando(types.SimpleNamespace(arquivo=caminho))
        self.assertEqual({nome: os.stat(os.path.join(self.pasta, nome)).st_mtime_ns for nome in os.listdir(self.pasta)}, antes)
        for parte in ("2 linhas ilegíveis", "Antes: ", "Depois: ", "segurado: 0", "## Calado: ", "## Atrasado: ", "maquina_voltou mac"):
            self.assertIn(parte, texto)

    def test_arquivo_que_nao_existe_diz_o_erro(self):
        with self.assertRaises(crew.Fail):
            repasse.comando(types.SimpleNamespace(arquivo=os.path.join(self.pasta, "nada.jsonl")))


if __name__ == "__main__":
    unittest.main()
