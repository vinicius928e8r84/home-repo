import importlib.util
import os
import tempfile
import unittest
from unittest import mock

TEM_DEPENDENCIAS = bool(importlib.util.find_spec("PIL") and importlib.util.find_spec("cv2"))
if TEM_DEPENDENCIAS:
    from scripts.pesquisa import canais, coleta, semana



@unittest.skipUnless(TEM_DEPENDENCIAS, "faltam pillow e opencv (pip install -r scripts/video/requirements-montar.txt)")
class TestCanais(unittest.TestCase):
    def test_apelido(self):
        self.assertEqual(canais.apelido("Theo - t3․gg"), "theo-t3-gg")

    def test_base_da_url(self):
        self.assertEqual(coleta.base_da_url("https://www.youtube.com/@x/videos/"), "https://www.youtube.com/@x")
        self.assertEqual(coleta.base_da_url("https://www.youtube.com/@x"), "https://www.youtube.com/@x")

    def test_opcoes(self):
        o = canais.ler_opcoes(["u1", "--saida", "/tmp/a", "--outliers", "2", "--atualizar", "u2"])
        self.assertEqual((o["urls"], o["saida"], o["outliers"], o["atualizar"]), (["u1", "u2"], "/tmp/a", 2, True))
        with self.assertRaises(ValueError):
            canais.ler_opcoes(["--nada"])

    def test_sem_url_mostra_uso(self):
        with tempfile.TemporaryDirectory() as pasta, mock.patch("sys.stdout"):
            self.assertEqual(canais.main(["--saida", pasta]), 2)

    def test_comparar_semanas(self):
        antes = {"videos": [{"id": "a", "titulo": "A", "views": 1000}, {"id": "b", "titulo": "B", "views": 100}]}
        depois = {"videos": [{"id": "a", "titulo": "A", "views": 5000}, {"id": "b", "titulo": "B", "views": 110}, {"id": "c", "titulo": "C", "views": 7}]}
        d = semana.comparar(antes, depois)
        self.assertEqual([v["id"] for v in d["novos"]], ["c"])
        self.assertEqual(d["maiores_ganhos"][0]["id"], "a")
        self.assertEqual([g["id"] for g in d["acelerando"]], ["a"])

    def test_guardar_e_ler_a_ultima_lista(self):
        with tempfile.TemporaryDirectory() as pasta:
            self.assertIsNone(semana.ultima_lista(pasta))
            from datetime import date
            semana.guardar_lista(pasta, {"videos": [1]}, date(2026, 12, 1))
            semana.guardar_lista(pasta, {"videos": [1, 2]}, date(2026, 12, 8))
            self.assertEqual(len(semana.ultima_lista(pasta)["videos"]), 2)
            self.assertTrue(os.path.exists(os.path.join(pasta, "lista-2026-12-01.json")))

    def test_envolver_nao_repete_quando_ja_envolvido(self):
        with mock.patch.dict(os.environ, {canais.MARCA_DO_ENVOLTORIO: "1"}):
            self.assertIsNone(canais.envolver(["x"]))


if __name__ == "__main__":
    unittest.main()
