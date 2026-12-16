import copy
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from scripts.video import mapa_passos


def config_da_parte_2():
    with open(mapa_passos.PARTE_2, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def recorte_falso(comando, check):
    with open(comando[-1], "wb") as arquivo:
        arquivo.write(b"PNG-DE-MENTIRA")


class ConfigDaParte2(unittest.TestCase):
    def test_a_config_entregue_passa(self):
        self.assertEqual(mapa_passos.erros_da_config(config_da_parte_2()), [])

    def test_cobre_as_cenas_11_e_12_com_as_peças_na_ordem_da_fala(self):
        cenas = {c["cena"]: c for c in config_da_parte_2()["cenas"]}
        self.assertEqual(sorted(cenas), [11, 12])
        self.assertEqual([c["quadro"] for c in cenas.values()], [8, 9])
        self.assertEqual(cenas[11]["pecas"][0]["nome"], "Tests go through the interface")
        self.assertEqual(cenas[12]["pecas"][-1]["nome"], "The factory")

    def test_caixa_fora_do_quadro_reprova(self):
        config = config_da_parte_2()
        config["cenas"][0]["pecas"][0]["caixas"] = [[1900, 0, 100, 10]]
        erros = mapa_passos.erros_da_config(config)
        self.assertEqual(len(erros), 1)
        self.assertIn("fora do quadro 1920x1080", erros[0])

    def test_caixa_que_nao_tem_quatro_inteiros_reprova(self):
        config = config_da_parte_2()
        config["cenas"][1]["pecas"][0]["caixas"] = [[10, 10, 50.5, 20]]
        self.assertEqual(len(mapa_passos.erros_da_config(config)), 1)

    def test_cena_repetida_e_cena_sem_pecas_reprovam(self):
        config = config_da_parte_2()
        config["cenas"][1]["cena"] = 11
        config["cenas"][0]["pecas"] = []
        erros = mapa_passos.erros_da_config(config)
        self.assertIn("há cena repetida na config", erros)
        self.assertIn("cena 11: sem peças", erros)

    def test_peca_sem_caixa_reprova(self):
        config = config_da_parte_2()
        config["cenas"][0]["pecas"][0]["caixas"] = []
        self.assertEqual(len(mapa_passos.erros_da_config(config)), 1)


class Recorte(unittest.TestCase):
    def test_o_quadro_8_comeca_no_passo_certo_e_a_borda_vira_a_cor_do_fundo(self):
        comando = mapa_passos.comando_recorte("mapa.png", config_da_parte_2(), 8, "saida.png")
        filtro = comando[comando.index("-vf") + 1]
        self.assertIn("crop=1920:1080:16880:80", filtro)
        self.assertIn("drawbox=x=0:y=0:w=iw:h=ih:color=0x0c0c0c:t=2", filtro)
        self.assertEqual(comando[-1], "saida.png")

    def test_recortar_devolve_uma_imagem_embutida_por_cena(self):
        with tempfile.TemporaryDirectory() as pasta:
            imagens = mapa_passos.recortar("mapa.png", config_da_parte_2(), pasta, recorte_falso)
        self.assertEqual(sorted(imagens), [11, 12])
        self.assertTrue(imagens[11].startswith("data:image/png;base64,"))


class Pagina(unittest.TestCase):
    def pagina(self, config=None):
        config = config or config_da_parte_2()
        imagens = {11: "data:image/png;base64,AAAA", 12: "data:image/png;base64,BBBB"}
        return mapa_passos.montar_pagina(config, imagens)

    def test_nenhuma_marca_do_modelo_sobra(self):
        pagina = self.pagina()
        for marca in ("__FUNDO__", "__LARGURA__", "__ALTURA__", "__DADOS__"):
            self.assertNotIn(marca, pagina)

    def test_os_dados_embutidos_trazem_as_cenas_e_as_pecas(self):
        pagina = self.pagina()
        corpo = pagina.split('type="application/json">')[1].split("</script>")[0]
        dados = json.loads(corpo)
        self.assertEqual([c["cena"] for c in dados["cenas"]], [11, 12])
        self.assertEqual(len(dados["cenas"][0]["pecas"]), 8)
        self.assertEqual(dados["cenas"][1]["imagem"], "data:image/png;base64,BBBB")

    def test_nome_com_fecha_script_nao_quebra_a_pagina(self):
        config = copy.deepcopy(config_da_parte_2())
        config["cenas"][0]["nome"] = "</script><b>x"
        self.assertEqual(self.pagina(config).count("</script>"), 2)

    def test_o_fundo_da_pagina_e_um_so(self):
        pagina = self.pagina()
        self.assertIn("background: #0c0c0c", pagina)
        self.assertIn("transition: opacity 0.38s", pagina)

    def test_as_teclas_do_pedido_existem(self):
        pagina = self.pagina()
        for tecla in ("ArrowRight", "ArrowLeft", "ArrowDown", "ArrowUp", "PageDown", "PageUp"):
            self.assertIn(tecla, pagina)


class Comando(unittest.TestCase):
    def rodar(self, *argv):
        saida, erro = io.StringIO(), io.StringIO()
        with redirect_stdout(saida), redirect_stderr(erro):
            codigo = mapa_passos.main(list(argv))
        return codigo, saida.getvalue(), erro.getvalue()

    def test_mapa_que_nao_existe_e_recusado_com_o_motivo(self):
        codigo, _, erro = self.rodar("/nao/existe.png")
        self.assertEqual(codigo, 2)
        self.assertIn("o PNG do mapa não existe", erro)

    def test_config_reprovada_nao_gera_pagina(self):
        with tempfile.TemporaryDirectory() as pasta:
            config = config_da_parte_2()
            config["cenas"] = []
            caminho = os.path.join(pasta, "config.json")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump(config, arquivo)
            codigo, _, erro = self.rodar("mapa.png", "--config", caminho, "--saida", os.path.join(pasta, "x.html"))
            self.assertEqual(codigo, 2)
            self.assertIn("config reprovada", erro)
            self.assertFalse(os.path.exists(os.path.join(pasta, "x.html")))

    def test_gerar_escreve_a_pagina_no_destino(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = os.path.join(pasta, "mapa-passos.html")
            mapa_passos.gerar("mapa.png", config_da_parte_2(), destino, recorte_falso)
            with open(destino, encoding="utf-8") as arquivo:
                self.assertIn("Mapa em passos", arquivo.read())


if __name__ == "__main__":
    unittest.main()
