import json
import unittest

from scripts.test_crew_retomar import Base, resposta


class Conversas(Base):
    def setUp(self):
        super().setUp()
        self.parado()
        self.modulo = self.crew.module("crew_retomada")

    def test_worker_sem_pasta_de_conversas_nao_tem_arquivo(self):
        self.assertIsNone(self.modulo.arquivo_da_conversa(self.meta, "t-job"))

    def test_a_copia_leva_todas_as_linhas_depois_do_cabecalho(self):
        self.conversa_do_worker()
        segunda = json.dumps(dict(type="message", message=dict(role="user", content="segunda")))
        self.escrever("t-job", [segunda])
        novo, destino = self.modulo.copiar_conversa(self.meta)
        with open(destino, encoding="utf-8") as f:
            copia = f.read().splitlines()
        self.assertEqual(novo, "t-job-2")
        self.assertEqual(copia[1:], self.linhas("t-job")[1:])

    def test_evento_sem_mensagem_nao_conta_como_resposta(self):
        self.escrever("t-job", [json.dumps(dict(type="session", id="t-job")), resposta("stop")])
        self.assertEqual([m["role"] for m in self.modulo.respostas(self.arquivo("t-job"))], ["assistant"])

    def test_compactacao_na_conversa_nao_derruba_a_contagem_de_respostas(self):
        self.escrever("t-job", ['{"type":"compaction","summary":"resumo"}', resposta("stop")])
        self.assertEqual([m.get("role") for m in self.modulo.respostas(self.arquivo("t-job"))], ["assistant"])

    def test_painel_que_publica_o_pid_so_recomeca_quando_o_pid_muda(self):
        antes = dict(state="idle", pid=1, at="2026-11-27T11:00:00+00:00")
        self.assertFalse(self.modulo.recomecou(dict(antes, at="2026-11-27T11:05:00+00:00"), antes))
        self.assertTrue(self.modulo.recomecou(dict(antes, pid=2), antes))

    def test_pi_que_nao_sobe_mostra_a_tela_do_painel_novo(self):
        lidos = []
        self.herdr.handlers[("pane", "run")] = lambda step, *args: {}
        self.herdr.handlers[("pane", "read")] = lambda step, *args: lidos.append(args[2]) or "tela presa"
        with self.assertRaisesRegex(self.crew.Fail, "tela presa"):
            self.retomar()
        self.assertEqual(lidos, [self.crew.read_meta("t-job")["pane"]])
