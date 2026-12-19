import unittest

from scripts.pesquisa import estatistica


def video(i, views, **extra):
    base = {"duracao": 600, "aba": "videos", "titulo": "titulo", "data": None}
    base.update(extra)
    return {"id": f"v{i}", "titulo": base["titulo"], "views": views, "duracao_s": base["duracao"], "aba": base["aba"], "data_aprox": base["data"]}


class TestEstatistica(unittest.TestCase):
    def test_outlier_e_comparado_com_vizinhos_e_nao_com_o_canal(self):
        antigos = [video(i, 100000) for i in range(30)]
        recentes = [video(100 + i, 1000) for i in range(30)]
        recentes[15] = video(115, 9000)
        lista = {"videos": recentes + antigos, "channel": "x"}
        estudo = estatistica.estudar(lista)
        achado = [v for v in estudo["outliers"] if v["id"] == "v115"]
        self.assertEqual(len(achado), 1)
        self.assertGreaterEqual(achado[0]["relativo"], 3)
        self.assertEqual(len(estudo["outliers"]), 1)

    def test_janela_usa_6_antes_e_6_depois_sem_o_proprio(self):
        longos = [video(i, 99999) for i in range(3)] + [video(10 + i, 1000) for i in range(6)] + [video(20, 7)] + [video(30 + i, 5000) for i in range(6)] + [video(40 + i, 99999) for i in range(3)]
        self.assertEqual(estatistica.mediana_do_periodo(9, longos), 3000)

    def test_curtos_ficam_fora_dos_longos(self):
        videos = [video(i, 1000) for i in range(20)] + [video(99, 9, duracao=30, aba="shorts")]
        estudo = estatistica.estudar({"videos": videos})
        self.assertEqual(estudo["n_longos"], 20)
        self.assertEqual(estudo["curtos"]["n_curtos"], 1)

    def test_correlacao_de_postos(self):
        self.assertEqual(estatistica.correlacao_de_postos([1, 2, 3, 4, 5], [10, 20, 30, 40, 50]), 1.0)
        self.assertEqual(estatistica.correlacao_de_postos([1, 2, 3, 4, 5], [50, 40, 30, 20, 10]), -1.0)
        self.assertIsNone(estatistica.correlacao_de_postos([1, 2], [1, 2]))

    def test_tracos_do_titulo(self):
        videos = [video(i, 5000 if i % 2 else 1000, titulo="Why 5 tools?" if i % 2 else "plain title") for i in range(20)]
        efeitos = estatistica.estudar({"videos": videos})["tracos_do_titulo"]
        self.assertGreater(efeitos["numero"]["efeito"], 1)
        self.assertEqual(efeitos["numero"]["n_com"], 10)

    def test_medianos_ficam_perto_de_um(self):
        videos = [video(i, 1000 + i * 10) for i in range(30)]
        estudo = estatistica.estudar({"videos": videos})
        self.assertTrue(all(abs(v["relativo"] - 1) < 0.3 for v in estudo["medianos"]))

    def test_cadencia_conta_longos_do_ultimo_ano(self):
        agora = 1_800_000_000
        videos = [video(i, 100, data=agora - i * 7 * 86400) for i in range(10)] + [video(50, 100, data=agora - 400 * 86400)]
        cad = estatistica.cadencia(videos, agora)
        self.assertEqual(cad["longos_12_meses"], 10)


if __name__ == "__main__":
    unittest.main()
