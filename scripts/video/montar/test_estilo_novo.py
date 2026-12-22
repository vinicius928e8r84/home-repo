import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from scripts.video.conferir import etiqueta as conf_etiqueta, fala as conf_fala
from scripts.video.montar import ass, palavra, pular, rodape, rota, selo
from scripts.video.montar.legenda_largura import margens
from scripts.video.montar.padrao import carregar


def _parte(legenda_modo=None, etiqueta_modo=None):
    pd = carregar()
    if legenda_modo is not None:
        pd.legenda.modo = legenda_modo
    if etiqueta_modo is not None:
        pd.etiqueta.modo = etiqueta_modo
    return SimpleNamespace(
        pd=pd, cfg={}, trechos=[], fontes={},
        telas={"camera": {"legenda_x": 960}, "mapa": {"legenda_x": 800}},
        cenas={1: {"nome": "what it is"}, 2: {"nome": "what it isn't"}},
    )


class TesteEstiloNovo(unittest.TestCase):
    def test_padrao_inalterado(self):
        pd = carregar()
        self.assertEqual((pd.legenda.modo, pd.etiqueta.modo), ("caneta", "helium"))

    def test_palavra_respeita_caixa_e_destaque(self):
        P = _parte(legenda_modo="palavra")
        b = {"ini": 1.0, "fim": 2.6, "tela": "mapa", "puro": "when you decide",
             "marcas": [(1.03, "when", False), (1.30, "you", False), (1.55, "decide", True)]}
        ev = palavra.eventos(P, b, 800)
        falas = [e for e in ev if ",Fala800," in e]
        riscos = [e for e in ev if ",Sublinhado," in e]
        self.assertEqual((len(falas), len(riscos)), (3, 1))
        ml, mr = margens(P.pd, 800)
        self.assertIn(P.pd.legenda.cor_forte + "&", falas[2])
        self.assertIn("\\move(", falas[0])
        self.assertIn("\\fad(0,120)", falas[0])
        for linha in falas:
            x = int(linha.split("\\move(")[1].split(",")[0])
            self.assertTrue(ml <= x < P.pd.quadro.largura - mr)
        self.assertIn("\\t(0,250,\\clip(", riscos[0])

    def test_rota_oito_e_mais_capitulos(self):
        P = _parte(etiqueta_modo="rota")
        ev0 = rota.eventos(P, 10.0, ("01", "What it is"), (0, 8))
        ev1 = rota.eventos(P, 20.0, ("02", "What it isn't"), (1, 8))
        self.assertFalse(any("\\move(84," in e and ",146," in e for e in ev0))
        self.assertTrue(any("\\move(84,922,146,908)" in e for e in ev1))
        self.assertTrue(any("What it isn't" in e for e in ev1))
        self.assertTrue(any("\\an5\\pos(146,908)" in e and "}2" in e for e in ev1))
        ev_muitos = rota.eventos(P, 30.0, ("12", "Final"), (11, 12))
        self.assertTrue(any("\\an5\\pos(" in e and "}12" in e for e in ev_muitos))

    def test_sem_modo_novo_igual_a_hoje(self):
        P = _parte()
        self.assertFalse(any(e.startswith("Style: Sublinhado,") for e in ass._estilos(P)))
        b = {"ini": 1.0, "fim": 2.0, "tela": "camera", "puro": "hello world", "texto": "hello world",
             "marcas": [(1.03, "hello", False), (1.4, "world", False)]}
        ev = ass._falas(P, [b])
        self.assertTrue(all("\\u1" in e for e in ev))
        self.assertFalse(any("\\move(" in e for e in ev))
        self.assertTrue(any("CHAPTER" in e for e in rodape.etiquetas(P, {1: 0.0, 2: 10.0}, lambda _p, t: t)))

    def test_trocar_modo_nao_refaz_clipe(self):
        render = selo.renderizadores("filtro")
        self.assertNotIn("palavra", render)
        self.assertNotIn("rota", render)
        p = {"fonte": None, "cob": None, "mot": None}
        cmd = ["ffmpeg", "-i", "in.mp4", "out.mp4"]
        self.assertEqual(selo.selo(_parte(), p, cmd, "filtro"), selo.selo(_parte("palavra", "rota"), p, cmd, "filtro"))
        self.assertIn("ass", pular.ETAPAS["legendas"])

    def test_conferir_fala_e_etiqueta_modos_novos(self):
        P = _parte("palavra", "rota")
        nome, caixa, rgb, minimo, _ = conf_etiqueta._como_medir(P.pd.etiqueta)
        self.assertIn("rota", nome)
        self.assertEqual((caixa, rgb), ([70, 880, 500, 70], [77, 171, 247]))
        self.assertGreater(minimo, 0)
        b = {"ini": 1.0, "fim": 2.8, "tela": "camera", "puro": "take 2 now",
             "marcas": [(1.03, "take", False), (1.3, "2", True), (1.6, "now", False)]}
        with tempfile.TemporaryDirectory() as d:
            arq = Path(d) / "legendas.ass"
            arq.write_text("[Events]\n" + "\n".join(palavra.eventos(P, b, 960)) + "\n", encoding="utf-8")
            blocos, falta = conf_fala.falas_e_destaques(arq, P.pd.legenda.cor_forte)
            self.assertEqual((len(blocos), blocos[0]["puro"], falta), (1, "take 2 now", []))
            b_sem = {**b, "marcas": [(1.03, "take", False), (1.3, "2", False), (1.6, "now", False)]}
            arq.write_text("[Events]\n" + "\n".join(palavra.eventos(P, b_sem, 960)) + "\n", encoding="utf-8")
            self.assertEqual(len(conf_fala.falas_e_destaques(arq, P.pd.legenda.cor_forte)[1]), 1)


if __name__ == "__main__":
    unittest.main()
