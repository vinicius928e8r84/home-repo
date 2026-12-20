import json
import os
import tempfile
import unittest

from scripts.video import candidatas, candidatas_entrada, candidatas_texto

FRASES = [
    {"id": 1, "cena": 1, "titulo": "Abertura", "frase": "Everybody talks about software factories."},
    {"id": 2, "cena": 1, "titulo": "Prompt", "frase": "The prompt is not the factory, the repo is."},
    {"id": 3, "cena": 2, "titulo": "Freios", "frase": "Brakes keep the garbage out of the repository."},
]


def fala(texto, inicio, passo=0.3, certeza=0.9):
    return [
        {"inicio": inicio + i * passo, "fim": inicio + i * passo + 0.25, "palavra": palavra, "certeza": certeza}
        for i, palavra in enumerate(texto.split())
    ]


class Texto(unittest.TestCase):
    def test_contracoes_e_plural_viram_a_mesma_forma(self):
        self.assertEqual(candidatas_texto.formas_simples("It's the factories"), ["it", "is", "the", "factory"])
        self.assertEqual(candidatas_texto.formas_simples("I'm sure we can't"), ["i", "am", "sure", "we", "can", "not"])

    def test_palavra_parecida_do_roteiro_e_aceita(self):
        vocab = candidatas_texto.Vocabulario([f["frase"] for f in FRASES])
        self.assertEqual(vocab.parecida("repositoy"), "repository")
        self.assertEqual(vocab.parecida("banana"), "banana")

    def test_frase_fecha_quando_o_fim_foi_dito(self):
        previstas = ["the", "prompt", "is", "not", "the", "factory"]
        self.assertTrue(candidatas_texto.fecha_a_frase(previstas, ["not", "the", "factory"]))
        self.assertFalse(candidatas_texto.fecha_a_frase(previstas, ["the", "prompt", "is"]))

    def test_homofono_do_arquivo_de_termos_vale_pela_palavra_do_roteiro(self):
        vocab = candidatas_texto.Vocabulario(["I have Claude Code running in the repo."])
        self.assertEqual(vocab.formas_ditas(fala("I have cloud code running in the ripple", 0)), vocab.frases[0])

    def test_homofono_so_vale_quando_a_frase_tem_a_palavra(self):
        vocab = candidatas_texto.Vocabulario(["The sky is dark today."])
        self.assertEqual(vocab.parecida("cloud"), "cloud")

    def test_ultima_palavra_trocada_ainda_fecha_a_ideia(self):
        previstas = ["so", "i", "just", "cut", "to", "the", "answer"]
        self.assertTrue(candidatas_texto.fecha_a_frase(previstas, ["so", "i", "just", "cut", "to", "the", "end"]))
        self.assertFalse(candidatas_texto.fecha_a_frase(previstas, ["so", "i", "just", "cut"]))

    def test_frase_curta_nao_ganha_folga_no_fim(self):
        self.assertFalse(candidatas_texto.fecha_a_frase(["look", "at", "this"], ["look", "at"]))

    def test_cobertura_pesa_palavra_rara_mais_que_funcional(self):
        vocab = candidatas_texto.Vocabulario([f["frase"] for f in FRASES])
        previstas = vocab.frases[1]
        com_raras = candidatas_texto.cobertura(vocab, previstas, ["prompt", "factory"])
        com_funcionais = candidatas_texto.cobertura(vocab, previstas, ["the", "is", "not"])
        self.assertGreater(com_raras, com_funcionais)


class Estado(unittest.TestCase):
    def test_tentativa_incompleta_vai_para_ouvir_e_nunca_para_descartar(self):
        resultado = candidatas.encontrar(FRASES, fala("brakes keep the garbage out of the repository", 5) + fala("brakes keep the garbage out", 30))
        estados = {t["estado"] for c in resultado["cenas"] for t in c["tentativas"]}
        self.assertEqual(estados, {"boa", "ouvir"})


class Encontrar(unittest.TestCase):
    def palavras(self):
        return (
            fala("everybody talks about software factories", 1.0)
            + fala("the prompt is not the factory the repo is", 10.0)
            + fala("brakes keep", 20.0)
            + fala("brakes keep the garbage out of the repository", 25.0)
            + fala("the prompt is not the factory the repo is", 40.0)
        )

    def test_cada_frase_recebe_suas_tentativas_em_ordem_com_letras(self):
        resultado = candidatas.encontrar(FRASES, self.palavras(), "a.mp4", "p.json")
        por_id = {c["id"]: c["tentativas"] for c in resultado["cenas"]}
        self.assertEqual([len(por_id[i]) for i in (1, 2, 3)], [1, 2, 1])
        self.assertEqual([t["letra"] for t in por_id[2]], ["A", "B"])
        self.assertLess(por_id[2][0]["fim"], por_id[2][1]["inicio"])
        self.assertEqual(resultado["tentativas_total"], 4)
        self.assertEqual(resultado["frases_total"], 3)
        self.assertEqual(resultado["frases_sem_tentativa"], [])

    def test_recomeco_curto_fica_na_mesma_tentativa_que_a_frase_completa(self):
        resultado = candidatas.encontrar(FRASES, self.palavras(), None)
        freios = resultado["cenas"][2]["tentativas"]
        self.assertEqual(len(freios), 1)
        self.assertTrue(freios[0]["completa"])
        self.assertEqual(freios[0]["inicio"], 20.0)

    def test_tentativa_cortada_nao_conta_como_completa(self):
        palavras = fala("brakes keep the garbage", 5.0)
        resultado = candidatas.encontrar(FRASES, palavras, None)
        tentativa = resultado["cenas"][2]["tentativas"][0]
        self.assertFalse(tentativa["completa"])
        self.assertLess(tentativa["cobertura_pct"], 70)

    def test_frase_que_ninguem_disse_fica_sem_tentativa_e_aparece_no_resumo(self):
        resultado = candidatas.encontrar(FRASES, fala("everybody talks about software factories", 1.0), None)
        self.assertEqual(resultado["frases_sem_tentativa"], [2, 3])
        self.assertIn("sem tentativa achada no texto (2): 2, 3", candidatas.resumo(resultado))
        self.assertIn("3 frases, 1 tentativas", candidatas.resumo(resultado))

    def test_conversa_fora_do_roteiro_nao_vira_tentativa(self):
        palavras = fala("okay let me drink some water and check the light", 3.0)
        resultado = candidatas.encontrar(FRASES, palavras, None)
        self.assertEqual(resultado["tentativas_total"], 0)

    def test_sem_palavras_nao_quebra(self):
        self.assertEqual(candidatas.encontrar(FRASES, [], None)["tentativas_total"], 0)

    def test_resultado_e_igual_em_duas_rodadas(self):
        um = candidatas.encontrar(FRASES, self.palavras(), "a.mp4")["cenas"]
        dois = candidatas.encontrar(FRASES, self.palavras(), "a.mp4")["cenas"]
        self.assertEqual(um, dois)

    def test_escreve_json_legivel(self):
        resultado = candidatas.encontrar(FRASES, self.palavras(), "a.mp4")
        with tempfile.TemporaryDirectory() as pasta:
            destino = os.path.join(pasta, "fundo", "candidatas.json")
            candidatas.escrever(resultado, destino)
            with open(destino, encoding="utf-8") as arquivo:
                self.assertEqual(json.load(arquivo)["tentativas_total"], 4)


class Entrada(unittest.TestCase):
    def gravar(self, pasta, nome, dados):
        caminho = os.path.join(pasta, nome)
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo)
        return caminho

    def test_roteiro_de_cenas_numeradas(self):
        dados = {"cenas": {"2": {"nome": "B", "falas": [{"titulo": "x", "texto": "Two."}]}, "1": {"nome": "A", "falas": [{"titulo": "y", "texto": "One."}, {"titulo": "z", "texto": "Uno."}]}}}
        with tempfile.TemporaryDirectory() as pasta:
            frases = candidatas_entrada.ler_roteiro(self.gravar(pasta, "r.json", dados))
        self.assertEqual([(f["id"], f["cena"], f["frase"]) for f in frases], [(1, 1, "One."), (2, 1, "Uno."), (3, 2, "Two.")])

    def test_mapa_de_fala_com_modelo_e_ponte(self):
        dados = [{"cena": 3, "titulo": "T", "pontos": [{"modelo": ["Hello there."], "ponte": "And then."}]}]
        with tempfile.TemporaryDirectory() as pasta:
            frases = candidatas_entrada.ler_roteiro(self.gravar(pasta, "m.json", dados))
        self.assertEqual([f["frase"] for f in frases], ["Hello there.", "And then."])

    def test_roteiro_de_formato_estranho_diz_o_que_esperava(self):
        with tempfile.TemporaryDirectory() as pasta, self.assertRaisesRegex(ValueError, "o roteiro precisa ser"):
            candidatas_entrada.ler_roteiro(self.gravar(pasta, "r.json", {"outra": 1}))

    def test_json_quebrado_diz_o_arquivo(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "r.json")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                arquivo.write("{")
            with self.assertRaisesRegex(ValueError, "não consegui ler"):
                candidatas_entrada.ler_json(caminho)

    def test_palavras_da_transcricao_e_do_medir(self):
        simples = [{"s": 1.0, "e": 1.5, "w": "hi", "p": 0.8}]
        medida = {"arquivos": [{"palavras": [{"inicio": 1.0, "fim": 1.5, "palavra": "hi", "certeza": 0.8}]}]}
        with tempfile.TemporaryDirectory() as pasta:
            a = candidatas_entrada.ler_palavras(self.gravar(pasta, "a.json", simples))
            b = candidatas_entrada.ler_palavras(self.gravar(pasta, "b.json", medida))
        self.assertEqual(a, b)

    def test_resultado_do_medir_com_varias_gravacoes_e_recusado(self):
        with tempfile.TemporaryDirectory() as pasta, self.assertRaisesRegex(ValueError, "2 gravações"):
            candidatas_entrada.ler_palavras(self.gravar(pasta, "c.json", {"arquivos": [{}, {}]}))


if __name__ == "__main__":
    unittest.main()
