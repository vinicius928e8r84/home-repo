import contextlib
import io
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


class LerSessao(unittest.TestCase):
    def test_lista_com_tres_comentarios(self):
        pagina, achados = comentarios_lavish.ler_sessao(SESSAO)
        self.assertTrue(pagina.endswith("roteiro-teste.html"))
        self.assertEqual([a["uid"] for a in achados], ["1", "3", ""])
        self.assertEqual(achados[0]["text"], "Bridge: Let me show you that folder.")
        self.assertEqual(achados[1]["prompt"], "Troque 'words' por 'language'.")
        self.assertEqual({a["hora"] for a in achados}, {HORA})

    def test_tabela_com_virgula_e_aspas_dentro_do_texto(self):
        _, achados = comentarios_lavish.ler_sessao(SESSAO_EM_TABELA)
        self.assertEqual(achados[0]["prompt"], "Aqui eu mostro um exemplo, certo?")
        self.assertEqual(achados[0]["selector"], "main > li")
        self.assertEqual(achados[1]["tag"], "choice")
        self.assertEqual(achados[1]["text"], "ROTEIRO: ok")

    def test_varias_respostas_na_mesma_sessao_guardam_a_hora_de_cada_uma(self):
        outra = SESSAO_EM_TABELA.replace("2026-12-10T19:10:10+01:00", "2026-12-10T21:17:52+01:00")
        _, achados = comentarios_lavish.ler_sessao(SESSAO + outra)
        self.assertEqual(len(achados), 5)
        self.assertEqual(achados[-1]["hora"], "2026-12-10T21:17:52+01:00")

    def test_sessao_sem_comentario_reclama(self):
        with self.assertRaises(comentarios_lavish.ErroDeSessao):
            comentarios_lavish.ler_sessao(f"{HORA} rc=0\nsession:\n  status: ended\n")

    def test_texto_entre_aspas_que_nao_fecha_reclama(self):
        with self.assertRaises(comentarios_lavish.ErroDeSessao):
            comentarios_lavish.valor('"sem fim')


class Mutantes(unittest.TestCase):
    def test_mutante_sessao_com_tres_comentarios_gera_tres_candidatas_e_sem_fonte_reprova(self):
        itens = candidatas_de(SESSAO)
        self.assertEqual(len(itens), 3)
        self.assertEqual([i["id"] for i in itens], ["roteiro-teste-01", "roteiro-teste-02", "roteiro-teste-03"])
        self.assertEqual(itens[0]["fonte"], {"sessao": "roteiro-teste", "uid": "1", "hora": HORA})
        self.assertEqual(itens[2]["fonte"]["uid"], comentarios.MENSAGEM_LIVRE)
        self.assertEqual(itens[0]["texto"], "Não entendi a ponte da cena 2.")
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


class Registro(unittest.TestCase):
    def test_o_registro_do_repositorio_esta_valido(self):
        itens = comentarios.ler_registro(comentarios.CANDIDATAS)
        self.assertTrue(itens)
        self.assertEqual(comentarios.erros_do_registro(itens, comentarios.ids_das_regras()), [])

    def test_estado_etapa_e_regra_promovida_sao_conferidos(self):
        base = candidatas_de(SESSAO)[0]
        self.assertTrue(comentarios.erros_da_candidata({**base, "estado": "talvez"}, set()))
        self.assertTrue(comentarios.erros_da_candidata({**base, "etapa": "cozinha"}, set()))
        self.assertTrue(comentarios.erros_da_candidata({**base, "texto": " "}, set()))
        promovida = {**base, "estado": "promovida", "regra": "voz-do-vinicius"}
        self.assertTrue(comentarios.erros_da_candidata(promovida, set()))
        self.assertEqual(comentarios.erros_da_candidata(promovida, {"voz-do-vinicius"}), [])
        self.assertEqual(comentarios.erros_da_candidata({**base, "estado": "decisao-de-conteudo"}, set()), [])

    def test_id_repetido_reprova(self):
        base = candidatas_de(SESSAO)[0]
        self.assertEqual(comentarios.erros_do_registro([base, base], set()), [f"{base['id']}: id repetido"])


class Comando(unittest.TestCase):
    def test_grava_confere_e_nao_perde_a_promocao_ao_rodar_de_novo(self):
        with tempfile.TemporaryDirectory() as pasta:
            sessao = gravar_texto(pasta, "ponte-roteiro-teste.log", SESSAO)
            saida = os.path.join(pasta, "candidatas.json")
            codigo, texto, _ = rodar([sessao, "--saida", saida])
            self.assertEqual((codigo, "3 candidatas"in texto), (0, True))
            itens = comentarios.ler_registro(saida)
            itens[0]["estado"], itens[0]["nota"] = "decisao-de-conteudo", "vale só para este vídeo"
            comentarios.escrever(saida, itens)
            self.assertEqual(rodar([sessao, "--saida", saida])[0], 0)
            guardado = comentarios.ler_registro(saida)
            self.assertEqual((len(guardado), guardado[0]["estado"]), (3, "decisao-de-conteudo"))
            self.assertEqual(rodar([sessao, "--saida", saida, "--conferir"])[0], 0)
            self.assertEqual(rodar(["--validar", "--saida", saida])[0], 0)
            comentarios.escrever(saida, guardado[:2])
            codigo, _, erro = rodar([sessao, "--saida", saida, "--conferir"])
            self.assertEqual(codigo, 1)
            self.assertIn("roteiro-teste-03", erro)

    def test_sessao_que_nao_existe_ou_vazia_e_erro_de_uso(self):
        self.assertEqual(rodar([])[0], 2)
        with tempfile.TemporaryDirectory() as pasta:
            vazia = gravar_texto(pasta, "ponte-x.log", f"{HORA} rc=0\nsession:\n  status: ended\n")
            codigo, _, erro = rodar([vazia, "--saida", os.path.join(pasta, "c.json")])
            self.assertEqual(codigo, 2)
            self.assertIn("nenhum comentário", erro)


if __name__ == "__main__":
    unittest.main()
