import re
import unittest
from unittest import mock

from scripts.video import roteiro_cenas, roteiro_quem, roteiro_sintaxe

PASTA = "scripts/video/dados_de_teste/roteiro/"

LIMPAS = (
    "Then you saw me try the recipe in my real kitchen.",
    "You've probably tried it in your own kitchen by now.",
    "Your agent deletes it, and then it deepens the module.",
    "So once the agent deletes or deepens them, your codebase gets smaller.",
    "You tell your agent to delete it.",
    "Ask your agent to refactor the module and test it.",
    "Even through a good window, you can't taste that from outside.",
    "Do you delete it or do you deepen it?",
    "Seen your own opportunities: what to delete, and what to deepen.",
    "You watch it fix the codebase.",
    "Imagine you delete it.",
    "Then your baker kneads it, and the oven bakes it.",
    "You trust the agent, and you care about the result.",
)
DEFEITUOSAS = (
    ("And then you delete it or you deepen it, and you test it at the interface.", "delete"),
    ("So now your codebase has fewer modules, and each one you deepened has one small interface.", "deepened"),
    ("You've probably refactored the codebase by now.", "refactored"),
    ("Then you'll rewrite the module.", "rewrite"),
    ("You ran the skill and deleted it.", "deleted"),
    ("You can just fix the code.", "fix"),
    ("Then you knead it and shape the dough.", "knead"),
    ("Every time you rewrite a module, the agent runs the tests.", "rewrite"),
)


def cenas_de(*textos):
    return roteiro_cenas.do_roteiro({"cenas": {"1": {"nome": "Cena", "falas": [{"titulo": "t", "texto": " ".join(textos)}]}}})


def verbos_de(*textos):
    return [re.match(r"'.*? \.\.\. (\w+)'", a.detalhe).group(1) for a in roteiro_quem.quem_faz(cenas_de(*textos))]


@unittest.skipUnless(roteiro_sintaxe.disponivel(), "sem spaCy: pip install -r scripts/video/requirements-montar.txt")
class SujeitoEVerbo(unittest.TestCase):
    def test_as_frases_certas_passam(self):
        for frase in LIMPAS:
            self.assertEqual(roteiro_quem.quem_faz(cenas_de(frase)), [], frase)

    def test_mutante_voce_faz_o_trabalho_reprova_e_diz_o_verbo(self):
        for frase, verbo in DEFEITUOSAS:
            self.assertEqual(verbos_de(frase), [verbo], frase)

    def test_a_frase_aponta_o_ponto_e_a_frase_exata(self):
        achados = roteiro_quem.quem_faz(cenas_de("Then you saw me run it.", "You delete it."))
        self.assertEqual([(a.onde, a.regra) for a in achados], [("c1-p1", "quem-faz")])
        self.assertIn("You delete it.", achados[0].detalhe)

    def test_mutante_sem_a_lista_de_quem_assiste_a_frase_certa_reprova(self):
        with mock.patch.object(roteiro_quem, "VERBOS_DE_QUEM_ASSISTE", frozenset()):
            self.assertEqual(verbos_de("You find the module."), ["find"])

    def test_mutante_sem_a_negacao_a_frase_certa_reprova(self):
        self.assertEqual(verbos_de("You can't test it from outside."), [])
        with mock.patch.object(roteiro_quem, "SUJEITOS", frozenset({"you"})), mock.patch.object(roteiro_quem, "e_hipotese", return_value=False):
            self.assertEqual(verbos_de("Imagine you delete it."), ["delete"])

    def test_mutante_com_o_agente_como_sujeito_a_frase_do_agente_reprova(self):
        self.assertEqual(verbos_de("Your agent deletes it, then the agent tests it."), [])
        with mock.patch.object(roteiro_quem, "SUJEITOS", frozenset({"you", "agent"})):
            self.assertEqual(verbos_de("The agent tests it."), ["tests"])

    def test_mutante_sem_o_objeto_a_frase_sem_codigo_passa(self):
        self.assertEqual(verbos_de("You delete."), [])

    def test_pergunta_nao_conta(self):
        self.assertEqual(verbos_de("Do you delete it?"), [])
        with mock.patch.object(roteiro_quem, "frases_do_texto", side_effect=lambda t: (t.replace("?", "."),)):
            self.assertEqual(verbos_de("Do you delete it?"), ["delete"])

    def test_a_cena_12_antiga_reprova_nas_duas_frases_e_a_final_passa(self):
        antiga = roteiro_quem.quem_faz(roteiro_cenas.ler(PASTA + "cena-12-antes.json"))
        self.assertEqual([a.onde for a in antiga], ["c12-p1-f4", "c12-p2-f1"])
        self.assertEqual(roteiro_quem.quem_faz(roteiro_cenas.ler(PASTA + "cena-12-final.json")), [])

    def test_o_roteiro_de_outro_tema_padaria_reprova_e_a_final_passa(self):
        self.assertEqual([a.onde for a in roteiro_quem.quem_faz(roteiro_cenas.ler(PASTA + "padaria-antes.json"))], ["c5-p1"])
        self.assertEqual(roteiro_quem.quem_faz(roteiro_cenas.ler(PASTA + "padaria-final.json")), [])


if __name__ == "__main__":
    unittest.main()
