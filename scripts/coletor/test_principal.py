import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.coletor import __main__ as principal
from scripts.coletor import guarda

SEGREDO = "sk-" + "aB3" * 12


def fala(identidade, texto):
    base = {"id": identidade, "fonte": "ia", "data": "2026-01-02T12:00:00Z", "worker": False, "primeira": False}
    return {**base, "texto": texto}


def ler_fonte(fonte, _caminho, _desde):
    if fonte == "github":
        raise RuntimeError("fora do ar")
    return iter([fala("1", f"a chave é {SEGREDO}"), fala("2", "minha mãe ligou")] if fonte == "ia" else [])


class Rodar(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona"

    def rodar(self):
        with mock.patch.object(principal, "_ler_fonte", ler_fonte), contextlib.redirect_stdout(io.StringIO()) as saida:
            codigo = principal.main(["--pasta", str(self.pasta)])
        return codigo, saida.getvalue()

    def test_rodar_de_novo_nao_repete_e_a_falha_de_uma_fonte_aparece(self):
        self.rodar()
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 1)
        self.assertIn("ia: 0 novos, 2 no total", saida)
        self.assertIn("github: falhou (RuntimeError)", saida)

    def test_segredo_nao_chega_ao_disco_e_intimo_fica_separado(self):
        self.rodar()
        arquivos = [arquivo for arquivo in self.pasta.rglob("*") if arquivo.is_file()]
        self.assertFalse([arquivo for arquivo in arquivos if SEGREDO in arquivo.read_text(encoding="utf-8")])
        self.assertNotIn("mãe", (self.pasta / "filtrado/2026-01-02.jsonl").read_text(encoding="utf-8"))
        self.assertIn("mãe", (self.pasta / "autoconhecimento/2026-01-02.md").read_text(encoding="utf-8"))

    def test_so_o_dono_le(self):
        self.rodar()
        for caminho in [self.pasta, *self.pasta.rglob("*")]:
            self.assertEqual(caminho.stat().st_mode & 0o077, 0, caminho.name)


class Guardar(unittest.TestCase):
    def test_linha_cortada_no_meio_nao_estraga_a_seguinte(self):
        with tempfile.TemporaryDirectory() as nome:
            caminho = Path(nome) / "bruto/ia.jsonl"
            guarda.acrescentar(caminho, [fala("1", "um")])
            with open(caminho, "a", encoding="utf-8") as arquivo:
                arquivo.write('{"id": "2", "tex')
            guarda.acrescentar(caminho, [fala("2", "dois")])
            self.assertEqual([item["id"] for item in guarda.ler(caminho)], ["1", "2"])
