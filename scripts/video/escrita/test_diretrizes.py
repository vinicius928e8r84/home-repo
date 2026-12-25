import unittest
from unittest import mock

from scripts.video import voz_regras
from scripts.video.escrita import conferencia, leitura, tabela

LONGO = "I baked a loaf last night and it came out flat because the oven was cold. So today I waited ten more minutes, and the same dough came out twice as tall as the first one did."
CASOS = {
    "paragrafo": ("post", (LONGO,), (LONGO.replace(". So", ".\n\nSo"), "I waited ten more minutes.")),
    "pergunta": ("post", ("Do you want better bread?", "Quer um pão melhor?"), ("You wait for the oven, right?", "Você espera o forno, né?", "Why does cold dough make better bread?", "Por que a massa fria faz um pão melhor?", "I baked a loaf.")),
    "adverbio": ("post", ("The oven heats quickly.", "It's a very hot oven.", "O forno esquenta rapidamente."), ("The oven heats in 5 minutes.", "I only bake for my family.", "Just open the oven.", "Ela plantou a semente.")),
    "imagine": ("post", ("Imagine you open the oven.", "Imagina que você abre o forno."), ("You open the oven and the bread is still flat.", "I took a picture of the oven.")),
    "sem-ponte": ("post", ("I baked a loaf.\n\nMy phone died.\n\nYou should buy lamps.",), ("I baked a loaf.\n\nSo the loaf came out flat.\n\nYou should wait before you bake it.", "I baked a loaf.\n\nMy phone died.")),
    "conversa": ("post", ("I baked a loaf.\n\nIt came out flat.\n\nSo I waited more.",), ("I baked a loaf.\n\nIt came out flat.\n\nSo you should wait more.", "I baked a loaf.")),
}


LIVRES = ("pergunta", "adverbio")


def avisos(texto, tipo, regras=None, todas=False):
    return [a.regra for a in conferencia.conferir(leitura.do_texto(texto, tipo=tipo), None, regras or tabela.do_tipo(tipo), todas).avisos]


class Diretrizes(unittest.TestCase):
    def test_o_exemplo_ruim_avisa_e_o_bom_passa(self):
        for regra, (tipo, ruins, bons) in CASOS.items():
            for texto in ruins:
                with self.subTest(regra, ruim=texto):
                    self.assertEqual(avisos(texto, tipo, todas=regra in LIVRES).count(regra), 1)
            for texto in bons:
                with self.subTest(regra, bom=texto):
                    self.assertNotIn(regra, avisos(texto, tipo, todas=regra in LIVRES))

    def test_mutante_sem_a_regra_o_exemplo_ruim_passa(self):
        for regra, (tipo, ruins, _bons) in CASOS.items():
            outras = tuple(r for r in tabela.do_tipo(tipo) if r.id != regra)
            for texto in ruins:
                with self.subTest(regra, ruim=texto):
                    self.assertNotIn(regra, avisos(texto, tipo, outras, regra in LIVRES))

    def test_mutante_limites_afrouxados_deixam_passar(self):
        for limite, regra in (("ESCRITA_LETRAS_POR_PARAGRAFO", "paragrafo"), ("ESCRITA_CONVERSA_A_PARTIR_DE", "conversa")):
            tipo, ruins, _bons = CASOS[regra]
            with self.subTest(regra), mock.patch.object(voz_regras, limite, 999):
                self.assertNotIn(regra, avisos(ruins[0], tipo))

    def test_muitas_frases_seguidas_sem_voce_avisam_no_comeco_do_trecho(self):
        texto = "You bake it.\n\n" + "\n\n".join(["The oven is hot."] * voz_regras.ESCRITA_SEGUIDAS_SEM_VOCE)
        achados = [a for a in conferencia.conferir(leitura.do_texto(texto, tipo="roteiro"), "en").avisos if a.regra == "conversa"]
        self.assertEqual([a.onde for a in achados], ["linha 3"])
        with mock.patch.object(voz_regras, "ESCRITA_SEGUIDAS_SEM_VOCE", 99):
            self.assertNotIn("conversa", avisos(texto, "roteiro"))

    def test_as_dez_diretrizes_tem_regra_na_tabela(self):
        self.assertLessEqual(set(range(2, 11)), {r.numero for r in tabela.REGRAS})

    def test_paragrafo_nao_vale_no_roteiro(self):
        self.assertNotIn("paragrafo", avisos(LONGO, "roteiro"))


if __name__ == "__main__":
    unittest.main()
