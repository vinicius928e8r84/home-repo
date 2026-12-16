import unittest

from scripts.video import enfase


def p(palavra, inicio, **medidas):
    base = {"tom_hz": 120.0, "energia_db": 60.0, "duracao_s": 0.3, **medidas}
    return {"palavra": palavra, "inicio": inicio, "fim": inicio + base["duracao_s"], **base}


FRASE = [p("this", 0), p("is", 0.4), p("REAL", 0.8, tom_hz=180, energia_db=70, duracao_s=0.6), p("code", 1.5), p("today", 1.9)]


class SaiuForte(unittest.TestCase):
    def test_mais_alta_mais_forte_e_mais_longa_que_as_vizinhas(self):
        self.assertEqual(enfase.enfase_pct([FRASE], ["real"]), 100)

    def test_faltando_um_dos_tres_eixos_nao_conta(self):
        for eixo, valor in (("tom_hz", 120.0), ("energia_db", 60.0), ("duracao_s", 0.3)):
            frase = [dict(w) for w in FRASE]
            frase[2][eixo] = valor
            self.assertEqual(enfase.enfase_pct([frase], ["real"]), 0, eixo)

    def test_porcentagem_so_das_palavras_fortes_achadas(self):
        frase = [dict(w) for w in FRASE]
        frase[4].update(tom_hz=100.0)
        self.assertEqual(enfase.enfase_pct([frase], ["real", "today"]), 50)

    def test_palavra_forte_que_nao_foi_dita_nao_entra_na_conta(self):
        self.assertIsNone(enfase.enfase_pct([FRASE], ["never"]))

    def test_sem_medida_de_tom_nao_da_para_julgar(self):
        frase = [dict(w) for w in FRASE]
        frase[2]["tom_hz"] = None
        self.assertIsNone(enfase.enfase_pct([frase], ["real"]))

    def test_vizinhas_nao_atravessam_pausa_de_meio_segundo(self):
        antes = [p("a", 0), p("b", 0.4)]
        depois = [p("c", 3.0, tom_hz=200, energia_db=80, duracao_s=0.8), p("d", 3.4)]
        achadas = enfase.vizinhas(antes + depois, 2)
        self.assertEqual([w["palavra"] for w in achadas], ["d"])

    def test_palavra_sozinha_no_bloco_nao_tem_com_quem_comparar(self):
        sozinha = [p("a", 0), p("REAL", 5.0, tom_hz=300, energia_db=90, duracao_s=1.0), p("b", 10.0)]
        self.assertIsNone(enfase.enfase_pct([sozinha], ["real"]))

    def test_janela_de_duas_palavras_de_cada_lado(self):
        longa = [p(f"w{i}", i * 0.4) for i in range(9)]
        self.assertEqual(len(enfase.vizinhas(longa, 4)), 4)


if __name__ == "__main__":
    unittest.main()
