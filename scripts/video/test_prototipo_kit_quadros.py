import contextlib
import io
import json
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from PIL import Image

from scripts.video.prototipo_kit import montar
from scripts.video import test_prototipo_kit as base_do_kit


def setUpModule():
    unittest.enterModuleContext(mock.patch.object(montar.pessoal, "dado", return_value="vps.tail000000.ts.net"))


class QuadrosDoKit(unittest.TestCase):
    def test_quadros_vao_para_a_cena_do_kit_e_cena_so_de_quadros_ganha_aba(self):
        base = {"bloco": "D", "treino": "https://treino/", "ritmo_ppm": 160, "focos": [], "classes": [{"n": 2, "nome": "Ligação", "como": "arco", "exemplo": "back_in"}], "cenas": [base_do_kit.cena_do_kit(figura="mapa")]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            args = base_do_kit.Montagem.pastas(self, raiz, base)
            for cena, nome in ((5, "Context"), (9, "Run")):
                (raiz / "quadros" / f"cena-{cena:02}").mkdir(parents=True, exist_ok=True)
                for n in (1, 2):
                    Image.new("RGB", (4, 4)).save(raiz / "quadros" / f"cena-{cena:02}" / f"0{n}.png")
                quadros = [{"arquivo": f"cena-{cena:02}/0{n}.png", "pecas": [f"p{n}"], "entra_s": n} for n in (1, 2)]
                indice = json.loads((raiz / "quadros" / "quadros.json").read_text("utf-8")) if (raiz / "quadros" / "quadros.json").exists() else {}
                indice[str(cena)] = {"nome": nome, "quadros": quadros}
                (raiz / "quadros" / "quadros.json").write_text(json.dumps(indice), "utf-8")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(montar.main(args), 0)
            feito = raiz / "saida"
            texto = (feito / "dados.js").read_text("utf-8")
            dados = json.loads(texto[len("window.KIT = ") : -2])
            self.assertEqual([q["pecas"] for q in dados["cenas"][0]["quadros"]], [["p1"], ["p2"]])
            self.assertEqual([(c["cena"], c["titulo"]) for c in dados["so_quadros"]], [(5, "Context")])
            for nome in ("cena-05/02.png", "cena-09/01.png"):
                self.assertTrue((feito / "quadros" / nome).is_file(), nome)

    def test_quadro_que_falta_na_pasta_recusa_o_kit(self):
        base = {"classes": [], "cenas": [base_do_kit.cena_do_kit()]}
        with tempfile.TemporaryDirectory() as pasta:
            raiz = Path(pasta)
            args = base_do_kit.Montagem.pastas(self, raiz, base)
            (raiz / "quadros").mkdir()
            (raiz / "quadros" / "quadros.json").write_text(json.dumps({"5": {"nome": "x", "quadros": [{"arquivo": "cena-05/01.png", "pecas": ["a"]}]}}), "utf-8")
            erros = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(erros):
                codigo = montar.main(args)
        self.assertEqual(codigo, 1)
        self.assertIn("falta o quadro cena-05/01.png", erros.getvalue())

    def test_sem_o_endereco_na_pasta_privada_o_kit_nao_sai_e_diz_onde_por(self):
        base = {"treino": "https://{host}/", "classes": [], "cenas": [base_do_kit.cena_do_kit(figura="mapa")]}
        with tempfile.TemporaryDirectory() as pasta:
            args = base_do_kit.Montagem.pastas(self, Path(pasta), base)
            erros = io.StringIO()
            with mock.patch.object(montar.pessoal, "dado", lambda _chave, padrao=None: padrao), contextlib.redirect_stderr(erros):
                codigo = montar.main(args)
        self.assertEqual(codigo, 1)
        self.assertIn("config.json", erros.getvalue())
