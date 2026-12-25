import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from scripts import pessoal
from scripts.video.mapa import desenho, exportar, fotos

QUADRO = {"largura": 1920, "altura": 1080}
PASSOS = desenho.AQUI / "exemplos" / "padaria-passos.json"


class Pagina:
    def __init__(self):
        self.pedidos, self.fotos, self.fechada = [], [], False

    def evaluate(self, codigo, argumento=None):
        self.pedidos.append((codigo, argumento))
        if "medir" in codigo:
            return [[texto, 123.44] for texto in argumento[0]]
        if "exportar" in codigo:
            self.fotos.append(f"{argumento[0]:02d}.png")
            return ["data:image/png;base64,", 1920, 1080]
        if "limites" in codigo:
            return [[100, 200, 300, 400], [250, 150, 1915, 420]]
        return None

    def wait_for_timeout(self, ms):
        self.pedidos.append(("espera", ms))

    def close(self):
        self.fechada = True


def gravar_sem_pil(caminho):
    caminho.write_bytes(b"png")


class Envelope(unittest.TestCase):
    def test_junta_as_caixas_com_folga(self):
        self.assertEqual(fotos.envelope([[100, 200, 300, 400], [250, 150, 500, 420]], QUADRO), [86, 136, 514, 434])

    def test_a_folga_nao_sai_do_quadro(self):
        self.assertEqual(fotos.envelope([[3, 5, 1915, 1078]], QUADRO), [0, 0, 1920, 1080])


class Fotografar(unittest.TestCase):
    def test_uma_foto_por_passo_mais_a_vazia_numa_pagina_so_da_cena(self):
        pagina = Pagina()
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(exportar, "sobre_o_fundo", lambda i: mock.Mock(save=gravar_sem_pil)), \
                mock.patch.object(exportar, "decodificar", lambda u: None):
            dados = fotos.fotografar(lambda: pagina, PASSOS, Path(pasta))
            guardado = json.loads((Path(pasta) / "fotos" / "padaria-passos" / "fotos.json").read_text(encoding="utf-8"))
            self.assertTrue((Path(pasta) / "fotos" / "padaria-passos" / "padaria-passos.tldr").exists())
        self.assertEqual(pagina.fotos, [f"{n:02d}.png" for n in range(10)])
        self.assertEqual([a[0] for c, a in pagina.pedidos if "exportar" in c], list(range(10)))
        self.assertTrue(pagina.fechada)
        self.assertEqual(dados, guardado)
        self.assertEqual((dados["chave"], dados["cenas"], dados["pecas"], len(dados["passos"])), ("padaria-passos", [2], 9, 9))
        self.assertEqual(dados["passos"][0], {"na": "@fixo", "depois": 0.0, "vez": 1, "caixa": [86, 136, 1920, 434]})

    def test_abre_o_desenho_antes_de_mostrar_o_primeiro_passo(self):
        pagina = Pagina()
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(exportar, "sobre_o_fundo", lambda i: mock.Mock(save=gravar_sem_pil)), \
                mock.patch.object(exportar, "decodificar", lambda u: None):
            fotos.fotografar(lambda: pagina, PASSOS, Path(pasta))
        codigos = [c for c, _ in pagina.pedidos if c != "espera"]
        self.assertIn("abrir", codigos[0])
        self.assertIn("exportar", codigos[1])


SEM_MEDIDA = "A label nobody has measured."


class Medir(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        dados = json.loads(PASSOS.read_text(encoding="utf-8"))
        dados["passos"][-1]["pecas"].append({"tipo": "texto", "xy": [10, 10], "texto": SEM_MEDIDA})
        self.cena = Path(temporaria.name) / "cena.json"
        self.cena.write_text(json.dumps(dados), encoding="utf-8")

    def test_so_mede_o_texto_que_falta_e_guarda_em_ordem_na_pasta_pessoal(self):
        do_core = (desenho.AQUI / "larguras.json").read_bytes()
        with tempfile.TemporaryDirectory() as pasta, mock.patch.dict(os.environ, {"HOME_PESSOAL": pasta}):
            larguras = Path(pasta) / desenho.LARGURAS_DA_SERIE
            larguras.parent.mkdir(parents=True)
            larguras.write_text(json.dumps({"letra_px": 24, "larguras": {"Zebra": 50.0}}), encoding="utf-8")
            pagina = Pagina()
            self.assertEqual(fotos.medir(pagina, [self.cena]), 1)
            self.assertEqual(fotos.medir(pagina, [self.cena]), 0)
            guardado = json.loads(larguras.read_text(encoding="utf-8"))
        self.assertEqual(pagina.pedidos[0][1], [[SEM_MEDIDA], 24])
        self.assertEqual(guardado["larguras"][SEM_MEDIDA], 123.4)
        self.assertEqual(list(guardado["larguras"]), sorted(guardado["larguras"]))
        self.assertEqual((desenho.AQUI / "larguras.json").read_bytes(), do_core)

    def test_sem_a_pasta_pessoal_a_medida_nova_falha_e_nao_vai_para_o_core(self):
        do_core = (desenho.AQUI / "larguras.json").read_bytes()
        with mock.patch.dict(os.environ, {"HOME_PESSOAL": "/nao/existe"}), self.assertRaisesRegex(pessoal.Falta, "falta o arquivo pessoal"):
            fotos.medir(Pagina(), [self.cena])
        self.assertEqual((desenho.AQUI / "larguras.json").read_bytes(), do_core)

    def test_sem_a_pasta_o_comando_para_em_uma_linha_antes_de_empacotar(self):
        dito = io.StringIO()
        with mock.patch.dict(os.environ, {"HOME_PESSOAL": "/nao/existe"}), mock.patch.object(fotos, "rodar") as rodar, redirect_stderr(dito):
            self.assertEqual(fotos.main(["trabalho", str(self.cena)]), 2)
        rodar.assert_not_called()
        self.assertEqual(len(dito.getvalue().splitlines()), 1)


class Pacote(unittest.TestCase):
    def test_a_pagina_do_tldraw_mantem_a_marca_dagua(self):
        pagina = (fotos.TLDRAW / "pagina.jsx").read_text(encoding="utf-8")
        self.assertIn("hideUi", pagina)
        self.assertNotIn("isFocusMode", pagina)
        self.assertNotIn("licenseKey", pagina)

    def test_as_versoes_dos_pacotes_sao_fixas(self):
        pacotes = json.loads((fotos.TLDRAW / "package.json").read_text(encoding="utf-8"))["dependencies"]
        self.assertEqual(pacotes["tldraw"], "5.7.0")
        self.assertTrue(all(versao[0].isdigit() for versao in pacotes.values()))

    def test_o_fundo_da_pagina_vem_do_estilo(self):
        self.assertIn("rgb", desenho.css_da_tela())


class Comando(unittest.TestCase):
    def test_sem_cena_mostra_o_uso(self):
        erros = io.StringIO()
        with redirect_stderr(erros):
            self.assertEqual(fotos.main(["trabalho"]), 2)
        self.assertIn(fotos.USO, erros.getvalue())


if __name__ == "__main__":
    unittest.main()
