import contextlib
import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts import pessoal
from scripts.video import cli
from scripts.video.escrita import conferencia, leitura, memoria, revisor, tabela

FALA = "So you bake the bread at night."
BOM = "The oven bakes the same bread twice. Find out why, and show me it only bakes once."
APROVADA = "Ask the oven why the bread is flat."
ROTEIRO = "### Forno\n\n**Fala**\n\n- {fala}\n  *Aí você assa o pão à noite.*\n\n**Pedido ao agente**\n\n> {pedido}\n\n**Fazer**\n\nLigue o forno.\n"


def nada(lado):
    return json.dumps({"respostas": [{"pergunta": p, "resposta": "nao-se-aplica", "frase": "", "porque": "", "melhor": ""} for p in revisor.perguntas(lado)], "achados": []})


def acusa(frase):
    achado = {"regra": "p-pedido-normal", "frase": frase, "porque": "soa a robô", "melhor": "Bake it."}
    return lambda lado: json.dumps({**json.loads(nada(lado)), "achados": [achado] if lado == revisor.PEDIDO else []})


class Pedido(unittest.TestCase):
    def acusados(self, pedido, idioma="en"):
        return [a.regra for a in conferencia.conferir(leitura.dos_pedidos(ROTEIRO.format(fala=FALA, pedido=pedido)), idioma, tabela.DO_PEDIDO).avisos]

    def rodar(self, texto, *opcoes, tipo="roteiro", resposta=nada):
        saida = io.StringIO()
        with tempfile.TemporaryDirectory() as pasta, mock.patch("os.nice"), mock.patch.dict(os.environ, {"CI": "", pessoal.VARIAVEL: pasta}), mock.patch.object(revisor, "revisar", side_effect=lambda lado, texto, *_: revisor.ler_resposta(resposta(lado), texto, lado)) as revisar:
            for nome, corpo in (("roteiro.md", texto), ("dele.md", "Okay, you bake it."), ("notas.json", json.dumps({"aprovados": [{"texto": [APROVADA]}]})), ("config.json", json.dumps({revisor.CHAVE_DA_PERSONA: "dele.md", revisor.CHAVE_DAS_FALAS: "dele.md", memoria.CHAVE: "notas.json"}))):
                Path(pasta, nome).write_text(corpo, encoding="utf-8")
            with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
                codigo = cli.main(["escrita", str(Path(pasta, "roteiro.md")), "--tipo", tipo, "--idioma", "en", *opcoes])
        return codigo, saida.getvalue(), {c.args[0]: c.args[1] for c in revisar.call_args_list}

    def test_mutante_le_so_o_pedido_com_a_linha_certa_e_a_fala_continua_sem_ele(self):
        texto = ROTEIRO.format(fala=FALA, pedido=BOM)
        self.assertEqual([(f.onde, f.texto) for f in leitura.dos_pedidos(texto)], [("linha 10", "The oven bakes the same bread twice."), ("linha 10", "Find out why, and show me it only bakes once.")])
        self.assertEqual([f.texto for f in leitura.do_texto(texto, tipo="roteiro")], [FALA])
        self.assertEqual(leitura.dos_pedidos("### Forno\n\n**Fala**\n\n- You bake.\n"), [])

    def test_mutante_pedido_com_cara_de_formulario(self):
        for ruim in ("You MUST bake it.", "Bake it. Constraints: no smoke.", "Acceptance criteria: warm bread.", "Return (1) the bread, (2) the cake."):
            with self.subTest(ruim):
                self.assertEqual(self.acusados(ruim), ["pedido-formal"])

    def test_mutante_pedido_com_detalhe_do_repo(self):
        for ruim in ("Fix oven.bake() for me.", "Look at oven-queue.js for me.", "Fix it when tray.ok is false.", "Use () => bread here."):
            with self.subTest(ruim):
                self.assertEqual(self.acusados(ruim), ["pedido-codigo"])

    def test_pedido_normal_passa_mesmo_longo_com_comando_md_e_numero(self):
        for bom in (BOM, "/lint Create a rule for this, and write it in docs/oven.md.", "The hook should take three seconds (at most).", "The output looks wrong, so open example.com and check it."):
            with self.subTest(bom):
                self.assertEqual(self.acusados(bom), [])

    def test_mutante_o_comando_mostra_o_aviso_do_pedido_e_so_avisa(self):
        codigo, saida, _lidos = self.rodar(ROTEIRO.format(fala=FALA, pedido="You MUST bake it."), "--so-codigo")
        self.assertEqual(codigo, 0)
        self.assertIn("linha 10: [pedido-formal]", saida)

    def test_mutante_o_revisor_le_o_pedido_num_lado_so_dele(self):
        codigo, saida, lidos = self.rodar(ROTEIRO.format(fala=FALA, pedido=BOM))
        self.assertEqual((codigo, sorted(lidos)), (0, ["conteudo", "copy", "funcao", "pedido"]))
        self.assertEqual((lidos["copy"], lidos["pedido"].split("\n")[0]), (FALA, "The oven bakes the same bread twice."))
        self.assertIn("lado pedido", saida)

    def test_mutante_roteiro_so_com_o_pedido_nao_leva_as_regras_nem_os_lados_da_fala(self):
        texto = "### Forno\n\n**Pedido ao agente**\n\n> You utilize the oven at night.\n"
        codigo, saida, lidos = self.rodar(texto)
        self.assertEqual((codigo, sorted(lidos), lidos["pedido"]), (0, ["conteudo", "pedido"], "You utilize the oven at night."))
        self.assertNotIn("linha 5:", saida)

    def test_mutante_rascunho_sem_fala_ainda_e_lido_menos_o_pedido(self):
        texto = "### Forno\n\nYou bake it now.\n\n**Pedido ao agente**\n\n> You utilize the oven.\n\n**Tela**\n\nYou see the bread.\n"
        self.assertEqual([(f.onde, f.texto) for f in leitura.do_texto(texto, tipo="roteiro")], [("linha 3", "You bake it now."), ("linha 11", "You see the bread.")])

    def test_mutante_o_achado_do_revisor_no_pedido_sai_com_a_linha_dele(self):
        saida = self.rodar(ROTEIRO.format(fala=FALA, pedido=BOM), resposta=acusa("Find out why"))[1]
        self.assertIn("linha 10: [p-pedido-normal] Find out why", saida)

    def test_mutante_pedido_aprovado_citado_em_parte_ganha_o_fica(self):
        saida = self.rodar(ROTEIRO.format(fala=FALA, pedido=APROVADA), resposta=acusa("why the bread is flat"))[1]
        self.assertIn(f"[p-pedido-normal] {revisor.FICA}: why the bread is flat", saida)

    def test_mutante_sem_pedido_ou_em_post_o_lado_nao_roda(self):
        for texto, tipo in ((f"**Fala**\n\n- {FALA}\n", "roteiro"), (ROTEIRO.format(fala=FALA, pedido=BOM), "post")):
            with self.subTest(tipo):
                self.assertNotIn("pedido", self.rodar(texto, tipo=tipo)[2])

    def test_mutante_a_excecao_do_pedido_vale_nele_e_nao_sobra_na_fala(self):
        texto = ROTEIRO.format(fala=FALA, pedido="You MUST bake it. <!-- escrita-ok pedido-formal: ele digita assim -->")
        saida = self.rodar(texto, "--so-codigo")[1]
        self.assertIn("aceito pela exceção: ele digita assim", saida)
        self.assertNotIn("[excecao]", saida)

    def test_mutante_excecao_do_pedido_fora_da_linha_da_frase_avisa(self):
        self.assertEqual(self.acusados(f"{BOM}\n\n<!-- escrita-ok pedido-formal: ele digita assim -->"), ["excecao"])


if __name__ == "__main__":
    unittest.main()
