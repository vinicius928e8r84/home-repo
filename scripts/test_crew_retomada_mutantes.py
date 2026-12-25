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
