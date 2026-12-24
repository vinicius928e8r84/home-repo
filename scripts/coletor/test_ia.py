import json
import tempfile
import unittest
from pathlib import Path

from scripts.coletor import ia


def registro(texto, worker=False, primeira=False):
    return {"texto": texto, "worker": worker, "primeira": primeira}


def linha(identidade, papel, texto):
    mensagem = {"role": papel, "content": [{"type": "text", "text": texto}]}
    bruto = {"type": "message", "id": identidade, "timestamp": "2026-01-02T10:00:00Z", "message": mensagem}
    return json.dumps(bruto, separators=(",", ":")) + "\n"


class Classificar(unittest.TestCase):
    def test_separa_quem_falou(self):
        casos = {
            "quero ver a prévia antes": "fala",
            "[crew] worker-a terminou": "aviso",
            "Chief do PC: pronto": "agente",
            "Ordem do Vinicius: rode os testes": "repasse",
            "https://exemplo.com/a https://exemplo.com/b": "anexo",
            "**Modelos do mês**\n- um": "colado",
            '<skill name="x">passos</skill>': "skill",
        }
        for texto, esperado in casos.items():
            with self.subTest(texto=texto):
                self.assertEqual(ia.classificar(registro(texto))[0], esperado)

    def test_tira_a_skill_e_fica_com_a_fala(self):
        texto = '<skill name="x">passos</skill>\n\nfaz só a primeira'
        self.assertEqual(ia.classificar(registro(texto)), ("fala", "faz só a primeira"))

    def test_corta_o_recado_emendado_depois_da_fala(self):
        texto = "o que espera por mim? Ordem do Vinicius: chegaram arquivos"
        self.assertEqual(ia.classificar(registro(texto)), ("fala", "o que espera por mim?"))

    def test_primeira_mensagem_do_worker_e_de_agente(self):
        self.assertEqual(ia.classificar(registro("faça a tarefa", True, True))[0], "agente")


class Coletar(unittest.TestCase):
    def test_le_so_o_que_a_pessoa_escreveu(self):
        with tempfile.TemporaryDirectory() as nome:
            raiz = Path(nome)
            for pasta in ("--casa--", "--worktrees-um--", "--outra--"):
                (raiz / pasta).mkdir()
            conversa = linha("1", "user", "primeira") + linha("2", "assistant", "resposta") + linha("3", "user", "segunda")
            for pasta in ("--casa--", "--worktrees-um--", "--outra--"):
                (raiz / pasta / "s.jsonl").write_text(conversa, encoding="utf-8")
            achados = [(item["link"], item["texto"]) for item in ia.coletar(raiz, "-casa--")]
        self.assertEqual(
            achados,
            [("--casa--/s.jsonl", "primeira"), ("--casa--/s.jsonl", "segunda"), ("--worktrees-um--/s.jsonl", "segunda")],
        )
