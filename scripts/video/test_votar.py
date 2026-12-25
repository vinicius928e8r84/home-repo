import contextlib
import io
import os
import sys
import tempfile
import unittest
import urllib.request
from html.parser import HTMLParser
from unittest import mock

from scripts.video import votar, votar_mutantes, votar_navegador, votar_regras


class Atributos(HTMLParser):
    def __init__(self):
        super().__init__()
        self.contagem = {}
        self.itens = None

    def handle_starttag(self, tag, atributos):
        for nome, valor in atributos:
            if nome.startswith("data-voto-"):
                self.contagem[nome] = self.contagem.get(nome, 0) + 1
            if nome == votar_regras.ITENS:
                self.itens = valor


def contrato_de(texto):
    leitor = Atributos()
    leitor.feed(texto)
    return leitor


def resultado(problemas=(), escritas=()):
    return {"itens": 3, "votos": 3, "problemas": list(problemas), "escritas_barradas": list(escritas)}


class PaginasDeTeste(unittest.TestCase):
    def test_cada_pagina_segue_o_contrato(self):
        for nome, texto in votar_mutantes.FIXTURES.items():
            with self.subTest(nome=nome):
                leitor = contrato_de(texto)
                self.assertEqual(votar_regras.ler_itens(leitor.itens)[1], None)
                self.assertGreaterEqual(leitor.contagem[votar_regras.OPCAO], 2)
                self.assertEqual(leitor.contagem[votar_regras.RESUMO], 1)

    def test_cada_defeito_muda_a_pagina_e_so_o_comportamento(self):
        for nome, texto in votar_mutantes.FIXTURES.items():
            for rotulo, trocas in votar_mutantes.DEFEITOS[nome].items():
                with self.subTest(nome=nome, defeito=rotulo):
                    defeituosa = votar_mutantes.mutante(texto, trocas)
                    self.assertNotEqual(defeituosa, texto)
                    self.assertEqual(contrato_de(defeituosa).contagem, contrato_de(texto).contagem)

    def test_defeito_de_16_12_e_o_css_escondendo_e_o_codigo_sem_mostrar(self):
        texto = votar_mutantes.FIXTURES["quadro"]
        trocas = votar_mutantes.DEFEITOS["quadro"]["resumo escondido (16/12)"]
        defeituosa = votar_mutantes.mutante(texto, trocas)
        self.assertIn("#fim{display:none}", texto)
        self.assertIn("el('fim').style.display = 'block'", texto)
        self.assertIn("el('fim').style.display = ''", defeituosa)
        self.assertIn("#fim{display:none}", defeituosa)

    def test_defeito_que_nao_acha_o_trecho_reclama(self):
        with self.assertRaises(ValueError):
            votar_mutantes.mutante("<html></html>", (("nada", "x"),))

    def test_fixtures_cobrem_todos_os_defeitos(self):
        self.assertEqual(set(votar_mutantes.FIXTURES), set(votar_mutantes.DEFEITOS))
        self.assertEqual(len(votar_mutantes.FIXTURES), 5)
        self.assertEqual(sum(len(d) for d in votar_mutantes.DEFEITOS.values()), 18)


class Navegador(unittest.TestCase):
    def test_pasta_e_servida_em_http_local(self):
        with tempfile.TemporaryDirectory() as pasta:
            with open(os.path.join(pasta, "index.html"), "w", encoding="utf-8") as saida:
                saida.write("<p>oi</p>")
            with votar_navegador.endereco_da_pagina(pasta) as url:
                self.assertTrue(url.startswith("http://127.0.0.1:"))
                self.assertEqual(urllib.request.urlopen(url).read(), b"<p>oi</p>")

    def test_arquivo_html_e_servido_pela_pasta_dele(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = os.path.join(pasta, "pagina com espaço.html")
            with open(arquivo, "w", encoding="utf-8") as saida:
                saida.write("<p>ok</p>")
            with votar_navegador.endereco_da_pagina(arquivo) as url:
                self.assertEqual(urllib.request.urlopen(url).read(), b"<p>ok</p>")

    def test_url_passa_direto(self):
        with votar_navegador.endereco_da_pagina("https://exemplo.test/voto") as url:
            self.assertEqual(url, "https://exemplo.test/voto")

    def test_origem_que_nao_existe_ou_sem_index(self):
        with tempfile.TemporaryDirectory() as pasta:
            for origem in (os.path.join(pasta, "nada"), pasta):
                with self.subTest(origem=origem):
                    self.assertRaises(FileNotFoundError, votar_navegador.endereco_da_pagina(origem).__enter__)

    def test_so_o_servidor_da_propria_maquina_recebe_voto_de_verdade(self):
        permitida = votar_navegador.escrita_permitida
        self.assertTrue(permitida("http://127.0.0.1:4597/voto"))
        self.assertTrue(permitida("http://localhost:3000/"))
        self.assertFalse(permitida("https://contabo-vps.tailcc6c46.ts.net:8446/voto"))
        self.assertFalse(permitida("/tmp/protos-web/quadro-cena-r2"))

    def test_envio_e_barrado_e_leitura_passa(self):
        escritas = []
        for metodo in ("POST", "PUT", "DELETE", "PATCH"):
            rota = mock.Mock()
            rota.request.method, rota.request.url = metodo, "https://x.test/api/voto"
            votar_navegador.sem_escrita(rota, escritas)
            rota.fulfill.assert_called_once()
            rota.continue_.assert_not_called()
        rota = mock.Mock()
        rota.request.method = "GET"
        votar_navegador.sem_escrita(rota, escritas)
        rota.continue_.assert_called_once()
        self.assertEqual(len(escritas), 4)

    def abrir_no_celular(self, erro_depois_do_envio):
        rotas, ouvintes, navegador = [], {}, mock.MagicMock()
        contexto = navegador.new_context.return_value
        pagina = contexto.new_page.return_value
        contexto.route.side_effect = lambda padrao, funcao: rotas.append((padrao, funcao))
        pagina.on.side_effect = ouvintes.__setitem__
        pagina.locator.return_value.evaluate_all.return_value = [True]
        pagina.evaluate.return_value = {"largura": 390, "sobra": 0, "culpado": "", "cortado": ""}
        envio = mock.Mock()
        envio.request.method, envio.request.url = "POST", "https://x.test/api/voto"

        def abrir(*_, **__):
            passos = [lambda: rotas[0][1](envio), lambda: ouvintes["pageerror"]("x is undefined")]
            for passo in passos if erro_depois_do_envio else passos[::-1]:
                passo()

        pagina.goto.side_effect = abrir
        faltas = votar_navegador.no_celular(navegador, "https://x.test/", 1)
        self.assertEqual(rotas[0][0], "**/*")
        return envio, faltas

    def test_mutante_envio_tambem_e_barrado_no_celular(self):
        envio, _ = self.abrir_no_celular(True)
        envio.fulfill.assert_called_once()
        envio.continue_.assert_not_called()

    def test_erro_so_conta_se_nao_veio_depois_de_um_envio_barrado(self):
        self.assertEqual(self.abrir_no_celular(True)[1], [])
        self.assertIn("x is undefined", self.abrir_no_celular(False)[1][0])

    def test_mutante_celular_e_medido_antes_do_voto_que_fica_guardado(self):
        guardado = []

        def votar_de_verdade(_):
            guardado.append("voto")
            return {"problemas": ["do voto"]}

        with mock.patch.multiple(votar_navegador, abrir_playwright=mock.MagicMock(), achar_chromium=mock.Mock(), limitar_a_dois_nucleos=mock.Mock(),
                                 opcoes_ao_abrir=mock.Mock(return_value=2), no_celular=lambda *_: ["somem opções"] if guardado else []):
            feito = votar_navegador.com_pagina("http://127.0.0.1:1/voto", votar_de_verdade, barrar_escrita=False)
        self.assertEqual((guardado, feito["problemas"]), (["voto"], ["do voto"]))

    def test_chromium_mais_novo_e_o_escolhido(self):
        with tempfile.TemporaryDirectory() as casa:
            for revisao in ("1243", "1255", "999"):
                executavel = os.path.join(casa, ".cache", "ms-playwright", f"chromium-{revisao}", "chrome-linux64", "chrome")
                os.makedirs(os.path.dirname(executavel))
                open(executavel, "w", encoding="utf-8").close()
            with mock.patch.dict(os.environ, {"HOME": casa}), mock.patch.dict(os.environ, {"VOTAR_CHROMIUM": ""}):
                os.environ.pop("VOTAR_CHROMIUM")
                self.assertIn("chromium-1255", votar_navegador.achar_chromium())

    def test_sem_chromium_diz_onde_procurou(self):
        with tempfile.TemporaryDirectory() as casa, mock.patch.dict(os.environ, {"HOME": casa}):
            os.environ.pop("VOTAR_CHROMIUM", None)
            with self.assertRaisesRegex(votar_navegador.AmbienteSemNavegador, "VOTAR_CHROMIUM"):
                votar_navegador.achar_chromium()

    def test_sem_playwright_diz_como_instalar(self):
        with mock.patch.dict(sys.modules, {"playwright": None, "playwright.sync_api": None}):
            with self.assertRaisesRegex(votar_navegador.AmbienteSemNavegador, "pip install playwright"):
                votar_navegador.abrir_playwright()


class Comando(unittest.TestCase):
    def rodar(self, argv, **simulado):
        saida, erro = io.StringIO(), io.StringIO()
        with contextlib.ExitStack() as pilha:
            pilha.enter_context(mock.patch("os.nice"))
            pilha.enter_context(mock.patch.multiple(votar, verificar=simulado.get("verificar", mock.Mock())))
            pilha.enter_context(contextlib.redirect_stdout(saida))
            pilha.enter_context(contextlib.redirect_stderr(erro))
            codigo = votar.main(argv)
        return codigo, saida.getvalue(), erro.getvalue()

    def test_sem_pagina_e_sem_autoteste_e_erro_de_uso(self):
        codigo, _, erro = self.rodar([])
        self.assertEqual(codigo, 2)
        self.assertIn("diga a página", erro)

    def test_pagina_boa_sai_com_zero(self):
        codigo, saida, _ = self.rodar(["pagina"], verificar=lambda origem: resultado())
        self.assertEqual(codigo, 0)
        self.assertIn("aprovado", saida)

    def test_pagina_reprovada_sai_com_um_e_mostra_o_conserto(self):
        problema = votar_regras.reprovar("o resumo sumiu", "mostre o resumo")
        codigo, saida, _ = self.rodar(["a", "b"], verificar=lambda origem: resultado([problema] if origem == "b" else []))
        self.assertEqual(codigo, 1)
        self.assertIn("conserto: mostre o resumo", saida)
        self.assertIn("aprovado", saida)

    def test_envio_barrado_aparece_no_relatorio_com_a_dica(self):
        texto = votar.relatorio("x", resultado(["falhou"], ["POST https://x.test/api/voto"]))
        self.assertIn("1 envio(s) ao servidor barrados", texto)
        self.assertIn("cópia local", texto)

    def test_pagina_que_nao_existe_e_erro_de_uso(self):
        def falha(origem):
            raise FileNotFoundError("x não é URL, pasta nem arquivo")

        codigo, _, erro = self.rodar(["x"], verificar=falha)
        self.assertEqual(codigo, 2)
        self.assertIn("não é URL", erro)

    def test_autoteste_passa_quando_a_boa_passa_e_o_defeito_reprova(self):
        paginas = {}

        def navegador(arquivo, **_):
            with open(arquivo, encoding="utf-8") as pagina:
                paginas[os.path.basename(arquivo)] = pagina.read()
            return resultado(["reprovada"] if "-mutante" in arquivo else [])

        codigo, saida, _ = self.rodar(["--autoteste"], verificar=navegador)
        self.assertEqual(codigo, 0)
        for nome, texto in votar_mutantes.FIXTURES.items():
            self.assertEqual(paginas[f"{nome}.html"], texto)
            for indice, trocas in enumerate(votar_mutantes.DEFEITOS[nome].values()):
                self.assertEqual(paginas[f"{nome}-mutante{indice}.html"], votar_mutantes.mutante(texto, trocas))
        self.assertEqual(saida.count("ok "), 23)
        self.assertIn("autoteste: tudo certo", saida)

    def test_autoteste_reprova_se_o_defeito_passar(self):
        codigo, saida, _ = self.rodar(["--autoteste"], verificar=lambda arquivo, **_: resultado())
        self.assertEqual(codigo, 1)
        self.assertEqual(saida.count("ERRO"), 18)

    def test_autoteste_reprova_se_a_pagina_boa_reprovar(self):
        codigo, saida, _ = self.rodar(["--autoteste"], verificar=lambda arquivo, **_: resultado(["x"]))
        self.assertEqual(codigo, 1)
        self.assertEqual(saida.count("ERRO"), 5)

    def test_sem_navegador_e_erro_de_ambiente(self):
        def sem(origem):
            raise votar_navegador.AmbienteSemNavegador("falta o Chromium")

        codigo, _, erro = self.rodar(["--autoteste"], verificar=sem)
        self.assertEqual(codigo, 2)
        self.assertIn("falta o Chromium", erro)


if __name__ == "__main__":
    unittest.main()
