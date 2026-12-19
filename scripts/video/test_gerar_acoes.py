import os
import unittest

from scripts.video import gerar_acoes

try:
    from nltk.corpus import wordnet

    wordnet.ensure_loaded()
    TEM_WORDNET = True
except (ImportError, LookupError):
    TEM_WORDNET = False


class AsPartes(unittest.TestCase):
    def test_divide_em_tres_arquivos_em_ordem_e_com_quebra_no_fim(self):
        lista = [f"w{chr(97 + i)}" for i in range(7)]
        partes = gerar_acoes.partes(lista)
        self.assertEqual([p.split() for p in partes], [lista[0:3], lista[3:6], lista[6:7]])
        self.assertTrue(all(p.endswith("\n") for p in partes))

    def test_mutante_sem_ordenar_a_lista_o_arquivo_muda(self):
        self.assertNotEqual(gerar_acoes.partes(["b", "a", "c"]), gerar_acoes.partes(["a", "b", "c"]))


@unittest.skipUnless(TEM_WORDNET, "nltk com o corpus wordnet não está instalado")
class AListaCommitada(unittest.TestCase):
    def test_os_arquivos_commitados_sao_a_saida_do_gerador(self):
        for numero, esperado in enumerate(gerar_acoes.partes(gerar_acoes.palavras()), 1):
            with open(os.path.join(gerar_acoes.PASTA, f"substantivos-{numero}.txt"), encoding="utf-8", newline="") as arquivo:
                self.assertEqual(arquivo.read(), esperado, numero)


if __name__ == "__main__":
    unittest.main()
