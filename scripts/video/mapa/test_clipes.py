import io
import unittest
from contextlib import redirect_stderr
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.mapa import clipes
    from scripts.video.montar.base import ErroDeMontagem


def parte():
    return SimpleNamespace(pd=SimpleNamespace(revelacao=SimpleNamespace(adianto=0.1, duracao=0.4)))


def palavra(t, w, cena=2):
    return {"t": t, "e": t + 0.2, "w": w, "k": 0, "cena": cena}


FALA = [palavra(10.0, "just"), palavra(10.3, "a"), palavra(10.6, "system"), palavra(12.0, "ticket"), palavra(15.0, "ticket"), palavra(30.0, "later", 3)]


@exige_numpy
class HoraDoPasso(unittest.TestCase):
    def setUp(self):
        veloz = mock.patch.object(clipes, "velocidade_em", lambda P, t: 2.0)
        veloz.start()
        self.addCleanup(veloz.stop)
        self.contexto = (parte(), FALA, 8.0)

    def test_fixo_nao_tem_hora_e_inicio_e_o_comeco_da_cena(self):
        self.assertIsNone(clipes.hora_do_passo({"na": "@fixo"}, [2], self.contexto))
        self.assertEqual(clipes.hora_do_passo({"na": "@inicio"}, [2], self.contexto), 8.0)
        self.assertEqual(clipes.hora_do_passo({"na": "@inicio", "depois": 0.5}, [2], self.contexto), 9.0)

    def test_a_deixa_entra_com_o_adianto_e_o_atraso_na_velocidade_do_trecho(self):
        self.assertAlmostEqual(clipes.hora_do_passo({"na": "just a system"}, [2], self.contexto), 9.9)
        self.assertAlmostEqual(clipes.hora_do_passo({"na": "ticket", "depois": 0.15}, [2], self.contexto), 12.2)
        self.assertAlmostEqual(clipes.hora_do_passo({"na": "ticket", "vez": 2}, [2], self.contexto), 14.9)

    def test_a_deixa_vale_em_qualquer_cena_do_mapa(self):
        self.assertAlmostEqual(clipes.hora_do_passo({"na": "later"}, [2, 3], self.contexto), 29.9)

    def test_deixa_que_ninguem_diz_para_com_o_nome_dela(self):
        with self.assertRaisesRegex(ErroDeMontagem, "a deixa 'nunca dita' não é dita nas cenas \\[2\\]"):
            clipes.hora_do_passo({"na": "nunca dita"}, [2], self.contexto)

    def test_passo_fora_da_ordem_da_fala_para_com_conserto(self):
        fotos = {"chave": "c", "cenas": [2], "passos": [{"na": "ticket"}, {"na": "just a system"}]}
        with self.assertRaisesRegex(ErroDeMontagem, "c: o passo 2 \\('just a system'\\) entra antes do passo 1. Conserto"):
            clipes.horas_dos_passos(fotos, self.contexto)

    def test_fixo_depois_de_passo_com_hora_e_recusado(self):
        fotos = {"chave": "c", "cenas": [2], "passos": [{"na": "ticket"}, {"na": "@fixo"}]}
        with self.assertRaises(ErroDeMontagem):
            clipes.horas_dos_passos(fotos, self.contexto)

    def test_a_ordem_certa_devolve_uma_hora_por_passo(self):
        fotos = {"chave": "c", "cenas": [2], "passos": [{"na": "@fixo"}, {"na": "just a system"}, {"na": "ticket"}]}
        horas = clipes.horas_dos_passos(fotos, self.contexto)
        self.assertIsNone(horas[0])
        self.assertEqual([round(h, 2) for h in horas[1:]], [9.9, 11.9])


@exige_numpy
class Mistura(unittest.TestCase):
    def test_antes_da_primeira_deixa_so_a_foto_com_as_pecas_fixas(self):
        self.assertEqual(clipes.pesos([None, 5.0, 6.0], 4.0, 0.4), (0.0, 1.0, 0.0, 0.0))
        self.assertEqual(clipes.pesos([5.0, 6.0], 4.0, 0.4), (1.0, 0.0, 0.0))

    def test_no_meio_da_entrada_as_duas_fotos_se_fundem(self):
        self.assertEqual(clipes.pesos([5.0, 6.0], 5.1, 0.4), (0.75, 0.25, 0.0))
        self.assertEqual(clipes.pesos([5.0, 6.0], 5.4, 0.4), (0.0, 1.0, 0.0))

    def test_entradas_encavaladas_nunca_passam_a_de_tras_na_frente(self):
        peso = clipes.pesos([5.0, 5.1], 5.2, 0.4)
        self.assertEqual(peso, (0.5, 0.25, 0.25))
        self.assertAlmostEqual(sum(peso), 1.0)

    def test_os_pesos_somam_um_em_qualquer_hora(self):
        for decimos in range(0, 80):
            peso = clipes.pesos([None, 1.0, 1.15, 3.0, 3.05, 6.0], decimos / 10, 0.38)
            self.assertAlmostEqual(sum(peso), 1.0, places=2)
            self.assertTrue(all(p >= 0 for p in peso))

    def test_misturar_devolve_a_foto_inteira_ou_a_media_pesada(self):
        imagens = [np.full((2, 2, 3), valor, dtype=np.uint8) for valor in (0, 100, 200)]
        self.assertEqual(clipes.misturar(imagens, (0.0, 1.0, 0.0)), imagens[1].tobytes())
        meio = np.frombuffer(clipes.misturar(imagens, (0.0, 0.25, 0.75)), dtype=np.uint8)
        self.assertEqual(set(meio.tolist()), {175})


@exige_numpy
class Ancoras(unittest.TestCase):
    def test_uma_ancora_por_peca_do_corte_com_a_hora_dela_no_clipe(self):
        pecas = [{"f0": 300, "n": 60, "t": 20.0}, {"f0": 900, "n": 30, "t": 22.0}]
        self.assertEqual(clipes.ancoras(pecas, 20.0, 30), [[10.0, 11.9667, 0.0], [30.0, 30.9667, 2.0]])


@exige_numpy
class Comando(unittest.TestCase):
    def test_sem_os_quatro_caminhos_mostra_o_uso(self):
        erros = io.StringIO()
        with redirect_stderr(erros):
            self.assertEqual(clipes.main(["so-um"]), 2)
        self.assertIn(clipes.USO, erros.getvalue())


if __name__ == "__main__":
    unittest.main()
