import contextlib
import io
import json
import os
import shlex
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.escrita import quatro_us, uso

TEXTO = "I tested 11 models on my voice. Only one heard me."
FONTE = "O teste durou 3 dias."


def item(u, atende=True, **campos):
    return {"u": u, "atende": atende, "prova": "Only one heard me.", "porque": "porque sim", "troca": "", "falta": ""} | campos


def resposta(**trocados):
    return json.dumps([trocados.get(u) or item(u) for u in quatro_us.US])


class Juizo(unittest.TestCase):
    def test_tudo_certo_nao_avisa_e_o_que_falta_vira_aviso_com_prova_e_troca(self):
        self.assertEqual(quatro_us.julgar(resposta(), TEXTO), [])
        aviso, = quatro_us.julgar(resposta(util=item("util", False, troca="You learn which one heard me.")), TEXTO)
        self.assertEqual((aviso.regra, aviso.frase, aviso.melhor), ("4us", "Only one heard me.", "You learn which one heard me."))

    def test_mutante_prova_que_nao_esta_no_texto_reprova_o_juizo(self):
        with self.assertRaisesRegex(quatro_us.ErroDoJuizo, "a prova não está no texto"):
            quatro_us.julgar(resposta(util=item("util", prova="Only two heard me.")), TEXTO)

    def test_mutante_troca_com_numero_urgencia_ou_promessa_inventada_e_recusada(self):
        for troca, inventado in (("I tested 12 models.", "12"), ("Read it today.", "today"), ("It always works.", "always"), ("Teste dez modelos.", "dez"), ("Garantido.", "garantido")):
            with self.subTest(troca):
                aviso, = quatro_us.julgar(resposta(util=item("util", False, troca=troca)), TEXTO)
                self.assertNotIn(troca, aviso.melhor)
                self.assertIn(f"inventou: {inventado}", aviso.melhor)

    def test_numero_do_texto_ou_da_fonte_pode(self):
        aviso, = quatro_us.julgar(resposta(util=item("util", False, troca="11 models in 3 days.")), TEXTO, FONTE)
        self.assertEqual(aviso.melhor, "11 models in 3 days.")

    def test_sem_dado_a_ia_diz_o_que_perguntar(self):
        aviso, = quatro_us.julgar(resposta(urgente=item("urgente", False, falta="até quando vale?")), TEXTO)
        self.assertEqual(aviso.melhor, "sem troca segura; até quando vale?")

    def test_resposta_torta_nao_passa(self):
        for torta in ("oi", "{}", "[]", json.dumps([item("util")] * 4), resposta(util=item("util", False))):
            with self.subTest(torta), self.assertRaises(quatro_us.ErroDoJuizo):
                quatro_us.julgar(torta, TEXTO)

    def test_o_pedido_leva_o_texto_a_fonte_e_os_quatro_us(self):
        texto = quatro_us.pedido(TEXTO, FONTE)
        for parte in (TEXTO, FONTE, *quatro_us.US):
            self.assertIn(parte, texto)


class Chave(unittest.TestCase):
    def rodar(self, *opcoes, ci=""):
        saida = io.StringIO()
        with tempfile.TemporaryDirectory() as pasta:
            arquivo, falsa = Path(pasta, "post.txt"), Path(pasta, "ia_falsa.py")
            arquivo.write_text(TEXTO, encoding="utf-8")
            falsa.write_text(f"import sys\nassert {TEXTO.split('.')[0]!r} in sys.stdin.read()\nsys.stdout.write({resposta(unica=item('unica', False, troca='Only one model heard me.'))!r})\n", encoding="utf-8")
            comando = shlex.join([sys.executable, str(falsa)])
            with mock.patch.dict(os.environ, {"CI": ci}), contextlib.redirect_stdout(saida), contextlib.redirect_stderr(saida):
                codigo = uso.main([str(arquivo), "--tipo", "post", *(o.replace("IA", comando) for o in opcoes)])
        return codigo, saida.getvalue()

    def test_sem_a_opcao_nenhum_comando_roda(self):
        with mock.patch.object(quatro_us.subprocess, "run") as run:
            codigo, texto = self.rodar()
        run.assert_not_called()
        self.assertEqual(codigo, 0)
        self.assertNotIn("4us", texto)

    def test_com_a_opcao_a_ia_de_mentira_vira_aviso(self):
        codigo, texto = self.rodar("--quatro-us", "IA")
        self.assertEqual(codigo, 0)
        self.assertIn("[4us] unica", texto)
        self.assertIn("melhor: Only one model heard me.", texto)

    def test_no_ci_e_recusada_sem_rodar(self):
        with mock.patch.object(quatro_us.subprocess, "run") as run:
            codigo, texto = self.rodar("--quatro-us", "IA", ci="true")
        run.assert_not_called()
        self.assertEqual(codigo, 2)
        self.assertIn("não rodam no CI", texto)

    def test_comando_que_falha_sai_com_dois(self):
        self.assertEqual(self.rodar("--quatro-us", "comando-que-nao-existe-mesmo")[0], 2)


class NumeroPorExtenso(unittest.TestCase):
    def test_de_onze_a_noventa_e_numero_nos_dois_idiomas(self):
        for troca, numero in (("Teste vinte modelos", "vinte"), ("We tested twenty models", "twenty"), ("Eleven people paid", "eleven"), ("Fifteen minutes left", "fifteen"), ("Economize trinta reais", "trinta")):
            with self.subTest(troca):
                self.assertIn(numero, quatro_us.invencoes(troca, "Sem dado."))


if __name__ == "__main__":
    unittest.main()
