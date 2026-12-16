import unittest

from scripts.video import enfase

try:
    import numpy
except ImportError:
    numpy = None


def p(palavra, inicio, **medidas):
    base = {"tom_max_hz": 120.0, "energia_max_db": 60.0, "duracao_s": 0.3, **medidas}
    return {"palavra": palavra, "inicio": inicio, "fim": inicio + base["duracao_s"], **base}


FORTE = {"tom_max_hz": 180, "energia_max_db": 70, "duracao_s": 0.6}
FRASE = [p("this", 0), p("is", 0.4), p("REAL", 0.8, **FORTE), p("code", 1.5), p("today", 1.9)]


class SaiuForte(unittest.TestCase):
    def test_mais_alta_mais_forte_e_mais_longa_que_as_vizinhas(self):
        self.assertEqual(enfase.enfase_pct([FRASE], ["real"]), 100)

    def test_sem_a_altura_nao_conta_mesmo_com_energia_e_duracao(self):
        frase = [dict(w) for w in FRASE]
        frase[2]["tom_max_hz"] = 120.0
        self.assertEqual(enfase.enfase_pct([frase], ["real"]), 0)

    def test_altura_e_um_dos_dois_apoios_bastam(self):
        for eixo, valor in (("energia_max_db", 60.0), ("duracao_s", 0.3)):
            frase = [dict(w) for w in FRASE]
            frase[2][eixo] = valor
            self.assertEqual(enfase.enfase_pct([frase], ["real"]), 100, eixo)

    def test_altura_sem_nenhum_dos_apoios_nao_conta(self):
        frase = [dict(w) for w in FRASE]
        frase[2].update(energia_max_db=60.0, duracao_s=0.3)
        self.assertEqual(enfase.enfase_pct([frase], ["real"]), 0)

    @unittest.skipIf(numpy is None, "falta o numpy (pip install -r scripts/video/requirements.txt)")
    def test_com_numeros_do_numpy_o_veredito_e_bool_nativo(self):
        frase = [{k: (numpy.float64(v) if isinstance(v, float) else v) for k, v in w.items()} for w in FRASE]
        for w in frase:
            w.update({k: numpy.float64(v) for k, v in w.items() if k in FORTE})
        veredito = enfase.saiu_forte(frase, 2)
        self.assertIs(type(veredito), bool)
        self.assertIs(type(enfase.saiu_forte(frase, 0)), bool)

    def test_pouco_acima_nao_basta(self):
        frase = [dict(w) for w in FRASE]
        frase[2].update(tom_max_hz=124.0, energia_max_db=60.5, duracao_s=0.31)
        self.assertEqual(enfase.enfase_pct([frase], ["real"]), 0)

    def test_palavra_do_fim_que_desce_com_a_frase_sai_forte_se_passa_da_linha(self):
        descida = [p(f"w{i}", i * 0.4, tom_max_hz=200 - 15 * i) for i in range(8)]
        descida[6].update(tom_max_hz=200 - 15 * 6 + 25, energia_max_db=64.0)
        self.assertEqual(enfase.enfase_pct([descida], ["w6"]), 100)

    def test_palavra_do_fim_mais_baixa_que_o_resto_nao_sai_so_por_ser_longa(self):
        descida = [p(f"w{i}", i * 0.4, tom_max_hz=200 - 15 * i) for i in range(8)]
        descida[7].update(duracao_s=0.7, energia_max_db=64.0)
        self.assertEqual(enfase.enfase_pct([descida], ["w7"]), 0)

    def test_porcentagem_so_das_palavras_fortes_achadas(self):
        frase = [dict(w) for w in FRASE]
        frase[4].update(tom_max_hz=100.0)
        self.assertEqual(enfase.enfase_pct([frase], ["real", "today"]), 50)

    def test_palavra_forte_que_nao_foi_dita_nao_entra_na_conta(self):
        self.assertIsNone(enfase.enfase_pct([FRASE], ["never"]))

    def test_sem_medida_de_tom_nao_da_para_julgar(self):
        frase = [dict(w) for w in FRASE]
        frase[2]["tom_max_hz"] = None
        self.assertIsNone(enfase.enfase_pct([frase], ["real"]))

    def test_vizinhas_nao_atravessam_pausa_de_meio_segundo(self):
        antes = [p("a", 0), p("b", 0.4)]
        depois = [p("c", 3.0, tom_max_hz=200, energia_max_db=80, duracao_s=0.8), p("d", 3.4)]
        achadas = enfase.vizinhas(antes + depois, 2)
        self.assertEqual([w["palavra"] for w in achadas], ["d"])

    def test_palavra_sozinha_no_bloco_nao_tem_com_quem_comparar(self):
        sozinha = [p("a", 0), p("REAL", 5.0, tom_max_hz=300, energia_max_db=90, duracao_s=1.0), p("b", 10.0)]
        self.assertIsNone(enfase.enfase_pct([sozinha], ["real"]))

    def test_janela_de_duas_palavras_de_cada_lado(self):
        longa = [p(f"w{i}", i * 0.4) for i in range(9)]
        self.assertEqual(len(enfase.vizinhas(longa, 4)), 4)


if __name__ == "__main__":
    unittest.main()
