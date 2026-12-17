import contextlib
import io
import json
import os
import tempfile
import unittest

from scripts.video import registro, rodadas

SAIU = "2026-12-10T09:28:00-03:00"
RESPONDEU = "2026-12-10T10:30:00-03:00"


def linha(rodada, **mudancas):
    base = {
        "quando": "2026-12-10T10:31:00-03:00", "serie": "software-factory", "parte": 2, "etapa": "roteiro", "tipo": "rodada",
        "quem": "worker", "ferramenta": "video 0.1.0", "rodada": rodada, "saiu": SAIU, "respondeu": RESPONDEU, "comentarios": 30,
    }
    return {**base, **mudancas}


def painel_de(pasta):
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        codigo = rodadas.main([pasta])
    return codigo, saida.getvalue()


class Mutantes(unittest.TestCase):
    def test_mutante_terceira_rodada_de_uma_parte_reprova(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertEqual(registro.anexar(pasta, linha(1)), [])
            self.assertEqual(registro.anexar(pasta, linha(2)), [])
            erros = registro.anexar(pasta, linha(3))
            self.assertEqual(len(erros), 1)
            self.assertIn("só tem até 2 rodadas", erros[0])
            self.assertIn("retro da rodada", erros[0])
            self.assertEqual(len(rodadas.linhas_do_arquivo(os.path.join(pasta, "registro.jsonl"))), 2)
            self.assertIn("a próxima é a 1", registro.anexar(pasta, linha(2, parte=3))[0])


    def test_mutante_rodada_fora_de_ordem_ou_repetida_reprova(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertIn("a próxima é a 1", registro.anexar(pasta, linha(2))[0])
            self.assertEqual(registro.anexar(pasta, linha(1)), [])
            self.assertIn("a próxima é a 2", registro.anexar(pasta, linha(1))[0])

    def test_mutante_rodada_sem_horas_ou_comentarios_reprova(self):
        for campo in ("saiu", "respondeu", "comentarios", "rodada"):
            mutante = {k: v for k, v in linha(1).items() if k != campo}
            with self.subTest(campo=campo):
                self.assertTrue(any(campo in e for e in registro.validar(mutante)))
        self.assertTrue(rodadas.erros_da_rodada(linha(1, saiu="ontem")))
        self.assertTrue(rodadas.erros_da_rodada(linha(1, saiu="2026-12-10T09:28:00")))
        self.assertTrue(rodadas.erros_da_rodada(linha(1, respondeu="2026-12-10T08:00:00-03:00")))
        self.assertTrue(rodadas.erros_da_rodada(linha(0)))
        self.assertTrue(rodadas.erros_da_rodada(linha(1, comentarios=-1)))
        self.assertTrue(rodadas.erros_da_rodada(linha(True)))
        self.assertEqual(rodadas.erros_da_rodada(linha(1)), [])


class Painel(unittest.TestCase):
    def test_rodadas_e_minutos_por_parte(self):
        with tempfile.TemporaryDirectory() as pasta:
            registro.anexar(pasta, linha(1))
            registro.anexar(pasta, linha(2, comentarios=2, respondeu="2026-12-10T09:58:00-03:00"))
            registro.anexar(pasta, {**linha(1), "parte": 3})
            codigo, saida = painel_de(pasta)
        self.assertEqual(codigo, 0)
        self.assertIn("software-factory parte 2: 2 de 2 rodadas, 32 comentários, 92 min de leitura", saida)
        self.assertIn("software-factory parte 3: 1 de 2 rodadas, 30 comentários, 62 min de leitura", saida)

    def test_sem_rodadas_e_sem_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            with open(os.path.join(pasta, "registro.jsonl"), "w", encoding="utf-8") as arquivo:
                arquivo.write(json.dumps({"tipo": "tentativa"}) + "\n")
            self.assertIn("nenhuma rodada", painel_de(pasta)[1])
            erro = io.StringIO()
            with contextlib.redirect_stderr(erro):
                self.assertEqual(rodadas.main([os.path.join(pasta, "nada.jsonl")]), 2)
                self.assertEqual(rodadas.main([]), 2)

    def test_rodada_so_existe_na_etapa_de_roteiro(self):
        self.assertTrue(registro.validar(linha(1, etapa="edicao")))


if __name__ == "__main__":
    unittest.main()
