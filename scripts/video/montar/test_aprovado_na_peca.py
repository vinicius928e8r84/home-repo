import unittest

from scripts.video.montar.base import ErroDeMontagem
from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class AprovadoNaPeca(unittest.TestCase):
    def declarado(self, m):
        from scripts.video.montar.motion_plano import declarado
        return declarado(m, "caixa")

    def test_peca_sem_a_chave_nao_declara_nada(self):
        self.assertIsNone(self.declarado({"nome": "x"}))

    def test_animacao_e_visual_valem(self):
        self.assertEqual(self.declarado({"aprovado": "animacoes/cartao"}), "animacoes/cartao")
        self.assertEqual(self.declarado({"aprovado": "visuais/logo"}), "visuais/logo")

    def test_lista_desconhecida_ou_sem_id_ou_nao_texto_e_recusada(self):
        for ruim in ("falas/1", "animacoes/", "animacoes", 3, ["animacoes/a"]):
            with self.subTest(ruim), self.assertRaisesRegex(ErroDeMontagem, "motion caixa: aprovado precisa ser lista/id"):
                self.declarado({"aprovado": ruim})


if __name__ == "__main__":
    unittest.main()
