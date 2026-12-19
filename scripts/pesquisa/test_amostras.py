import importlib.util
import unittest

TEM_DEPENDENCIAS = bool(importlib.util.find_spec("PIL") and importlib.util.find_spec("cv2"))
if TEM_DEPENDENCIAS:
    from scripts.pesquisa import amostras, folha, quadros



def v(i, rel):
    return {"id": f"v{i}", "relativo": rel, "titulo": "t", "views": 100}


@unittest.skipUnless(TEM_DEPENDENCIAS, "faltam pillow e opencv (pip install -r scripts/video/requirements-montar.txt)")
class TestAmostras(unittest.TestCase):
    def test_escolhe_outliers_e_medianos_sem_repetir(self):
        estudo = {"melhores": [v(i, 9 - i) for i in range(8)], "medianos": [v(0, 1), v(20, 1.0), v(21, 1.1), v(22, 0.9), v(23, 1)]}
        escolha = amostras.escolher(estudo)
        self.assertEqual([x["papel"] for x in escolha], ["outlier"] * 5 + ["mediano"] * 3)
        self.assertEqual(len({x["id"] for x in escolha}), 8)

    def test_formatar_views(self):
        self.assertEqual(folha.formatar_views(1_500_000), "1.5M")
        self.assertEqual(folha.formatar_views(42_000), "42k")
        self.assertEqual(folha.formatar_views(None), "?")

    def test_fundo_com_musica_nas_pausas(self):
        palavras = [{"t": float(t), "p": "a"} for t in range(0, 20, 6)]
        niveis = [-20.0] * 80
        com_musica = quadros.medir_fundo([-20.0 if i % 8 < 2 else -30.0 for i in range(80)], palavras)
        sem_musica = quadros.medir_fundo([-20.0 if i % 8 < 2 else -70.0 for i in range(80)], palavras)
        self.assertTrue(com_musica["musica_provavel"])
        self.assertFalse(sem_musica["musica_provavel"])
        self.assertIsNone(quadros.medir_fundo([], palavras)["fundo_db"])
        self.assertEqual(len(niveis), 80)


if __name__ == "__main__":
    unittest.main()
