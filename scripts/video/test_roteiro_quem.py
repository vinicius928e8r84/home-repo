import re
import unittest
from unittest import mock

from scripts.video import roteiro_cenas, roteiro_quem

LIMPAS = (
    "Then you saw me run the skill on my real repo.",
    "You've probably run it on your own codebase by now.",
    "Your agent deletes it, and then it deepens the module.",
    "So once the agent deletes or deepens them, your codebase gets smaller.",
    "You tell your agent to delete it.",
    "Ask your agent to refactor the module and test it.",
    "Even through a good interface, you can't test that from outside.",
    "Do you delete it or do you deepen it?",
    "Seen your own opportunities: what to delete, and what to deepen.",
    "You watch it fix the codebase.",
)
DEFEITUOSAS = (
    ("And then you delete it or you deepen it, and you test it at the interface.", "delete"),
    ("So now your codebase has fewer modules, and each one you deepened has one small interface.", "deepened"),
    ("You've probably refactored the codebase by now.", "refactored"),
    ("Then you'll rewrite the module.", "rewrite"),
    ("You ran the skill and deleted it.", "deleted"),
    ("You can just fix the code.", "fix"),
    ("You ran it, then tested the interface.", "tested"),
)


def cenas_de(*textos):
    return roteiro_cenas.do_roteiro({"cenas": {"1": {"nome": "Cena", "falas": [{"titulo": "t", "texto": " ".join(textos)}]}}})


def verbos_de(*textos):
    return [re.match(r"'.*? \.\.\. (\w+)'", a.detalhe).group(1) for a in roteiro_quem.quem_faz(cenas_de(*textos))]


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

    def test_so_o_trabalho_sobre_o_codigo_conta(self):
        self.assertEqual(roteiro_quem.quem_faz(cenas_de("You delete your browser history.", "You fix your coffee.")), [])

    def test_mutante_sem_a_lista_de_verbos_o_defeito_passa(self):
        with mock.patch.object(roteiro_quem, "RESTRITOS", frozenset()):
            self.assertEqual(verbos_de(DEFEITUOSAS[0][0]), [])

    def test_mutante_sem_a_negacao_a_frase_certa_reprova(self):
        with mock.patch.object(roteiro_quem, "MODIFICADORES", roteiro_quem.MODIFICADORES | roteiro_quem.NEGACOES), mock.patch.object(roteiro_quem, "NEGACOES", frozenset()):
            self.assertEqual(verbos_de("You can't test that from outside."), ["test"])

    def test_mutante_sem_o_sujeito_colado_o_agente_reprova(self):
        with mock.patch.object(roteiro_quem, "MODIFICADORES", roteiro_quem.MODIFICADORES | {"agent", "your", "tell"}):
            self.assertEqual(verbos_de("You tell your agent to delete it."), ["delete"])

    def test_mutante_sem_o_objeto_a_frase_sobre_outra_coisa_reprova(self):
        with mock.patch.object(roteiro_quem, "tem_objeto", return_value=True):
            self.assertEqual(verbos_de("You fix your coffee."), ["fix"])

    def test_pergunta_nao_conta(self):
        self.assertEqual(verbos_de("Do you delete it?"), [])
        with mock.patch.object(roteiro_quem, "frases_do_texto", side_effect=lambda t: (t.replace("?", "."),)):
            self.assertEqual(verbos_de("Do you delete it?"), ["delete"])

    def test_a_cena_12_antiga_reprova_nas_duas_frases_e_a_final_passa(self):
        pasta = "scripts/video/dados_de_teste/roteiro/"
        antiga = roteiro_quem.quem_faz(roteiro_cenas.ler(pasta + "cena-12-antes.json"))
        self.assertEqual([a.onde for a in antiga], ["c12-p1-f4", "c12-p2-f1"])
        self.assertEqual(roteiro_quem.quem_faz(roteiro_cenas.ler(pasta + "cena-12-final.json")), [])


if __name__ == "__main__":
    unittest.main()
