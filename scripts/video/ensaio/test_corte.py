import os
import tempfile
import unittest

from scripts.video.ensaio import corte, fatias, som, test_apoio


def preparar_som(pasta, vale):
    caminho = os.path.join(pasta, "fala.wav")
    palavras = test_apoio.falar(test_apoio.PALAVRAS[:6], caminho, vale=vale)
    return som.envelope(caminho), palavras


class TesteDoCorte(unittest.TestCase):
    def test_vale_de_silencio_vira_corte_firme_entre_as_palavras(self):
        with tempfile.TemporaryDirectory() as pasta:
            env, palavras = preparar_som(pasta, 0.1)
            cortes = corte.cortar(env, palavras)
        self.assertEqual(len(cortes), 7)
        self.assertTrue(all(c["ok"] and c["silencio"] for c in cortes))
        for c, (_, _, fim) in zip(cortes[1:], palavras):
            self.assertLessEqual(c["de"], fim + 0.03)

    def test_palavras_coladas_sem_vale_nao_viram_corte_firme(self):
        with tempfile.TemporaryDirectory() as pasta:
            env, palavras = preparar_som(pasta, 0.0)
            cortes = corte.cortar(env, palavras)
        meio = cortes[1:-1]
        self.assertTrue(meio)
        self.assertFalse(any(c["ok"] for c in meio))
        self.assertTrue(cortes[0]["ok"] and cortes[-1]["ok"])

    def test_cortes_ficam_em_ordem_e_o_repetido_e_marcado(self):
        cortes = [{"t": 1.0, "ok": True}, {"t": 1.0, "ok": True}, {"t": 2.0, "ok": True}]
        corte.marcar_fora_de_ordem(cortes)
        self.assertEqual([c["ok"] for c in cortes], [True, False, True])

    def test_alvos_ficam_entre_os_centros_das_palavras_vizinhas(self):
        pontos = corte.alvos_e_limites([("a", 1.0, 2.0), ("b", 2.2, 3.0)], 5.0, 0.12)
        self.assertEqual(pontos[1][0], 2.1)
        self.assertEqual(pontos[1][1], (1.5, 2.6))
        self.assertEqual(pontos[0][1][0], 0.88)
        self.assertEqual(pontos[-1][1][1], 3.12)


class TesteDaFatia(unittest.TestCase):
    def fonte(self, vale):
        with tempfile.TemporaryDirectory() as pasta:
            env, palavras = preparar_som(pasta, vale)
        cortes = corte.cortar(env, palavras)
        return fatias.Fonte([p[0] for p in palavras], cortes), cortes

    def test_fatia_de_palavra_comeca_e_termina_dentro_do_silencio(self):
        fonte, cortes = self.fonte(0.1)
        f = fatias.fatia(fonte, 1, 2)
        self.assertEqual(f["t"], "two")
        self.assertFalse(f["ligada"])
        self.assertGreaterEqual(f["a"], cortes[1]["de"])
        self.assertLessEqual(f["a"], cortes[1]["ate"] + 0.001)
        self.assertGreaterEqual(f["b"], cortes[2]["de"] - 0.001)
        self.assertLessEqual(f["b"], cortes[2]["ate"])

    def test_sem_vale_a_fatia_se_estende_ate_o_corte_firme_e_marca_ligada(self):
        fonte, _ = self.fonte(0.0)
        f = fatias.fatia(fonte, 1, 2)
        self.assertTrue(f["ligada"])
        self.assertEqual(f["t"], " ".join(test_apoio.PALAVRAS[:6]))

    def test_tres_palavras_deslizam_de_uma_em_uma(self):
        self.assertEqual(fatias.tres_palavras(5), [(0, 3), (1, 4), (2, 5)])
        self.assertEqual(fatias.tres_palavras(2), [(0, 2)])

    def test_blocos_precisam_cobrir_a_frase_inteira(self):
        faixas, falhas = fatias.blocos_da_frase(["a", "b", "c"], ["a b", "c"], "x")
        self.assertEqual((faixas, falhas), ([(0, 2), (2, 3)], []))
        self.assertTrue(fatias.blocos_da_frase(["a", "b", "c"], ["a b"], "x")[1])

    def test_palavra_forte_ausente_ou_sem_mapa_e_falha(self):
        self.assertEqual(fatias.fortes_da_frase(["one", "two"], ["two"], "x"), ([(1, 2)], []))
        self.assertTrue(fatias.fortes_da_frase(["one"], ["zebra"], "x")[1])
        self.assertTrue(fatias.fortes_da_frase(["one"], [], "x")[1])


if __name__ == "__main__":
    unittest.main()
