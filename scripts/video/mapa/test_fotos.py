import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest import mock

from scripts.video.mapa import cena, desenho, exportar, fotos

QUADRO = {"largura": 1920, "altura": 1080}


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
            dados = fotos.fotografar(lambda: pagina, cena.CENAS / "parte-1-cena-2.json", Path(pasta))
            guardado = json.loads((Path(pasta) / "fotos" / "parte-1-cena-2" / "fotos.json").read_text(encoding="utf-8"))
            self.assertTrue((Path(pasta) / "fotos" / "parte-1-cena-2" / "parte-1-cena-2.tldr").exists())
        self.assertEqual(pagina.fotos, [f"{n:02d}.png" for n in range(10)])
        self.assertEqual([a[0] for c, a in pagina.pedidos if "exportar" in c], list(range(10)))
        self.assertTrue(pagina.fechada)
        self.assertEqual(dados, guardado)
        self.assertEqual((dados["chave"], dados["cenas"], dados["pecas"], len(dados["passos"])), ("parte-1-cena-2", [2], 9, 9))
        self.assertEqual(dados["passos"][0], {"na": "@fixo", "depois": 0.0, "vez": 1, "caixa": [86, 136, 1920, 434]})

    def test_abre_o_desenho_antes_de_mostrar_o_primeiro_passo(self):
        pagina = Pagina()
        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(exportar, "sobre_o_fundo", lambda i: mock.Mock(save=gravar_sem_pil)), \
                mock.patch.object(exportar, "decodificar", lambda u: None):
            fotos.fotografar(lambda: pagina, cena.CENAS / "parte-1-cena-1.json", Path(pasta))
        codigos = [c for c, _ in pagina.pedidos if c != "espera"]
        self.assertIn("abrir", codigos[0])
        self.assertIn("exportar", codigos[1])


class Medir(unittest.TestCase):
    def test_so_mede_o_texto_que_falta_e_guarda_em_ordem(self):
        with tempfile.TemporaryDirectory() as pasta:
            larguras = Path(pasta) / "larguras.json"
            conhecidos = set(cena.ler(cena.CENAS / "parte-1-cena-1.json").textos())
            falta = sorted(conhecidos)[0]
            larguras.write_text(json.dumps({"letra_px": 100, "larguras": {t: 50.0 for t in conhecidos - {falta}}}), encoding="utf-8")
            pagina = Pagina()
            with mock.patch.object(fotos, "LARGURAS", larguras):
                self.assertEqual(fotos.medir(pagina, [cena.CENAS / "parte-1-cena-1.json"]), 1)
                self.assertEqual(fotos.medir(pagina, [cena.CENAS / "parte-1-cena-1.json"]), 0)
            guardado = json.loads(larguras.read_text(encoding="utf-8"))
        self.assertEqual(pagina.pedidos[0][1], [[falta], 100])
        self.assertEqual(guardado["larguras"][falta], 123.4)
        self.assertEqual(list(guardado["larguras"]), sorted(guardado["larguras"]))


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
