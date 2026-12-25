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
            "Ordem do Dono: rode os testes": "repasse",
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
        texto = "o que espera por mim? Ordem do Dono: chegaram arquivos"
        self.assertEqual(ia.classificar(registro(texto)), ("fala", "o que espera por mim?"))

    def test_primeira_mensagem_do_worker_e_de_agente(self):
        self.assertEqual(ia.classificar(registro("faça a tarefa", True, True))[0], "agente")


class Estragada(unittest.TestCase):
    def ler(self, conteudo, pasta="--casa--"):
        with tempfile.TemporaryDirectory() as nome:
            (Path(nome) / pasta).mkdir()
            (Path(nome) / pasta / "s.jsonl").write_text(conteudo, encoding="utf-8")
            return [item and item["texto"] for item in ia.coletar(Path(nome), "-casa--")]

    def test_uma_linha_estragada_nao_derruba_as_outras(self):
        sem_data = linha("3", "user", "tres").replace("2026-01-02T10:00:00Z", "ontem")
        conversa = linha("1", "user", "um")[:-9] + "\n" + linha("2", "user", "dois") + sem_data
        self.assertEqual(self.ler(conversa), [None, "dois", None])

    def test_pedido_estragado_do_worker_nao_faz_o_seguinte_virar_pedido(self):
        conversa = linha("1", "user", "faça a tarefa")[:-9] + "\n" + linha("2", "user", "turquesa primeiro")
        self.assertEqual(self.ler(conversa, "--worktrees-um--"), [None, "turquesa primeiro"])


def chamada(comando):
    parte = {"type": "toolCall", "name": "bash", "arguments": {"command": comando}}
    return json.dumps({"type": "message", "message": {"role": "assistant", "content": [parte]}}) + "\n"


class LeuWhatsapp(unittest.TestCase):
    def coletados(self, conteudo, pasta="--casa-worktrees-x--"):
        with tempfile.TemporaryDirectory() as nome:
            (Path(nome) / pasta).mkdir()
            (Path(nome) / pasta / "s.jsonl").write_text(conteudo, encoding="utf-8")
            return [r["texto"] for r in ia.coletar(Path(nome), "casa")]

    def test_sessao_do_chief_fica_mesmo_tendo_aberto_dado_do_whatsapp(self):
        conversa = linha("1", "user", "segue") + chamada("head bruto/whatsapp.jsonl")
        self.assertEqual(self.coletados(conversa, "--casa--"), ["segue"])

    def test_sessao_de_worker_que_abriu_dado_do_whatsapp_fica_fora_inteira(self):
        for arquivo in ("bruto/whatsapp.jsonl", "voz/seca.jsonl", "persona/filtrado/2026-01-02.jsonl", "_chat.txt"):
            with self.subTest(arquivo=arquivo):
                conversa = linha("0", "user", "pedido") + linha("1", "user", "segue") + chamada(f"head {arquivo}")
                self.assertEqual(self.coletados(conversa), [])

    def test_so_falar_em_whatsapp_nao_tira_a_sessao(self):
        conversa = linha("0", "user", "pedido") + linha("1", "user", "o whatsapp.jsonl ficou grande") + chamada("tell 'WhatsApp pronto'")
        self.assertEqual(self.coletados(conversa), ["o whatsapp.jsonl ficou grande"])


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
