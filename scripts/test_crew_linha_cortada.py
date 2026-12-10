import contextlib
import io
import json
import os
import types
import unittest

from scripts.test_crew import CrewCase, minutes_ago

CORTADA = '{"kind": "turn_ended", "worker": "t-j\n'


class LinhaCortada(CrewCase):
    def escrever(self, nome, *linhas):
        os.makedirs(self.state, exist_ok=True)
        with open(os.path.join(self.state, nome), "a", encoding="utf-8") as f:
            f.write("".join(linhas))

    def linha(self, **entrada):
        return json.dumps(entrada, ensure_ascii=False) + "\n"

    def rodar(self, fn, *args):
        texto, erro = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(texto), contextlib.redirect_stderr(erro):
            saida = fn(*args)
        self.texto = texto.getvalue()
        return saida, erro.getvalue()

    def eventos(self):
        return self.rodar(self.crew.cmd_events, types.SimpleNamespace(all=False))[0]

    def cursor(self):
        return self.crew.file_text(os.path.join(self.state, "events.cursor"))

    def decisao_boa(self):
        self.escrever("decisions.jsonl", self.linha(id="D1", at=minutes_ago(5), worker="t-job", repo="Test", question="posso gastar?",
                                                     recommend="r", status="open", para="dono"), CORTADA)

    def test_events_devolve_os_bons_em_volta_da_linha_cortada_e_conta_a_ruim(self):
        self.escrever("events.jsonl", self.linha(kind="a"), CORTADA, self.linha(kind="b"))
        primeiro = self.eventos()
        self.assertEqual([e["kind"] for e in primeiro["events"]], ["a", "b"])
        self.assertEqual(primeiro["ilegiveis"], 1)
        segundo = self.eventos()
        self.assertEqual((segundo["events"], segundo["ilegiveis"]), ([], 0))

    def test_events_espera_a_ultima_linha_que_ainda_esta_sendo_escrita(self):
        self.escrever("events.jsonl", self.linha(kind="a"), '{"kind": "b", "worker": "t-j')
        primeiro = self.eventos()
        self.assertEqual(([e["kind"] for e in primeiro["events"]], primeiro["ilegiveis"]), (["a"], 0))
        self.escrever("events.jsonl", 'ob"}\n')
        self.assertEqual([e["kind"] for e in self.eventos()["events"]], ["b"])

    def test_events_que_falha_no_meio_nao_anda_o_cursor(self):
        self.escrever("events.jsonl", self.linha(kind="a"))
        self.eventos()
        self.escrever("events.jsonl", self.linha(kind="b"))

        def quebra(_):
            raise RuntimeError("caiu no meio")
        self.crew.json = types.SimpleNamespace(loads=quebra, dumps=json.dumps)
        with self.assertRaises(RuntimeError):
            self.eventos()
        self.assertEqual(self.cursor(), "1")

    def test_mesa_json_com_decisions_cortado_mostra_a_decisao_boa_e_avisa_uma_vez(self):
        self.decisao_boa()
        mesa, erro = self.rodar(self.crew.cmd_mesa, types.SimpleNamespace(json=True))
        self.assertTrue(mesa["ok"])
        self.assertEqual([d["id"] for d in mesa["decisions"]], ["D1"])
        self.assertEqual(erro.count("decisions.jsonl"), 1, erro)

    def test_mesa_com_dono_cortado_mostra_o_item_bom(self):
        self.escrever("dono.jsonl", self.linha(id="L1", at=minutes_ago(5), text="pôr crédito na chave", status="open"), CORTADA)
        _, erro = self.rodar(self.crew.cmd_mesa, types.SimpleNamespace(json=False))
        self.assertIn("**L1** pôr crédito na chave", self.texto)
        self.assertEqual(erro.count("dono.jsonl"), 1, erro)

    def test_dono_add_com_linha_cortada_segue_a_numeracao_das_boas(self):
        self.escrever("dono.jsonl", self.linha(id="L1", at=minutes_ago(5), text="a", status="open"), CORTADA)
        feito, _ = self.rodar(self.crew.module("crew_dono").comando, types.SimpleNamespace(acao="add", valor="b"))
        self.assertEqual(feito["id"], "L2")

    def test_answer_de_uma_decisao_boa_funciona_com_linha_cortada(self):
        self.add_worker()
        self.decisao_boa()
        feito, _ = self.rodar(self.crew.cmd_answer, types.SimpleNamespace(id="D1", answer="pode"))
        self.assertTrue(feito["ok"])
        self.assertEqual(self.crew.decisions()["D1"]["status"], "answered")


if __name__ == "__main__":
    unittest.main()
