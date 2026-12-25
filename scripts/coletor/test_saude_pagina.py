import json
import tempfile
import unittest
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.coletor import saude_pagina

AGORA = datetime(2026, 3, 10, 15, 0, tzinfo=UTC)


def item(chave, nome, cor="verde", frase="Tudo certo."):
    problema = cor != "verde" and frase != "Espera a vez."
    campos = {
        "ultima_rodada": "hoje às 06:00",
        "dado_mais_novo": "hoje às 05:00",
        "proxima_rodada": "amanhã às 06:00",
    }
    return {
        "chave": chave,
        "nome": nome,
        "cor": cor,
        "problema": problema,
        "frase": frase,
        "entraram": "7 hoje",
        **campos,
    }


class Pagina(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        self.arquivo = Path(pasta.name) / "estado.json"

    def guardar(self, *fontes, conversas=(), ha=timedelta(minutes=5)):
        estado = {
            "atualizado": (AGORA - ha).isoformat(),
            "fontes": list(fontes),
            "conversas": list(conversas),
        }
        self.arquivo.write_text(json.dumps(estado), encoding="utf-8")

    def pedir(self, caminho):
        codigo, tipo, corpo = saude_pagina.responder(caminho, self.arquivo, AGORA)
        return codigo, tipo, corpo.decode("utf-8")

    def test_estado_incompleto_ou_sem_fuso_fica_sem_leitura(self):
        inteiro = {"atualizado": AGORA.isoformat(), "fontes": [], "conversas": []}
        for troca in ({"fontes": None}, {"atualizado": "2026-03-10T15:00:00"}):
            self.arquivo.write_text(json.dumps({**inteiro, **troca}), encoding="utf-8")
            self.assertIn("sem leitura", self.faixa()["texto"])
            self.assertEqual(self.pedir("/coletor")[0], 200)

    def faixa(self):
        return json.loads(self.pedir("/coletor/faixa.json")[2])

    def test_mostra_cada_campo_de_cada_fonte(self):
        self.guardar(item("x", "X"), conversas=[item("whatsapp:a", "Bia <b>")])
        codigo, tipo, html = self.pedir("/coletor")
        self.assertEqual((codigo, tipo), (200, "text/html; charset=utf-8"))
        for trecho in (
            "X",
            "hoje às 06:00",
            "hoje às 05:00",
            "amanhã às 06:00",
            "7 hoje",
            "Bia &lt;b&gt;",
        ):
            self.assertIn(trecho, html)
        self.assertNotIn("Bia <b>", html)

    def test_vermelho_vai_para_o_topo_com_o_nome(self):
        self.guardar(
            item("ia", "Conversas com IA"),
            item("x", "X", "vermelho", "Sem leitura."),
        )
        self.assertEqual(
            self.faixa(), {"cor": "vermelho", "texto": "Coletor com problema: X."}
        )

    def test_so_amarelo_nao_pinta_o_topo_de_vermelho(self):
        self.guardar(item("x", "X", "amarelo"), item("ia", "IA"))
        self.assertEqual(self.faixa(), {"cor": "amarelo", "texto": "Coletor: 1 aviso."})

    def test_tudo_certo_ignora_a_conversa_que_espera_a_vez(self):
        self.guardar(
            item("x", "X"),
            conversas=[item("whatsapp:a", "Bia", "amarelo", "Espera a vez.")],
        )
        self.assertEqual(
            self.faixa(), {"cor": "verde", "texto": "Coletor: tudo certo."}
        )

    def test_o_cartao_mostra_a_frase_do_problema(self):
        self.guardar(item("x", "X", "vermelho", "Sem leitura."))
        self.assertIn("<p>Sem leitura.</p>", self.pedir("/coletor")[2])

    def test_o_estilo_nao_vaza_para_as_outras_paginas(self):
        estilo = self.pedir("/coletor/estilo.css")[2]
        soltas = [
            linha
            for linha in estilo.splitlines()
            if linha and not linha.startswith(("#coletor-faixa", "body:has("))
        ]
        self.assertEqual(soltas, [])

    def test_monitor_parado_fica_vermelho(self):
        self.guardar(item("x", "X"), ha=timedelta(hours=2))
        self.assertEqual(self.faixa()["cor"], "vermelho")
        self.assertIn("parou de atualizar", self.pedir("/coletor")[2])

    def test_sem_arquivo_de_estado_fica_vermelho(self):
        self.assertEqual(self.faixa()["cor"], "vermelho")
        self.assertEqual(self.pedir("/coletor")[0], 200)

    def test_entrega_o_script_e_o_estilo_e_recusa_o_resto(self):
        self.assertEqual(
            self.pedir("/coletor/faixa.js")[1], "text/javascript; charset=utf-8"
        )
        self.assertEqual(
            self.pedir("/coletor/estilo.css")[1], "text/css; charset=utf-8"
        )
        self.assertEqual(self.pedir("/coletor/../estado.json")[0], 404)


if __name__ == "__main__":
    unittest.main()
