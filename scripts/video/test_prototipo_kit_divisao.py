import unittest

from scripts.video.prototipo_kit import divisao, marcas, montar

LONGA = ["Here_on ~the *left", "~you ~can see", "~the *real f^olders, /", "~an(d) *down here", "_in ~the *t^erminal /", "I've go{t} *Claude Code r^unning. ↘ //"]


def palavras(linhas):
    return len(marcas.simples(linhas).split())


class Divisao(unittest.TestCase):
    def test_frase_curta_nao_e_cortada(self):
        self.assertEqual(divisao.cortes(["Ok^ay, so *now /", "we go. ↘ //"]), [])

    def test_frase_de_14_palavras_nao_e_cortada(self):
        linhas = ["one two three four five", "six seven eight nine ten", "eleven twelve thirteen fourteen"]
        self.assertEqual(divisao.cortes(linhas), [])

    def test_corta_na_pausa_e_cada_parte_tem_ate_14_palavras(self):
        partes = divisao.partes(LONGA)
        self.assertEqual(len(partes), 2)
        self.assertEqual(partes[0][-1], LONGA[2])
        self.assertTrue(all(palavras(p) <= 14 for p in partes))
        self.assertEqual([l for p in partes for l in p], LONGA)

    def test_sem_pausa_corta_antes_da_conjuncao(self):
        linhas = ["one two three four five", "six seven eight nine", "and ten eleven twelve", "thirteen fourteen fifteen"]
        self.assertEqual(divisao.cortes(linhas), [2])

    def test_frase_de_15_palavras_e_cortada(self):
        linhas = ["one two three four five", "six seven eight nine ten", "eleven twelve thirteen fourteen fifteen"]
        self.assertEqual(len(divisao.cortes(linhas)), 1)

    def test_prefere_menos_partes_a_corte_mais_barato(self):
        linhas = ["a b c d e f /", "g h i j k l", "m n o p q r /", "s t u v w x"]
        self.assertEqual(divisao.cortes(linhas), [2])

    def test_pausa_seguida_de_seta_conta_como_pausa(self):
        linhas = ["a b c d e f g", "h i j k l / ↗", "m n o p q r s"]
        self.assertEqual(divisao.cortes(linhas), [2])

    def test_nao_corta_numa_ligacao(self):
        linhas = ["one two three four five", "six seven eight nine ten", "eleven_in twelve", "_and thirteen fourteen"]
        self.assertNotIn(3, divisao.cortes(linhas))

    def test_frase_do_kit_leva_os_cortes(self):
        modelo = {"duracao": 10, "texto": marcas.simples(LONGA)}
        self.assertEqual(montar.frase_do_kit({"id": "x", "linhas": LONGA}, modelo)["cortes"], [3])

    def test_nas_cenas_9_a_12_toda_parte_tem_ate_14_palavras(self):
        achadas = divisao.listar()
        self.assertGreater(len(achadas), 10)
        self.assertTrue(all(len(p.split()) <= 14 for a in achadas for p in a["partes"]))


if __name__ == "__main__":
    unittest.main()


class LinhaSozinhaLonga(unittest.TestCase):
    def test_linha_com_mais_de_14_palavras_vira_um_pedaco_sem_quebrar(self):
        longa = " ".join(f"w{i}" for i in range(16))
        self.assertEqual(divisao.cortes([longa, "and more"]), [1])
        self.assertEqual(divisao.cortes([longa]), [])

