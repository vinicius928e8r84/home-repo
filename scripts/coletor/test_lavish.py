import json
import tempfile
import unittest
from pathlib import Path

from scripts.coletor import lavish


def com_contexto(visivel, dados):
    return {"texto": f"{visivel}\n\nContext data:\n{json.dumps(dados, ensure_ascii=False)}"}


class Classificar(unittest.TestCase):
    def test_voto_e_escolha_e_o_comentario_sai_a_parte(self):
        texto = "Resposta do dono no exemplo: A | comentário: prefiro a curta"
        dados = {"pergunta": "Qual?", "escolha": "A", "comentario": "prefiro a curta"}
        self.assertEqual(lavish.classificar(com_contexto(texto, dados)), ("escolha", texto, ["prefiro a curta"]))

    def test_texto_livre_e_fala(self):
        self.assertEqual(
            lavish.classificar({"texto": "gostei da segunda, mas o começo está lento"}),
            ("fala", "gostei da segunda, mas o começo está lento", []),
        )

    def test_so_votos_sem_contexto_e_escolha(self):
        self.assertEqual(lavish.classificar({"texto": "cena-1: B\ncena-2: C"})[0], "escolha")

    def test_contexto_quebrado_nao_derruba(self):
        self.assertEqual(lavish.classificar({"texto": "Cor: azul\n\nContext data:\n{quebrado"})[0], "escolha")


class Coletar(unittest.TestCase):
    def test_mensagem_estragada_nao_derruba_as_outras(self):
        boa = {"role": "user", "at": "2026-01-02T10:00:00Z", "text": "gostei"}
        conversa = [{"role": "user", "text": "sem hora"}, "solta", {**boa, "at": "ontem"}, {**boa, "text": None}, boa]
        with tempfile.TemporaryDirectory() as nome:
            estado = Path(nome) / "state.json"
            sessoes = {"a": {"file": "/casa/p.html", "chat": conversa}, "b": None}
            estado.write_text(json.dumps({"sessions": sessoes}), encoding="utf-8")
            achados = list(lavish.coletar(estado))
        self.assertEqual([item["texto"] for item in achados if item], ["gostei"])
        self.assertEqual(achados.count(None), 5)

    def test_deixa_de_fora_agente_teste_e_pagina_temporaria(self):
        conversa = [
            {"role": "user", "at": "2026-01-02T10:00:00Z", "text": "gostei"},
            {"role": "agent", "at": "2026-01-02T10:01:00Z", "text": "feito"},
            {"role": "user", "at": "2026-01-02T10:02:00Z", "text": "A | teste do worker"},
        ]
        sessoes = {"a": {"file": "/casa/pagina.html", "chat": conversa}, "b": {"file": "/tmp/p.html", "chat": conversa}}
        with tempfile.TemporaryDirectory() as nome:
            estado = Path(nome) / "state.json"
            estado.write_text(json.dumps({"sessions": sessoes}), encoding="utf-8")
            achados = list(lavish.coletar(estado))
        self.assertEqual([item["texto"] for item in achados], ["gostei"])
