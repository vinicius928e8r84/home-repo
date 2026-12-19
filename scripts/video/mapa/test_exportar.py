import base64
import importlib.util
import io
import tempfile
import unittest
from pathlib import Path

from scripts.video.mapa import desenho, exportar, fotos

TEM_PIL = importlib.util.find_spec("PIL") is not None

if TEM_PIL:
    from PIL import Image


def url(imagem):
    buffer = io.BytesIO()
    imagem.save(buffer, "PNG")
    return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


class Pagina:
    def __init__(self, imagem, largura=1920, altura=1080):
        self.imagem, self.tamanho, self.pedidos = imagem, (largura, altura), []

    def evaluate(self, codigo, argumento):
        self.pedidos.append((codigo, argumento))
        return [url(self.imagem), *self.tamanho]


@unittest.skipUnless(TEM_PIL, "precisa de pillow (use o venv do vídeo)")
class Export(unittest.TestCase):
    def test_o_transparente_sai_na_cor_do_fundo_do_estilo(self):
        vazio = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
        with tempfile.TemporaryDirectory() as pasta:
            exportar.exportar_passo(Pagina(vazio), 3, Path(pasta) / "03.png")
            saida = Image.open(Path(pasta) / "03.png")
        self.assertEqual(saida.size, (1920, 1080))
        self.assertEqual(saida.getpixel((1860, 1060)), tuple(desenho.estilo()["fundo"]["rgb"]))

    def test_a_tinta_opaca_fica_como_veio(self):
        imagem = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))
        imagem.putpixel((10, 20), (200, 100, 50, 255))
        with tempfile.TemporaryDirectory() as pasta:
            exportar.exportar_passo(Pagina(imagem), 1, Path(pasta) / "01.png")
            self.assertEqual(Image.open(Path(pasta) / "01.png").getpixel((10, 20)), (200, 100, 50))

    def test_pede_o_passo_e_o_quadro_inteiro_ao_tldraw(self):
        pagina = Pagina(Image.new("RGBA", (1920, 1080)))
        with tempfile.TemporaryDirectory() as pasta:
            exportar.exportar_passo(pagina, 7, Path(pasta) / "07.png")
        self.assertEqual(pagina.pedidos[0][1], [7, [1920, 1080]])

    def test_mutante_export_de_tamanho_errado_para(self):
        with tempfile.TemporaryDirectory() as pasta, self.assertRaisesRegex(ValueError, "1900x1000"):
            exportar.exportar_passo(Pagina(Image.new("RGBA", (1900, 1000)), 1900, 1000), 1, Path(pasta) / "x.png")


class PaginaDoTldraw(unittest.TestCase):
    def setUp(self):
        self.pagina = (fotos.TLDRAW / "pagina.jsx").read_text(encoding="utf-8")

    def test_a_foto_sai_do_export_do_tldraw_e_nao_da_tela(self):
        self.assertIn("toImageDataUrl", self.pagina)
        self.assertIn("window.exportar", self.pagina)
        self.assertIn("background: false", self.pagina)
        self.assertNotIn("screenshot", Path(fotos.__file__).read_text(encoding="utf-8"))

    def test_a_licenca_do_tldraw_fica_como_esta(self):
        for tocado in ("licenseKey", "hideWatermark", "tl-watermark", "display: none", "display:none"):
            self.assertNotIn(tocado, self.pagina)
        css = desenho.css_da_tela()
        self.assertNotIn("watermark", css)
        self.assertNotIn("license", css.lower())


if __name__ == "__main__":
    unittest.main()
