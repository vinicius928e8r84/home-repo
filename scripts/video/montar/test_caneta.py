import unittest
from types import SimpleNamespace

from scripts.video.montar.caneta import marcas, partes

LG = SimpleNamespace(cor_forte="&H0038CCFA", cor_cantada="&H00FFFFFF", cor_caneta="&H00F2BC59", fade_entra=80, fade_sai=60)
BLOCO = {"ini": 1.0, "fim": 3.0, "marcas": [(1.03, "So", False), (1.5, "what", False), (2.0, "42", True)]}


class Caneta(unittest.TestCase):
    def test_um_evento_por_palavra_cobrindo_o_bloco_inteiro(self):
        p = partes(LG, BLOCO)
        self.assertEqual([(a, z) for a, z, _ in p], [(1.0, 1.5), (1.5, 2.0), (2.0, 3.0)])

    def test_so_a_palavra_atual_tem_sublinhado_azul(self):
        p = partes(LG, BLOCO)
        self.assertIn("{\\u1\\1c&H00F2BC59&}So{\\u0\\1c&H00FFFFFF&} what", p[0][2])
        self.assertIn("So {\\u1\\1c&H00F2BC59&}what{\\u0", p[1][2])
        self.assertEqual(p[0][2].count("\\u1"), 1)

    def test_palavra_forte_mantem_a_cor_de_destaque_mesmo_ativa(self):
        p = partes(LG, BLOCO)
        self.assertIn("{\\1c&H0038CCFA&}42{\\1c&H00FFFFFF&}", p[0][2])
        self.assertIn("{\\u1}{\\1c&H0038CCFA&}42{\\1c&H00FFFFFF&}{\\u0}", p[2][2])

    def test_numero_tem_a_cor_de_destaque_sem_estar_na_lista(self):
        P = SimpleNamespace(cfg={"destaques": ["tree"]})
        b = [{"w": "Maybe", "t": 1.0}, {"w": "200?", "t": 1.5}, {"w": "trees", "t": 2.0}, {"w": "tree.", "t": 2.5}]
        self.assertEqual([f for _, _, f in marcas(P, b, lambda P, t: t)], [False, True, False, True])

    def test_fade_so_na_entrada_do_primeiro_e_na_saida_do_ultimo(self):
        p = partes(LG, BLOCO)
        self.assertTrue(p[0][2].startswith("{\\fad(80,0)}"))
        self.assertTrue(p[1][2].startswith("{\\fad(0,0)}"))
        self.assertTrue(p[2][2].startswith("{\\fad(0,60)}"))


class LegendaB(unittest.TestCase):
    LB = SimpleNamespace(cor_forte="&H0019C4FC", cor_cantada="&H00FFFFFF", cor_caneta="&H00F7AB4D", fade_entra=80, fade_sai=60, destaque="rotulos", escala_falada=105)
    B = {"ini": 1.0, "fim": 3.0, "marcas": [(1.0, "So", False), (1.5, "map", True)]}

    def test_falada_fica_azul_sublinhada_e_um_pouco_maior(self):
        p = partes(self.LB, self.B)
        self.assertIn("{\\u1\\1c&H00F7AB4D&\\fscx105\\fscy105}So{\\u0", p[0][2])

    def test_chave_falada_cresce_e_volta_ao_tamanho_normal(self):
        b = {"ini": 1.0, "fim": 3.0, "marcas": [(1.0, "map", True)]}
        self.assertIn("{\\u1\\fscx105\\fscy105}{\\1c&H0019C4FC&}map{\\1c&H00FFFFFF&}{\\u0\\fscx100\\fscy100}", partes(self.LB, b)[0][2])

    def test_palavra_chave_do_mapa_e_ambar_mesmo_sem_ser_a_falada(self):
        p = partes(self.LB, self.B)
        self.assertIn("{\\1c&H0019C4FC&}map{\\1c&H00FFFFFF&}", p[0][2])

    def test_so_vale_a_chave_marcada_no_mapa_nao_a_lista_de_destaques(self):
        P = SimpleNamespace(cfg={"destaques": ["tree"]})
        b = [{"w": "tree", "t": 1.0, "chave": False}, {"w": "42", "t": 2.0}]
        self.assertEqual([f for _, _, f in marcas(P, b, lambda P, t: t)], [False, True])
