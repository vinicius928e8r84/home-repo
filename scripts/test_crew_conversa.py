import contextlib
import io
import json
import os
import subprocess
import sys
import types
import unittest

from scripts.test_crew import CHIEF, git
from scripts.test_crew_vigia import VigiaCase


class ConversaCase(VigiaCase):
    def setUp(self):
        super().setUp()
        os.environ.pop("CREW_AGENT_NAME", None)
        self.add_worker()
        self.beat(CHIEF)

    def beat(self, chief):
        os.makedirs(self.state, exist_ok=True)
        with open(os.path.join(self.state, "watch.heartbeat"), "w", encoding="utf-8") as f:
            json.dump(dict(chief=chief), f)

    def ask(self, question="qual abordagem?", para=None, **extra):
        args = dict(question=question, recommend="a primeira", para=para, worker="t-job", repo=None)
        return self.crew.module("crew_conversa").ask(types.SimpleNamespace(**dict(args, **extra)))

    def board(self):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.crew.cmd_mesa(types.SimpleNamespace(json=True))

    def board_text(self, tudo=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.crew.cmd_mesa(types.SimpleNamespace(json=False, tudo=tudo))
        return out.getvalue()


class FechamentoEMesa(ConversaCase):
    def test_so_fecha_as_perguntas_abertas_do_worker_mesclado_ao_chief(self):
        meta = self.crew.read_meta("t-job")
        git(self.repo, "worktree", "add", "-q", "-b", meta["branch"], meta["worktree"], "origin/main")
        self.commit(meta["worktree"], "mine")
        git(meta["worktree"], "push", "-q", "origin", "HEAD:main")
        self.ask()
        self.ask(para="dono")
        self.ask()
        self.crew.cmd_answer(types.SimpleNamespace(id="P2", answer="sim"))
        self.add_worker(name="outro", pane="w5:p1")
        self.ask(worker="outro")
        with self.assertRaisesRegex(self.crew.Fail, "pergunta ao dono sem resposta .D1."):
            self.crew.cmd_close(types.SimpleNamespace(name="t-job", force=False))
        self.crew.cmd_answer(types.SimpleNamespace(id="D1", answer="aprovado"))
        self.add_worker(state="idle")
        self.crew.cmd_close(types.SimpleNamespace(name="t-job", force=False))
        ds = self.crew.decisions()
        self.assertEqual(ds["P1"]["status"], "closed")
        self.assertIn("PR mesclada", ds["P1"]["reason"])
        with self.assertRaisesRegex(self.crew.Fail, "PR mesclada"):
            self.crew.cmd_answer(types.SimpleNamespace(id="P1", answer="tarde"))
        self.assertEqual(ds["P2"]["status"], "answered")
        self.assertEqual(ds["P3"]["status"], "open")
        self.assertEqual(ds["D1"]["status"], "answered")

    def test_sem_merge_nao_fecha_pergunta(self):
        self.ask()
        self.crew.cmd_close(types.SimpleNamespace(name="t-job", force=True))
        self.assertEqual(self.crew.decisions()["P1"]["status"], "open")

    def test_sessenta_perguntas_e_seis_decisoes(self):
        for i in range(60):
            self.ask("assunto\n%d?" % i)
        for i in range(6):
            self.ask("decidir %d?" % i, para="dono")
        texto = self.board_text()
        perguntas = texto.split("## Perguntas ao chief (60)\n")[1].split("\n\n")[0].splitlines()
        self.assertEqual(len(perguntas), 6)
        self.assertIn("assunto 4?", perguntas[4])
        self.assertIn("mais 55 (crew.py mesa --tudo)", perguntas[5])
        self.assertIn("decidir 5?", texto.split("## Perguntas")[0])
        self.assertIn("decidir 5?", texto.split("## Cole no fim")[1])
        self.assertIn("assunto\n59?", self.board_text(tudo=True))
        self.assertEqual(len(self.board()["questions"]), 60)


class QuestionToTheChief(ConversaCase):
    def test_the_watcher_puts_it_in_the_chief_inbox_as_a_question_with_its_title(self):
        result = self.ask()
        self.assertEqual((result["id"], result["para"]), ("P1", "chief"))
        told = self.rodada()
        self.assertEqual(len(told), 1)
        self.assertIn("t-job pergunta ao chief: P1 «qual abordagem?»", told[0])
        self.assertNotIn("decisão", told[0])

    def test_without_para_it_goes_to_the_chief(self):
        self.assertEqual(self.ask()["para"], "chief")

    def test_it_never_reaches_the_owner(self):
        self.ask()
        self.assertNotIn("decision_needed", self.kinds())
        self.assertIn("question_for_chief", self.kinds())
        board = self.board()
        self.assertEqual(board["decisions"], [])
        self.assertEqual([q["id"] for q in board["questions"]], ["P1"])
        text = self.board_text()
        owner_part = text[text.index("## Cole no fim"):]
        self.assertNotIn("qual abordagem?", owner_part)
        self.assertIn("Suas decisões**: nenhuma", owner_part)
        chief_part = text[:text.index("## Decisões esperando")]
        self.assertIn("## Perguntas ao chief (1)", chief_part)
        self.assertIn("qual abordagem?", chief_part)

    def test_it_is_announced_once_and_never_twice(self):
        self.ask()
        self.rodada()
        self.rodada()
        self.assertEqual(len(self.told_chief()), 1)

    def test_a_worker_waiting_on_the_chief_is_not_a_worker_in_trouble(self):
        self.add_worker(state="idle", turns=2)
        self.ask()
        board = self.board()
        self.assertEqual([m["name"] for m in board["running"]], ["t-job"])
        self.assertEqual(board["trouble"], [])

    def test_it_stays_on_the_board_until_answered(self):
        self.ask()
        self.assertEqual([q["id"] for q in self.board()["questions"]], ["P1"])

    def test_the_answer_reaches_the_worker_as_a_question_answer(self):
        self.ask()
        self.crew.cmd_answer(types.SimpleNamespace(id="p1", answer="a segunda"))
        self.assertEqual(self.herdr.sent["w4:p1"], ["[chief] Pergunta P1 (qual abordagem?): a segunda"])
        self.assertEqual(self.board()["questions"], [])


class DecisionForTheOwner(ConversaCase):
    def test_it_goes_to_the_owner_board_as_before(self):
        result = self.ask("posso gastar?", para="dono")
        self.assertEqual((result["id"], result["para"]), ("D1", "dono"))
        self.assertIn("decision_needed", self.kinds())
        self.assertNotIn("question_for_chief", self.kinds())
        board = self.board()
        self.assertEqual([d["id"] for d in board["decisions"]], ["D1"])
        self.assertEqual(board["questions"], [])

    def test_the_answer_says_decision(self):
        self.ask("posso gastar?", para="dono")
        self.crew.cmd_answer(types.SimpleNamespace(id="D1", answer="pode"))
        self.assertEqual(self.herdr.sent["w4:p1"], ["[chief] Decisão D1 (posso gastar?): pode"])

    def test_questions_and_decisions_count_apart(self):
        ids = [self.ask(para=para)["id"] for para in ("chief", "dono", "chief", "dono")]
        self.assertEqual(ids, ["P1", "D1", "P2", "D2"])

    def test_a_decision_in_the_old_format_still_counts_as_the_owners(self):
        self.crew.log_decision(dict(id="D1", at=self.crew.now(), worker="t-job", repo="Test", question="velha", recommend="r", status="open"))
        self.assertEqual([d["id"] for d in self.board()["decisions"]], ["D1"])
        self.assertEqual(self.ask(para="dono")["id"], "D2")

    def test_an_id_never_collides_when_earlier_ones_are_missing(self):
        for numero in (1, 5):
            self.crew.log_decision(dict(id="D%d" % numero, at=self.crew.now(), worker="t-job", repo="Test", question="q", recommend="r", status="open"))
        self.assertEqual([self.ask(para="dono")["id"], self.ask(para="dono")["id"]], ["D6", "D7"])

    def test_the_chiefs_own_ask_is_always_the_owners(self):
        result = self.ask(worker=None, repo="Test")
        self.assertEqual((result["id"], result["para"]), ("D1", "dono"))
        with self.assertRaises(self.crew.Fail) as caught:
            self.ask(worker=None, repo="Test", para="chief")
        self.assertIn("--para dono", caught.exception.error)


class TellTheChief(ConversaCase):
    def tell(self):
        return self.crew.cmd_tell(types.SimpleNamespace(name="chief", message="terminei a leitura"))

    def test_goes_to_the_chief_inbox_as_a_notice(self):
        os.environ["CREW_AGENT_NAME"] = "t-job"
        self.assertTrue(self.tell()["delivered"])
        told = self.told_chief()
        self.assertEqual(len(told), 1)
        self.assertIn("t-job avisa o chief: terminei a leitura", told[0])
        self.assertIn("told_chief", self.kinds())
        self.assertEqual(self.board()["questions"], [])

    def test_says_clearly_when_the_chief_cannot_be_reached(self):
        os.remove(os.path.join(self.state, "watch.heartbeat"))
        with self.assertRaises(self.crew.Fail) as caught:
            self.tell()
        self.assertIn("watcher is not running", caught.exception.error)

    def test_a_real_worker_name_still_goes_to_the_worker(self):
        self.crew.cmd_tell(types.SimpleNamespace(name="t-job", message="oi"))
        self.assertEqual(self.herdr.sent["w4:p1"], ["[chief] oi"])


class AnswerDelivery(ConversaCase):
    def answer(self, text="pode"):
        return self.crew.cmd_answer(types.SimpleNamespace(id="D1", answer=text))

    def break_the_pane(self):
        def fails(step, *args):
            raise self.crew.Fail(step, "herdr pane send-text failed")
        original = self.herdr.handlers[("pane", "send-text")]
        self.herdr.handlers[("pane", "send-text")] = fails
        return original

    def test_a_failed_send_leaves_the_decision_open_and_a_second_answer_delivers(self):
        self.ask("posso gastar?", para="dono")
        original = self.break_the_pane()
        with self.assertRaises(self.crew.Fail) as caught:
            self.answer()
        self.assertIn("send-text failed", caught.exception.error)
        self.assertEqual(self.crew.decisions()["D1"]["status"], "open")
        self.assertNotIn("decision_answered", self.kinds())
        self.herdr.handlers[("pane", "send-text")] = original
        self.assertTrue(self.answer()["delivered"])
        self.assertEqual(self.herdr.sent["w4:p1"], ["[chief] Decisão D1 (posso gastar?): pode"])
        self.assertEqual(self.crew.decisions()["D1"]["status"], "answered")
        self.assertEqual(self.kinds().count("decision_answered"), 1)

    def test_a_worker_without_meta_is_answered_without_delivery(self):
        self.crew.log_decision(dict(id="D1", at=self.crew.now(), worker="home-velho", repo="Test", question="Q?", recommend="r", status="open", para="dono"))
        result = self.answer("sim")
        self.assertEqual((result["ok"], result["delivered"]), (True, False))
        self.assertIn("not delivered", result["note"])
        self.assertEqual(self.crew.decisions()["D1"]["status"], "answered")
        self.assertIn("decision_answered", self.kinds())

    def test_a_closed_worker_is_answered_without_delivery_as_before(self):
        self.ask("posso gastar?", para="dono")
        self.herdr.panes["w4:p1"]["alive"] = False
        result = self.answer()
        self.assertEqual((result["ok"], result["delivered"]), (True, False))
        self.assertEqual(result["note"], "not delivered: the worker is closed or its Pi is gone")
        self.assertEqual(self.crew.decisions()["D1"]["status"], "answered")
        self.assertNotIn("w4:p1", self.herdr.sent)

    def test_the_chiefs_own_decision_is_answered_as_before(self):
        self.ask(worker=None, repo="Test")
        result = self.answer()
        self.assertEqual((result["worker"], result["delivered"]), ("chief", False))
        self.assertEqual(self.crew.decisions()["D1"]["status"], "answered")


class AskFromTheCommandLine(ConversaCase):
    def test_an_unknown_para_is_refused_by_the_parser(self):
        here = os.path.dirname(os.path.abspath(__file__))
        out = subprocess.run([sys.executable, "-I", os.path.join(here, "crew.py"), "ask", "q", "--recommend", "r", "--para", "ninguem"],
                             capture_output=True, text=True)
        self.assertNotEqual(out.returncode, 0)
        self.assertIn("invalid choice", out.stderr)

    def test_a_para_outside_the_two_is_not_registered(self):
        with self.assertRaises(ValueError):
            self.crew.module("crew_conversa").register("t-job", "Test", dict(question="q", recommend="r"), "ninguem")


if __name__ == "__main__":
    unittest.main()
