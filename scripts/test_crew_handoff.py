import datetime
import json
import os

from scripts import crew_sessao
from scripts.test_crew_vigia import VigiaCase


def agora(minutos=0):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=minutos)).strftime("%Y-%m-%dT%H:%M:%S.000Z")


class Handoff(VigiaCase):
    def setUp(self):
        super().setUp()
        self.pi = os.path.join(self.tmp, "pi")
        os.environ["PI_CODING_AGENT_DIR"] = self.pi
        self.modulo_handoff = self.crew.module("crew_handoff")

    def sessao(self, meta, compactacoes):
        pasta = os.path.join(self.pi, "sessions", crew_sessao.pasta_da_sessao(meta["worktree"]))
        os.makedirs(pasta, exist_ok=True)
        linhas = [dict(type="session", timestamp=agora(20))] + [dict(type="compaction", timestamp=agora(10 - n), tokensBefore=150000) for n in range(compactacoes)]
        with open(os.path.join(pasta, "1.jsonl"), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(linha, separators=(",", ":")) + "\n" for linha in linhas))

    def handoffs(self):
        return [e for e in self.events() if e["kind"] == "handoff"]

    def test_duas_compactacoes_avisam_o_chief_com_o_nome_do_worker(self):
        self.sessao(self.add_worker(), 2)
        avisos = self.rodada()
        self.assertEqual(len(avisos), 1)
        self.assertIn("handoff: t-job", avisos[0])

    def test_uma_compactacao_nao_avisa(self):
        self.sessao(self.add_worker(), 1)
        self.assertEqual(self.rodada(), [])
        self.assertEqual(self.handoffs(), [])

    def test_avisa_uma_vez_so_mesmo_com_mais_compactacoes(self):
        meta = self.add_worker()
        self.sessao(meta, 2)
        self.rodada()
        self.sessao(meta, 3)
        self.assertEqual(len(self.rodada()), 1)
        self.assertEqual(len(self.handoffs()), 1)

    def test_worker_de_outra_maquina_fica_de_fora(self):
        self.sessao(self.add_worker(host="vps"), 2)
        self.modulo_handoff.rodada()
        self.assertEqual(self.handoffs(), [])

    def test_worker_fechado_depois_do_handoff_nao_acorda(self):
        self.add_worker()
        self.add_events([dict(kind="spawned", worker="t-job"), dict(kind="handoff", worker="t-job"), dict(kind="closed", worker="t-job")])
        self.assertEqual(self.rodada(), [])

    def test_mutante_limite_de_tres_e_pego(self):
        self.sessao(self.add_worker(), 2)
        antigo = self.modulo_handoff.COMPACTACOES
        self.modulo_handoff.COMPACTACOES = 3
        self.addCleanup(setattr, self.modulo_handoff, "COMPACTACOES", antigo)
        self.assertEqual(self.rodada(), [])
