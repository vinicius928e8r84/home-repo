import base64
import json
import time

from scripts.posts_x import revisar, saiu
from scripts.posts_x.test_mao import NaMao


class Revisar(NaMao):
    def setUp(self):
        super().setUp()
        self.imagem = revisar.guardar_imagem(self.pasta, b"\x89PNG dois")
        post = {"id": "hoje", "titulo": "Hoje", "estado": "para revisar", "versoes": [], "comentarios": [], "peca": None}
        post["opcoes"] = {"textos": [], "imagens": [self.imagem]}
        revisar.nova_versao(post, "First line\n\nSecond line", self.imagem, "")
        revisar.gravar(self.pasta, {"posts": [post, post | {"id": "depois"}]})

    def agir(self, acao, **corpo):
        codigo, resposta = self.pedir("/revisar/" + acao, {"id": "hoje", "versao": 1} | corpo)
        return codigo, json.loads(resposta)

    def hoje(self):
        return json.loads(self.pedir("/revisar/dados.json")[1])["posts"][0]

    def avisados(self, quantos):
        for _ in range(100):
            if len(self.avisos) >= quantos:
                break
            time.sleep(0.01)
        return len(self.avisos)

    def test_envio_repetido_nao_duplica(self):
        self.agir("comentar", alvo="post", comentario="once", uid="a")
        self.agir("comentar", alvo="post", comentario="once", uid="a")
        self.assertEqual(self.agir("salvar", texto="Other", uid="b"), (200, {"n": 2}))
        self.assertEqual(self.agir("salvar", texto="Other", uid="b"), (200, {"n": 2}))
        post = self.hoje()
        self.assertEqual((len(post["comentarios"]), len(post["versoes"])), (1, 2))

    def test_salvar_por_cima_de_versao_nova_so_quando_ele_manda_e_avisa(self):
        self.agir("salvar", texto="Second")
        self.assertEqual(self.agir("salvar", texto="Mine")[0], 409)
        self.assertEqual(self.agir("salvar", texto="Mine", mesmo_assim=True), (200, {"n": 3}))
        self.assertEqual(self.avisados(2), 2)

    def test_recusa_fica_registrada_sem_o_texto_dele(self):
        self.agir("salvar", versao=9, texto="private words")
        self.agir("erro", motivo="TypeError")
        linhas = (self.pasta / "revisar/registro.jsonl").read_text()
        self.assertIn("chegou uma vers", linhas)
        self.assertIn("TypeError", linhas)
        self.assertNotIn("private words", linhas)

    def test_barra_do_dono_entra_na_pagina_e_na_contagem(self):
        notas = self.pasta / "notas.jsonl"
        nota = {"tipo": "nota", "evento": "a", "texto": "x", "hora": "2026-01-01T10:00:00-03:00"}
        notas.write_text(json.dumps(nota | {"ponto": {"versao": "hoje@1"}}) + "\n")
        config = {"script": "https://barra.invalid/barra.js", "notas": str(notas)}
        (self.pasta / "barra.json").write_text(json.dumps(config))
        for caminho in ("/", "/revisar/"):
            self.assertIn(b'<script src="https://barra.invalid/barra.js" defer></script>', self.pedir(caminho)[1])
        self.assertEqual([c["comentario"] for c in self.hoje()["comentarios"]], ["x"])
        notas.write_text(notas.read_text() + json.dumps({"tipo": "apagar", "evento": "a"}) + "\n")
        self.assertEqual(self.hoje()["comentarios"], [])

    def test_cada_pedido_de_mudanca_fica_na_versao_e_avisa(self):
        self.assertEqual(self.agir("comentar", alvo="imagem", x=10, y=20, comentario="too busy")[0], 200)
        self.agir("comentar", alvo="post", comentario="again")
        post = self.hoje()
        self.assertEqual([c["versao"] for c in post["comentarios"]], [1, 1])
        self.assertEqual((post["estado"], self.avisados(2)), ("mudando", 2))

    def test_editar_cria_versao_e_a_antiga_fica(self):
        self.assertEqual(self.agir("salvar", texto="Other text"), (200, {"n": 2}))
        post = self.hoje()
        self.assertEqual([v["texto"] for v in post["versoes"]], ["First line\n\nSecond line", "Other text"])
        self.assertEqual(post["versoes"][-1]["mudou"], "você trocou: texto")
        self.assertEqual(self.agir("salvar", texto="Third")[0], 409)

    def test_colar_imagem_so_aceita_png(self):
        self.assertEqual(self.agir("salvar", imagem_nova=base64.b64encode(b"<svg>").decode())[0], 409)
        self.assertEqual(self.agir("salvar", imagem_nova=base64.b64encode(b"\x89PNG tres").decode())[0], 200)
        nome = self.hoje()["versoes"][-1]["imagem"]
        self.assertEqual(self.pedir("/revisar/img/" + nome)[1], b"\x89PNG tres")
        self.assertEqual(self.pedir("/revisar/img/../posts.json")[0], 404)

    def test_usar_este_leva_para_a_pagina_de_postar(self):
        self.assertEqual(self.agir("aprovar"), (200, {"na_fila": False}))
        self.assertEqual(self.post()["texto"], "First line\n\nSecond line")
        self.assertEqual(self.pedir("/imagem.png")[1], b"\x89PNG dois")
        self.assertEqual(self.hoje()["estado"], "aprovado")

    def test_mexer_depois_de_aprovar_trava_a_pagina_de_postar(self):
        self.agir("aprovar", versao=1)
        self.agir("comentar", versao=1, comentario="troca a primeira frase")
        self.assertEqual(json.loads(self.pedir("/post.json")[1]), {"segurado": True})

    def test_sem_imagem_vai_para_postar_so_com_o_texto(self):
        self.assertEqual(self.agir("salvar", imagem=""), (200, {"n": 2}))
        self.assertEqual(self.agir("aprovar", versao=2), (200, {"na_fila": False}))
        self.assertTrue(json.loads(self.pedir("/post.json")[1])["sem_imagem"])
        self.assertEqual(self.pedir("/imagem.png")[0], 404)

    def test_outro_post_nao_toma_o_lugar_do_que_ainda_nao_saiu(self):
        dados = revisar.ler(self.pasta)
        dados["posts"][1]["versoes"][0]["texto"] = "Another day"
        revisar.gravar(self.pasta, dados)
        self.agir("aprovar")
        self.assertEqual(self.agir("aprovar", id="depois"), (200, {"na_fila": True}))
        self.postei(self.post()["versao"])
        self.assertEqual(self.hoje()["estado"], "postado")
        self.agir("salvar", id="depois", texto="Next day")
        self.assertEqual(self.agir("aprovar", id="depois", versao=2), (200, {"na_fila": False}))

    def test_fio_vai_inteiro_para_postar_e_anota_os_dois(self):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["versoes"][0]["resposta"] = {"texto": "Old reply", "imagem": self.imagem}
        revisar.gravar(self.pasta, dados)
        self.assertEqual(self.agir("salvar", texto2="And the result"), (200, {"n": 2}))
        self.assertEqual(self.agir("aprovar", versao=2), (200, {"na_fila": False}))
        self.assertEqual(self.post()["resposta"], {"texto": "And the result", "sem_imagem": False})
        self.assertEqual(self.pedir("/imagem2.png")[1], b"\x89PNG dois")
        self.assertEqual(self.postei(self.post()["versao"]), 200)
        self.assertEqual([linha["chave"] for linha in saiu.ler(self.pasta)], ["first line second line", "and the result"])

    def test_resposta_grande_demais_nao_vai_para_postar(self):
        dados = revisar.ler(self.pasta)
        dados["posts"][0]["versoes"][0]["resposta"] = {"texto": "a " * 200, "imagem": ""}
        revisar.gravar(self.pasta, dados)
        self.assertEqual(self.agir("aprovar")[0], 409)

    def test_texto_grande_demais_nao_vai_para_postar(self):
        self.agir("salvar", texto="a " * 200)
        self.assertEqual(self.agir("aprovar", versao=2)[0], 409)
        self.assertEqual(self.post()["texto"], "I thought this was fake\n\nSo I tested it")


del NaMao

if __name__ == "__main__":
    import unittest

    unittest.main()
