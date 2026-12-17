import unittest

from scripts.video import roteiro_termos
from scripts.video.roteiro_cenas import Cena, Ponto

DEF_CALLERS = "The callers are the files that use the module."
DEF_MODULE = "A module is anything with an interface and an implementation."


def cena(numero, *frases):
    return Cena(numero, "Cena", False, tuple(Ponto(f"c{numero}-p{n}", (f,)) for n, f in enumerate(frases, 1)))


def glossario(**extra):
    return [{"termo": "callers", "formas": ["caller"], "definicao": DEF_CALLERS, **extra}]


def sem_curso(cenas, entradas):
    return [a for a in roteiro_termos.conferir(cenas, entradas) if a.regra != "termo-fora-do-glossario"]


class TermoExplicadoAntes(unittest.TestCase):
    def test_definicao_antes_do_uso_passa(self):
        cenas = [cena(1, "Look here.", DEF_CALLERS), cena(2, "Each caller keeps going.")]
        self.assertEqual(sem_curso(cenas, glossario()), [])

    def test_mutante_mover_a_definicao_de_callers_para_depois_reprova_com_termo_e_cena(self):
        cenas = [cena(1, "Look here.", "The callers wait.", "Okay."), cena(2, DEF_CALLERS)]
        self.assertEqual(sem_curso([cena(1, DEF_CALLERS)], glossario()), [])
        self.assertEqual(sem_curso([cena(1, "The callers wait.")], glossario())[0].regra, "termo-sem-definicao")
        achado = sem_curso(cenas, glossario())[0]
        self.assertEqual((achado.onde, achado.regra), ("c1", "termo-antes-da-definicao"))
        self.assertIn("'callers'", achado.detalhe)
        self.assertIn("cena 1", achado.detalhe)
        self.assertIn("cena 2", achado.detalhe)
        self.caso_nome_do_curso_sem_glossario_reprova_e_a_excecao_vale_so_para_a_definicao_de_outro()
        self.caso_plural_e_ja_explicado()

    def caso_nome_do_curso_sem_glossario_reprova_e_a_excecao_vale_so_para_a_definicao_de_outro(self):
        for nome in ("popup", "panel", "book reader"):
            achados = roteiro_termos.conferir([cena(1, f"Look at the {nome}.")], [])
            self.assertEqual([(a.regra, a.onde) for a in achados], [("termo-fora-do-glossario", "c1")], nome)
            self.assertIn(f"'{nome}'", achados[0].detalhe)
        entradas = [{"termo": "module", "definicao": DEF_MODULE}, {"termo": "interface", "definicao": "The interface is what you must know."}]
        self.assertEqual(sem_curso([cena(1, DEF_MODULE, "The interface is what you must know.")], entradas), [])
        usado = [cena(1, "Look at the interface.", DEF_MODULE, "The interface is what you must know.")]
        self.assertEqual([a.regra for a in sem_curso(usado, entradas)], ["termo-antes-da-definicao"])

    def caso_plural_e_ja_explicado(self):
        antes = [cena(1, "Each caller keeps going.", DEF_CALLERS)]
        self.assertEqual([a.regra for a in sem_curso(antes, glossario())], ["termo-antes-da-definicao"])
        self.assertEqual(sem_curso(antes, glossario(ja_explicado=True)), [])
        self.assertEqual([a.regra for a in sem_curso(antes, glossario(ja_explicado=False))], ["termo-antes-da-definicao"])
        modulos = [cena(1, "The modules run.", DEF_MODULE)]
        self.assertEqual([a.regra for a in sem_curso(modulos, [{"termo": "module", "definicao": DEF_MODULE}])], ["termo-antes-da-definicao"])

    def test_a_propria_frase_da_definicao_conta_como_explicar_antes_do_uso(self):
        self.assertEqual(sem_curso([cena(1, DEF_CALLERS)], glossario()), [])

    def test_mutante_definicao_que_nao_esta_no_roteiro_reprova(self):
        achado = sem_curso([cena(1, "The callers wait.")], glossario())[0]
        self.assertEqual(achado.regra, "termo-sem-definicao")
        self.assertEqual(sem_curso([cena(1, "The callers wait.")], [{"termo": "callers"}])[0].regra, "termo-sem-definicao")

    def test_termo_citado_so_na_frase_que_define_outro_termo_do_glossario_nao_acusa(self):
        entradas = [{"termo": "module", "definicao": DEF_MODULE}, {"termo": "interface", "definicao": "The interface is everything you must know."}]
        cenas = [cena(1, DEF_MODULE, "The interface is everything you must know.")]
        self.assertEqual(sem_curso(cenas, entradas), [])
        usado_antes = [cena(1, "Look at the interface.", DEF_MODULE, "The interface is everything you must know.")]
        self.assertEqual([(a.regra, a.onde) for a in sem_curso(usado_antes, entradas)], [("termo-antes-da-definicao", "c1")])

    def test_termo_que_o_roteiro_nao_usa_nao_acusa(self):
        self.assertEqual(sem_curso([cena(1, "Nothing here.")], [{"termo": "callers", "definicao": DEF_CALLERS}]), [])

    def test_ja_explicado_em_trecho_anterior_do_video_passa(self):
        cenas = [cena(1, "The callers wait.")]
        self.assertEqual(sem_curso(cenas, glossario(ja_explicado=True)), [])
        self.assertEqual(sem_curso(cenas, glossario(ja_explicado=False))[0].regra, "termo-sem-definicao")

    def test_a_forma_casa_plural_e_nao_pedaco_de_palavra(self):
        self.assertTrue(roteiro_termos.contem("The modules run.", ["module"]))
        self.assertFalse(roteiro_termos.contem("The modular way.", ["module"]))
        self.assertTrue(roteiro_termos.contem("Run the deletion tests.", ["deletion test"]))
        self.assertFalse(roteiro_termos.contem("The deletion of a test.", ["deletion test"]))

    def test_nome_do_curso_fora_do_glossario_reprova_e_dentro_passa(self):
        cenas = [cena(1, "Look at the popup.")]
        achado = roteiro_termos.conferir(cenas, [])[0]
        self.assertEqual((achado.onde, achado.regra), ("c1", "termo-fora-do-glossario"))
        self.assertIn("'popup'", achado.detalhe)
        dentro = [{"termo": "popup", "formas": ["pop-up"], "definicao": "The popup is the small window."}]
        self.assertEqual(roteiro_termos.conferir([cena(1, "The popup is the small window.")], dentro), [])
        self.assertEqual([a.regra for a in roteiro_termos.conferir(cenas, dentro)], ["termo-sem-definicao"])

    def test_glossario_torto_e_recusado_com_o_formato(self):
        import json
        import os
        import tempfile
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "t.json")
            for torto in ([], {"termos": "x"}, {"termos": [{"definicao": "a"}]}):
                with open(caminho, "w", encoding="utf-8") as arquivo:
                    json.dump(torto, arquivo)
                with self.assertRaises(ValueError):
                    roteiro_termos.ler_glossario(caminho)
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump({"termos": [{"termo": "a"}]}, arquivo)
            self.assertEqual(roteiro_termos.ler_glossario(caminho), [{"termo": "a"}])


if __name__ == "__main__":
    unittest.main()
