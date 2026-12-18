import contextlib
import io
import json
import os
import tempfile
import unittest

from scripts.video import alvos, fala_nativa

LIGA = "So look at this, and open it."
SEM_LIGACAO = "So you do see it, do you?"
CHEIA = "There is a file, so we go."
REDUZ = "And I want to improve it, you know."


def entrada(frase, **campos):
    return {"frase": frase, "forte": [], **campos}


def regras(*entradas):
    return [a.regra for a in fala_nativa.conferir(list(entradas))]


class Camada(unittest.TestCase):
    def test_ligacoes_do_texto(self):
        self.assertEqual(fala_nativa.camada(LIGA)["ligacoes"], [["look", "at"], ["and", "open"], ["open", "it"]])
        self.assertEqual(fala_nativa.camada(SEM_LIGACAO)["ligacoes"], [])

    def test_reducao_da_fala_corrida(self):
        self.assertEqual(fala_nativa.camada(REDUZ)["reducoes"], [{"escrita": "want to", "dita": "wanna"}])
        self.assertEqual(fala_nativa.camada("I want to be sure.")["reducoes"][0]["dita"], "wanna")
        self.assertEqual(fala_nativa.camada("We want the files.")["reducoes"], [])

    def test_contracao_que_o_dono_faz(self):
        self.assertEqual(fala_nativa.camada(CHEIA)["contracoes"], [{"cheia": "There is", "curta": "there's"}])
        self.assertEqual(fala_nativa.camada("There's a file.")["contracoes"], [])

    def test_propor_preenche_o_que_falta_e_respeita_o_que_ja_esta(self):
        saida = fala_nativa.propor([entrada(LIGA), entrada(LIGA, ligacoes=[["look", "at"]])])
        self.assertEqual(saida[0]["ligacoes"], [["look", "at"], ["and", "open"], ["open", "it"]])
        self.assertEqual(saida[1]["ligacoes"], [["look", "at"]])
        self.assertEqual(saida[0]["reducoes"], [])

    def test_o_gerador_de_alvos_propoe_a_mesma_camada(self):
        saida = alvos.propor([entrada(LIGA)])[0]
        self.assertEqual(saida["ligacoes"], fala_nativa.camada(LIGA)["ligacoes"])
        self.assertIn("reducoes", saida)


class Trava(unittest.TestCase):
    def test_mutante_tirar_as_ligacoes_de_look_at_reprova(self):
        self.assertEqual(regras(entrada(LIGA, ligacoes=[["look", "at"]])), [])
        self.assertEqual(regras(entrada(LIGA, ligacoes=[])), ["ligacao"])
        self.assertEqual(regras(entrada(LIGA)), ["ligacao"])

    def test_frase_sem_ligacao_possivel_passa_sem_marca(self):
        self.assertEqual(regras(entrada(SEM_LIGACAO)), [])

    def test_mutante_forma_cheia_onde_o_dono_contrai_reprova(self):
        achados = fala_nativa.conferir([entrada(CHEIA, ligacoes=[["is", "a"]])])
        self.assertEqual([a.regra for a in achados], ["ligacao"])
        self.assertIn("there's", achados[0].detalhe)
        self.assertEqual(fala_nativa.conferir([entrada("There's a file, so we go.", ligacoes=[["is", "a"]])]), [])


class Comando(unittest.TestCase):
    def rodar(self, *argumentos):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            codigo = fala_nativa.main(list(argumentos))
        return codigo, saida.getvalue()

    def test_sai_com_1_e_lista_a_frase_que_falta_e_com_0_quando_a_proposta_passa(self):
        with tempfile.TemporaryDirectory() as pasta:
            origem, proposta = os.path.join(pasta, "p.json"), os.path.join(pasta, "feita.json")
            with open(origem, "w", encoding="utf-8") as arquivo:
                json.dump([entrada(LIGA)], arquivo)
            codigo, texto = self.rodar(origem)
            self.assertEqual(codigo, 1)
            self.assertIn("ACUSAÇÕES: 1", texto)
            self.assertEqual(self.rodar(origem, "--propor", proposta)[0], 1)
            self.assertEqual(self.rodar(proposta)[0], 0)
            self.assertEqual(self.rodar(os.path.join(pasta, "nada.json"))[0], 2)


if __name__ == "__main__":
    unittest.main()
