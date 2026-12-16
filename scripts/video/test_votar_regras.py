import json
import unittest

from scripts.video import votar_regras as regras
from scripts.video.votar_regras import AVANCAR, CONCLUIR, ErroDeClique

IDS = ["par-01", "par-02", "par-03"]


class PaginaFalsa:
    def __init__(self, **opcoes):
        self.ids = opcoes.pop("ids", IDS)
        self.bruto = opcoes.pop("bruto", json.dumps(self.ids))
        self.resumo_visivel = opcoes.pop("resumo_visivel", True)
        self.lista = opcoes.pop("lista", self.ids)
        self.avanca_sozinha = opcoes.pop("avanca_sozinha", True)
        self.faltas = opcoes
        self.atual = 0
        self.votos = []
        self.cliques = []
        self.concluida = False

    def itens_bruto(self):
        return self.bruto

    def contar(self, atributo):
        return 0 if atributo in self.faltas.get("sem", ()) else 1

    def opcoes_prontas(self):
        quebra = self.faltas.get("sem_opcao_no_item")
        if quebra is not None and self.atual == quebra:
            return 0
        return 3

    def votar(self, indice):
        if self.faltas.get("clique_falha"):
            raise ErroDeClique("o botão está coberto")
        self.votos.append(indice)
        if self.avanca_sozinha:
            self.atual += 1

    def clicar_se_pronto(self, atributo):
        self.cliques.append(atributo)
        if atributo == AVANCAR and not self.avanca_sozinha and self.atual < len(self.ids) - 1:
            self.atual += 1
            return True
        if atributo == CONCLUIR:
            self.concluida = True
        return atributo == CONCLUIR

    def resumo(self):
        return self.resumo_visivel, "\n".join(f"{i}: A" for i in self.lista)


class LerItens(unittest.TestCase):
    def test_lista_valida(self):
        self.assertEqual(regras.ler_itens('["a", "b"]'), (["a", "b"], None))

    def test_sem_o_atributo_diz_o_conserto(self):
        itens, erro = regras.ler_itens(None)
        self.assertEqual(itens, [])
        self.assertIn("data-voto-itens", erro)
        self.assertIn("conserto:", erro)
        self.assertIn("docs/pagina-de-voto.md", erro)

    def test_formatos_invalidos(self):
        for bruto in ("", "nao-json", "[]", '{"a": 1}', '["a", 2]', '["a", " "]', '["a", "a"]'):
            with self.subTest(bruto=bruto):
                self.assertTrue(regras.ler_itens(bruto)[1])


class ConferirResumo(unittest.TestCase):
    def test_invisivel_reprova_com_o_conserto_do_css_e_do_codigo(self):
        problemas = regras.conferir_resumo(False, "par-01\npar-02", IDS)
        self.assertEqual(len(problemas), 1)
        self.assertIn("não ficou visível", problemas[0])
        self.assertIn("CSS e código", problemas[0])

    def test_vazio_reprova(self):
        self.assertIn("vazio", regras.conferir_resumo(True, "  \n", IDS)[0])

    def test_item_faltando_aparece_pelo_nome(self):
        problema = regras.conferir_resumo(True, "par-01: A\npar-03: B", IDS)[0]
        self.assertIn("1 de 3", problema)
        self.assertIn("par-02", problema)

    def test_item_que_so_aparece_dentro_de_outro_nao_conta(self):
        self.assertEqual(regras.itens_que_faltam("c10: A\nc11: B", ["c1", "c10"]), ["c1"])
        self.assertEqual(regras.itens_que_faltam("en-hubble-04: A", ["en-hubble-0"]), ["en-hubble-0"])

    def test_item_com_espaco_e_acento(self):
        self.assertEqual(regras.itens_que_faltam("Último voto registrado: B.", ["Último voto registrado"]), [])

    def test_resumo_completo_passa(self):
        self.assertEqual(regras.conferir_resumo(True, "par-01: A\npar-02: sem voto\npar-03: B", IDS), [])


class Percorrer(unittest.TestCase):
    def test_pagina_boa_vota_em_cada_item_e_passa(self):
        pagina = PaginaFalsa()
        resultado = regras.percorrer(pagina)
        self.assertEqual(resultado, {"itens": 3, "votos": 3, "problemas": []})
        self.assertEqual(pagina.votos, [0, 1, 2])

    def test_o_defeito_de_16_12_reprova(self):
        resultado = regras.percorrer(PaginaFalsa(resumo_visivel=False))
        self.assertEqual(resultado["votos"], 3)
        self.assertIn("não ficou visível", resultado["problemas"][0])

    def test_resumo_sem_todos_os_itens_reprova(self):
        resultado = regras.percorrer(PaginaFalsa(lista=["par-01", "par-02"]))
        self.assertIn("par-03", resultado["problemas"][0])

    def test_avancar_e_concluir_sao_clicados_quando_existem(self):
        pagina = PaginaFalsa(avanca_sozinha=False)
        self.assertEqual(regras.percorrer(pagina)["problemas"], [])
        self.assertEqual(pagina.cliques, [AVANCAR, AVANCAR, AVANCAR, CONCLUIR])
        self.assertTrue(pagina.concluida)

    def test_a_opcao_votada_gira_entre_as_opcoes(self):
        pagina = PaginaFalsa(ids=["a", "b", "c", "d"])
        regras.percorrer(pagina)
        self.assertEqual(pagina.votos, [0, 1, 2, 0])

    def test_contrato_faltando_vem_inteiro_de_uma_vez(self):
        pagina = PaginaFalsa(bruto=None, sem=(regras.OPCAO, regras.RESUMO))
        resultado = regras.percorrer(pagina)
        self.assertEqual(resultado["votos"], 0)
        self.assertEqual(len(resultado["problemas"]), 3)
        textos = " ".join(resultado["problemas"])
        for atributo in (regras.ITENS, regras.OPCAO, regras.RESUMO):
            self.assertIn(atributo, textos)
        self.assertEqual(pagina.votos, [])

    def test_item_sem_opcao_visivel_para_no_item(self):
        pagina = PaginaFalsa(sem_opcao_no_item=1)
        resultado = regras.percorrer(pagina)
        self.assertEqual(resultado["votos"], 1)
        self.assertIn("no item 2", resultado["problemas"][0])

    def test_clique_que_falha_para_e_diz_o_motivo(self):
        resultado = regras.percorrer(PaginaFalsa(clique_falha=True))
        self.assertEqual(resultado["votos"], 0)
        self.assertIn("coberto", resultado["problemas"][0])


if __name__ == "__main__":
    unittest.main()
