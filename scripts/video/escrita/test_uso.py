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
from scripts.video.escrita import invencoes, revisor

TEXTO = "The test was written by the agent."
RESPONDEU = json.dumps({"respostas": [{"pergunta": p, "resposta": "nao-se-aplica", "frase": "", "porque": "", "melhor": ""} for p in ("p-voz", "p-certeza", *revisor.perguntas(revisor.VOLTA))], "achados": []})


class UmComandoSo(unittest.TestCase):
    def rodar(self, *opcoes, ci="", texto=TEXTO, **resposta):
        saida = io.StringIO()
        with tempfile.TemporaryDirectory() as pasta, mock.patch("os.nice"), mock.patch.dict(os.environ, {"CI": ci, pessoal.VARIAVEL: pasta}), mock.patch.object(revisor, "chamar", **resposta) as chamar:
            arquivo = Path(pasta, "post.txt")
            arquivo.write_text(texto, encoding="utf-8")
            Path(pasta, "dele.md").write_text("Okay, you bake it.", encoding="utf-8")
            Path(pasta, "config.json").write_text(json.dumps({revisor.CHAVE_DA_PERSONA: "dele.md", revisor.CHAVE_DAS_FALAS: "dele.md"}), encoding="utf-8")
            with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
                codigo = cli.main(["escrita", str(arquivo), "--tipo", "post", *opcoes])
        return codigo, saida.getvalue(), chamar.call_count

    def test_sem_opcao_nenhuma_roda_o_codigo_e_depois_o_revisor(self):
        codigo, texto, chamadas = self.rodar(return_value=RESPONDEU)
        self.assertEqual((codigo, chamadas), (0, 3))
        self.assertLess(texto.index("[ativa]"), texto.index("lado copy"))
        self.assertIn("lado funcao", texto)

    def test_mutante_revisor_que_falha_sai_com_dois_e_nao_leva_os_avisos_do_codigo(self):
        codigo, texto, _chamadas = self.rodar(side_effect=revisor.ErroDoRevisor("sem cota"))
        self.assertEqual(codigo, 2)
        for parte in ("[ativa]", "sem cota", "revisão incompleta"):
            self.assertIn(parte, texto)

    def test_no_ci_so_com_codigo_e_sem_frase_o_revisor_nao_roda_e_o_comando_diz(self):
        for opcoes, ci, texto, motivo in (((), "true", TEXTO, "não roda no CI"), (("--so-codigo",), "", TEXTO, "pedido só o código"), ((), "", "", "não tem frase")):
            with self.subTest(motivo):
                codigo, saida, chamadas = self.rodar(*opcoes, ci=ci, texto=texto)
                self.assertEqual((codigo, chamadas), (0, 0))
                self.assertIn(motivo, saida)

    def test_o_revisar_copy_saiu_do_menu(self):
        self.assertNotIn("revisar-copy", cli.DO_LACO)


class TrocaInventada(unittest.TestCase):
    def test_mutante_numero_urgencia_ou_promessa_que_nao_estava_no_texto(self):
        for troca, inventado in (("I tested 12 models.", "12"), ("Read it today.", "today"), ("It always works.", "always"), ("Teste vinte modelos.", "vinte"), ("Eleven people paid", "eleven"), ("Garantido.", "garantido")):
            with self.subTest(troca):
                self.assertEqual(invencoes.invencoes(troca, "I tested 11 models."), [inventado])
        self.assertEqual(invencoes.invencoes("11 models heard me.", "I tested 11 models."), [])


if __name__ == "__main__":
    unittest.main()
