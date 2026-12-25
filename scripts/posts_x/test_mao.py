import http.client
import json
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from scripts.posts_x import mao, saiu

TEXTO = "I thought this was fake\n\nSo I tested it"


class Base(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona/posts"
        self.pasta.mkdir(parents=True, mode=0o700)
        (self.pasta / "i.png").write_bytes(b"\x89PNG um")
        self.mudar(TEXTO)
        self.avisos = []
        self.servidor = mao.servidor(self.pasta, 0, lambda m: not self.avisos.append(m))
        threading.Thread(target=self.servidor.serve_forever, args=(0.01,), daemon=True).start()
        self.addCleanup(self.servidor.server_close)
        self.addCleanup(self.servidor.shutdown)

    def mudar(self, frase, **campos):
        post = {"texto": frase, "imagem": "i.png", "aviso": "esperando sua escolha", "peca": None} | campos
        (self.pasta / mao.ARQUIVO).write_text(json.dumps(post), encoding="utf-8")

    def pedir(self, caminho, corpo=None, cabecalho=True):
        url = f"http://127.0.0.1:{self.servidor.server_port}{caminho}"
        pedido = urllib.request.Request(url, data=corpo and json.dumps(corpo).encode())
        if corpo and cabecalho:
            pedido.add_header(mao.CABECALHO, "1")
        try:
            with urllib.request.urlopen(pedido, timeout=5) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as erro:
            return erro.code, erro.read()

    def post(self):
        return json.loads(self.pedir("/post.json")[1])

    def postei(self, versao, **k):
        return self.pedir("/ja-postei", {"versao": versao}, **k)[0]

class NaMao(Base):

    def onde_vai(self, caminho, host):
        conexao = http.client.HTTPConnection("127.0.0.1", self.servidor.server_port, timeout=5)
        self.addCleanup(conexao.close)
        conexao.request("GET", caminho, headers={"Host": host})
        resposta = conexao.getresponse()
        return resposta.status, resposta.getheader("Location")

    def test_nenhuma_pagina_de_postar_a_mao_entra_num_quadro(self):
        for caminho in ("/", "/post.json", "/revisar/"):
            with urllib.request.urlopen(f"http://127.0.0.1:{self.servidor.server_port}{caminho}", timeout=5) as resposta:
                cabecalhos = resposta.headers
            self.assertEqual(cabecalhos["X-Frame-Options"], "DENY", caminho)
            self.assertEqual(cabecalhos["Content-Security-Policy"], "frame-ancestors 'none'", caminho)

    def test_endereco_antigo_na_rede_leva_ao_app_e_o_passo_a_mao_fica(self):
        app = (303, "https://maquina.cauda.ts.net:8491/app/")
        self.assertEqual(self.onde_vai("/", "maquina.cauda.ts.net:8490"), app)
        self.assertEqual(self.onde_vai("/revisar/", "maquina.cauda.ts.net:8490"), app)
        self.assertEqual(self.onde_vai("/?post=hoje", "maquina.cauda.ts.net:8490")[0], 200)
        self.assertEqual(self.onde_vai("/", "127.0.0.1")[0], 200)
        self.assertEqual(self.onde_vai("/", "mau.example:8490")[0], 200)

    def test_post_segurado_nao_mostra_texto_nem_aceita_ja_postei(self):
        versao = self.post()["versao"]
        arquivo = self.pasta / "na-mao.json"
        arquivo.write_text(json.dumps(json.loads(arquivo.read_text()) | {"segurado": True}))
        self.assertEqual(self.post(), {"segurado": True})
        self.assertEqual(self.pedir("/imagem.png")[0], 404)
        self.assertEqual(self.postei(versao), 409)

    def test_mostra_o_texto_a_imagem_e_o_aviso_do_arquivo(self):
        dados = self.post()
        self.assertEqual((dados["texto"], dados["aviso"], dados["postado"]), (TEXTO, "esperando sua escolha", False))
        self.assertEqual(self.pedir("/imagem.png")[1], b"\x89PNG um")
        self.assertIn(b"Copiar imagem e abrir o X", self.pedir("/")[1])
        self.assertEqual(self.pedir("/../na-mao.json")[0], 404)

    def test_ja_postei_anota_uma_vez_e_avisa(self):
        versao = self.post()["versao"]
        self.assertEqual((self.postei(versao), self.postei(versao)), (200, 409))
        [linha] = saiu.ler(self.pasta)
        self.assertEqual((linha["por"], linha["id"], linha["chave"]), ("mao", None, "i thought this was fake so i tested it"))
        self.assertEqual((len(self.avisos), self.post()["postado"]), (1, True))

    def test_trocado_depois_de_aberto_anota_o_que_ele_viu(self):
        versao = self.post()["versao"]
        self.mudar("Another text")
        self.post()
        self.assertEqual(self.postei(versao), 200)
        self.assertEqual([linha["chave"] for linha in saiu.ler(self.pasta)], ["i thought this was fake so i tested it"])
        self.assertFalse(self.post()["postado"])

    def test_imagem_de_versao_que_nao_e_a_atual_e_recusada(self):
        antiga = self.post()["versao"]
        self.assertEqual(self.pedir(f"/imagem.png?v={antiga}"), (200, b"\x89PNG um"))
        (self.pasta / "i.png").write_bytes(b"\x89PNG dois")
        codigo, corpo = self.pedir(f"/imagem.png?v={antiga}")
        self.assertEqual((codigo, json.loads(corpo)), (409, {"erro": "o post foi trocado. Recarregue a página"}))
        self.assertEqual(self.pedir(f"/imagem.png?v={self.post()['versao']}"), (200, b"\x89PNG dois"))

    def test_parecido_com_um_que_saiu_so_avisa_e_deixa_anotar(self):
        pares = [("New video is up https://youtu.be/a", "New video is up https://youtu.be/b", None)]
        pares += [("I tested claude.ai", "I tested cursor.com", None), ("Clip one", "Same clip, other words", "corte-2")]
        for antes, depois, peca in pares:
            with self.subTest(depois=depois):
                self.mudar(antes, peca=peca)
                self.assertEqual(self.postei(self.post()["versao"]), 200)
                self.mudar(depois, peca=peca)
                dados = self.post()
                self.assertEqual((dados["postado"], dados["parecido"]), (False, True))
                self.assertEqual((self.postei(dados["versao"]), self.postei(dados["versao"])), (200, 409))
                self.assertTrue(self.post()["postado"])
        self.assertEqual(len(saiu.ler(self.pasta)), 6)

    def test_o_mesmo_texto_com_outra_imagem_continua_anotado(self):
        self.assertFalse(self.post()["parecido"])
        self.postei(self.post()["versao"])
        (self.pasta / "i.png").write_bytes(b"\x89PNG dois")
        self.mudar(TEXTO + "\n")
        dados = self.post()
        self.assertEqual((dados["postado"], self.postei(dados["versao"])), (True, 409))

    def test_versao_que_a_pagina_nunca_mostrou_nao_anota(self):
        self.assertEqual(self.postei("000000000000"), 409)
        self.assertEqual((saiu.ler(self.pasta), self.avisos), ([], []))

    def test_pedido_de_outro_site_sem_o_cabecalho_e_recusado(self):
        self.assertEqual(self.postei(self.post()["versao"], cabecalho=False), 403)
        self.assertEqual(saiu.ler(self.pasta), [])

    def test_o_link_vem_do_coletor_quando_ele_traz_o_post(self):
        self.postei(self.post()["versao"])
        quando = saiu.ler(self.pasta)[0]["quando"]
        brutos = self.pasta.parent / "bruto"
        brutos.mkdir()
        itens = [{"tipo": "resposta", "id": "x:1", "texto": TEXTO, "data": quando}, {"tipo": "post", "id": "x:2", "texto": TEXTO, "data": "2000-01-01T00:00:00.000Z"}]
        itens.append({"tipo": "post", "id": "x:3", "texto": TEXTO + " https://t.co/abc", "data": quando})
        linhas = "".join(json.dumps(i | {"fonte": "x"}) + "\n" for i in itens)
        (brutos / "x.jsonl").write_text(linhas + '{"cortada', encoding="utf-8")
        self.assertEqual((mao.completar_links(self.pasta), mao.completar_links(self.pasta)), (1, 0))
        [linha] = saiu.ler(self.pasta)
        self.assertEqual((linha["id"], linha["link"]), ("3", "https://x.com/i/web/status/3"))


if __name__ == "__main__":
    unittest.main()
