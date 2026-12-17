import contextlib
import io
import json
import os
import tempfile
import unittest

from scripts.video import comentarios, comentarios_lavish
from scripts.video.laco_dados import HORA, SESSAO, SESSAO_EM_TABELA, gravar_texto


def candidatas_de(texto, caminho="ponte-roteiro-teste.log"):
    return comentarios.candidatas_da_sessao(texto, caminho, "roteiro")[1]


def rodar(argv):
    saida, erro = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(saida), contextlib.redirect_stderr(erro):
        codigo = comentarios.main(argv)
    return codigo, saida.getvalue(), erro.getvalue()


LISTA_SEGUIDA_DE_OUTRA = SESSAO + """other[1]:
  - uid: "9"
    prompt: estranho
"""
ASPAS_ESCAPADAS = f"""{HORA} rc=0
session:
  file: /x/Roteiro_Parte-2.HTML
prompts[1]{{uid,prompt,selector,tag,text}}:
  "1","Troque \\"words\\", e \\\\ pronto","main > li",li,"texto"
next_step: fim
"""


class Mutantes(unittest.TestCase):
    def confere_lista_com_tres_comentarios(self):
        pagina, achados = comentarios_lavish.ler_sessao(SESSAO)
        self.assertTrue(pagina.endswith("roteiro-teste.html"))
        self.assertEqual([a["uid"] for a in achados], ["1", "3", ""])
        self.assertEqual(achados[0]["text"], "Bridge: Let me show you that folder.")
        self.assertEqual(achados[1]["prompt"], "Troque 'words' por 'language'.")
        self.assertEqual({a["hora"] for a in achados}, {HORA})
        self.assertEqual([a["uid"] for a in comentarios_lavish.ler_sessao(LISTA_SEGUIDA_DE_OUTRA)[1]], ["1", "3", ""])

    def confere_tabela_com_virgula_e_aspas_dentro_do_texto(self):
        _, achados = comentarios_lavish.ler_sessao(SESSAO_EM_TABELA)
        self.assertEqual(achados[0]["prompt"], "Aqui eu mostro um exemplo, certo?")
        self.assertEqual(achados[0]["selector"], "main > li")
        self.assertEqual((achados[1]["tag"], achados[1]["text"]), ("choice", "ROTEIRO: ok"))
        pagina, escapadas = comentarios_lavish.ler_sessao(ASPAS_ESCAPADAS)
        self.assertEqual((escapadas[0]["prompt"], escapadas[0]["selector"], escapadas[0]["text"]), ('Troque "words", e \\ pronto', "main > li", "texto"))
        self.assertEqual(comentarios.nome_da_sessao(pagina, "x.log"), "roteiro-parte-2")

    def confere_varias_respostas_guardam_a_hora_de_cada_uma(self):
        outra = SESSAO_EM_TABELA.replace("2026-12-10T19:10:10+01:00", "2026-12-10T21:17:52+01:00")
        _, achados = comentarios_lavish.ler_sessao(SESSAO + outra)
        self.assertEqual(len(achados), 5)
        self.assertEqual(achados[-1]["hora"], "2026-12-10T21:17:52+01:00")
        sessao, itens = comentarios.candidatas_da_sessao(SESSAO + outra, "ponte-x.log", "roteiro")
        self.assertEqual(itens[-1]["fonte"]["hora"], "2026-12-10T21:17:52+01:00")
        self.assertEqual(sessao, "roteiro-teste")

    def confere_sessao_sem_comentario_e_aspas_abertas_reclamam(self):
        with self.assertRaises(comentarios_lavish.ErroDeSessao):
            comentarios_lavish.ler_sessao(f"{HORA} rc=0\nsession:\n  status: ended\n")
        with self.assertRaises(comentarios_lavish.ErroDeSessao):
            comentarios_lavish.valor('"sem fim')

    def confere_candidatas_da_sessao(self):
        itens = candidatas_de(SESSAO)
        self.assertEqual(len(itens), 3)
        self.assertEqual([i["id"] for i in itens], ["roteiro-teste-01", "roteiro-teste-02", "roteiro-teste-03"])
        self.assertEqual(itens[0]["fonte"], {"sessao": "roteiro-teste", "uid": "1", "hora": HORA})
        self.assertEqual(itens[2]["fonte"]["uid"], comentarios.MENSAGEM_LIVRE)
        self.assertEqual(itens[0]["texto"], "Não entendi a ponte da cena 2.")
        self.assertEqual(itens[0]["trecho"], "Bridge: Let me show you that folder.")
        self.assertEqual((itens[0]["etapa"], itens[0]["estado"]), ("roteiro", "candidata"))
        so_contexto = SESSAO.replace('prompt: novos', 'prompt: "\\n\\nContext data:\\n{}"')
        self.assertEqual(len(candidatas_de(so_contexto)), 2)
        longo = SESSAO.replace("prompt: novos", "prompt: " + "x" * 900).replace('text: Freeform message', "text: " + "y" * 300)
        self.assertEqual((len(candidatas_de(longo)[2]["texto"]), len(candidatas_de(longo)[2]["trecho"])), (800, 140))

    def confere_candidata_sem_fonte_reprova(self):
        itens = candidatas_de(SESSAO)
        self.assertEqual(comentarios.erros_do_registro(itens, set()), [])
        self.assertEqual(comentarios.comentarios_sem_candidata(itens, itens), [])
        for campo in ("sessao", "uid", "hora"):
            mutante = [{**itens[0], "fonte": {k: v for k, v in itens[0]["fonte"].items() if k != campo}}, *itens[1:]]
            self.assertTrue(comentarios.erros_do_registro(mutante, set()), campo)
            self.assertEqual(comentarios.comentarios_sem_candidata(mutante, itens), [itens[0]["id"]], campo)
        sem_fonte = [{k: v for k, v in itens[1].items() if k != "fonte"}, *itens[:1], *itens[2:]]
        self.assertIn("sem fonte", comentarios.erros_do_registro(sem_fonte, set())[0])
        self.assertEqual(comentarios.comentarios_sem_candidata(itens[:2], itens), [itens[2]["id"]])
        self.assertEqual(comentarios.comentarios_sem_candidata([], itens), [i["id"] for i in itens])

    def confere_estado_etapa_texto_regra_e_id(self):
        base = candidatas_de(SESSAO)[0]
        for ruim in ({"estado": "talvez"}, {"etapa": "cozinha"}, {"texto": " "}, {"texto": None}, {"id": "sem-numero"}):
            self.assertEqual(len(comentarios.erros_da_candidata({**base, **ruim}, set())), 1, ruim)
        promovida = {**base, "estado": "promovida", "regra": "voz-do-vinicius"}
        self.assertTrue(comentarios.erros_da_candidata(promovida, set()))
        self.assertEqual(comentarios.erros_da_candidata(promovida, {"voz-do-vinicius"}), [])
        self.assertEqual(comentarios.erros_da_candidata({**base, "estado": "decisao-de-conteudo"}, set()), [])
        self.assertEqual(comentarios.erros_do_registro([base, base], set()), [f"{base['id']}: id repetido"])

    def confere_juntar_guarda_o_que_o_chief_decidiu(self):
        novas = candidatas_de(SESSAO)
        decidida = {**novas[0], "estado": "promovida", "regra": "r", "nota": "n", "texto": "velho"}
        juntas = comentarios.juntar([decidida], novas)
        self.assertEqual((juntas[0]["estado"], juntas[0]["regra"], juntas[0]["nota"], juntas[0]["texto"]), ("promovida", "r", "n", novas[0]["texto"]))
        self.assertEqual([c["id"] for c in juntas], [c["id"] for c in novas])

    def confere_o_registro_se_divide_em_arquivos_pequenos(self):
        grande = [{"id": f"s-{n:02d}", "etapa": "roteiro", "estado": "candidata", "texto": "ã" * 800, "trecho": "ã" * 140, "fonte": {"sessao": "s", "uid": "1", "hora": HORA}} for n in range(1, 31)]
        with tempfile.TemporaryDirectory() as pasta:
            comentarios.escrever(pasta, grande)
            gravar_texto(pasta, "nota.txt", "não é json")
            nomes = sorted(os.listdir(pasta))
            self.assertEqual([n for n in nomes if n != "nota.txt"], ["s-1.json", "s-2.json", "s-3.json", "s-4.json"])
            self.assertTrue(all(os.path.getsize(os.path.join(pasta, n)) < 20000 for n in nomes))
            self.assertEqual(comentarios.ler_registro(pasta), grande)
        self.assertEqual(comentarios.ler_registro("/tmp/nao-existe-238"), [])

    def confere_o_comando(self):
        with tempfile.TemporaryDirectory() as pasta:
            sessao = gravar_texto(pasta, "ponte-roteiro-teste.log", SESSAO)
            saida = os.path.join(pasta, "candidatas")
            codigo, texto, _ = rodar([sessao, "--saida", saida])
            self.assertEqual((codigo, "3 candidatas" in texto), (0, True))
            itens = comentarios.ler_registro(saida)
            itens[0]["estado"], itens[0]["nota"] = "decisao-de-conteudo", "vale só para este vídeo"
            comentarios.escrever(saida, itens)
            self.assertEqual(rodar([sessao, "--saida", saida])[0], 0)
            guardado = comentarios.ler_registro(saida)
            self.assertEqual((len(guardado), guardado[0]["estado"]), (3, "decisao-de-conteudo"))
            self.assertEqual(rodar([sessao, "--saida", saida, "--conferir"])[0], 0)
            self.assertEqual(rodar(["--validar", "--saida", saida])[0], 0)
            comentarios.escrever(os.path.join(pasta, "menos"), guardado[:2])
            codigo, _, erro = rodar([sessao, "--saida", os.path.join(pasta, "menos"), "--conferir"])
            self.assertEqual(codigo, 1)
            self.assertIn("roteiro-teste-03", erro)
            ruim = [{**guardado[0], "estado": "talvez"}]
            comentarios.escrever(os.path.join(pasta, "ruim"), ruim)
            self.assertEqual(rodar(["--validar", "--saida", os.path.join(pasta, "ruim")])[0], 1)
            self.assertEqual(rodar([sessao, "--saida", os.path.join(pasta, "ruim")])[0], 1)
            self.assertEqual(len(comentarios.ler_registro(os.path.join(pasta, "ruim"))), 1)

    def confere_sessao_que_nao_existe_ou_vazia_e_erro_de_uso(self):
        self.assertEqual(rodar([])[0], 2)
        with tempfile.TemporaryDirectory() as pasta:
            vazia = gravar_texto(pasta, "ponte-x.log", f"{HORA} rc=0\nsession:\n  status: ended\n")
            codigo, _, erro = rodar([vazia, "--saida", os.path.join(pasta, "c")])
            self.assertEqual(codigo, 2)
            self.assertIn("nenhum comentário", erro)

    def test_mutante_sessao_com_tres_comentarios_gera_tres_candidatas_e_sem_fonte_reprova(self):
        self.confere_lista_com_tres_comentarios()
        self.confere_tabela_com_virgula_e_aspas_dentro_do_texto()
        self.confere_varias_respostas_guardam_a_hora_de_cada_uma()
        self.confere_sessao_sem_comentario_e_aspas_abertas_reclamam()
        self.confere_candidatas_da_sessao()
        self.confere_candidata_sem_fonte_reprova()
        self.confere_estado_etapa_texto_regra_e_id()
        self.confere_juntar_guarda_o_que_o_chief_decidiu()
        self.confere_o_registro_se_divide_em_arquivos_pequenos()
        self.confere_o_comando()
        self.confere_sessao_que_nao_existe_ou_vazia_e_erro_de_uso()
        self.assertEqual(comentarios.POR_ARQUIVO, 8)


class Registro(unittest.TestCase):
    def test_o_registro_do_repositorio_esta_valido_e_cada_arquivo_cabe_no_teto(self):
        itens = comentarios.ler_registro(comentarios.CANDIDATAS)
        self.assertTrue(itens)
        self.assertEqual(comentarios.erros_do_registro(itens, comentarios.ids_das_regras()), [])
        for nome in os.listdir(comentarios.CANDIDATAS):
            self.assertLess(os.path.getsize(os.path.join(comentarios.CANDIDATAS, nome)), 20000, nome)
            with open(os.path.join(comentarios.CANDIDATAS, nome), encoding="utf-8") as arquivo:
                for item in json.load(arquivo)["candidatas"]:
                    self.assertEqual(comentarios.arquivo_da_candidata(item), nome)


if __name__ == "__main__":
    unittest.main()
