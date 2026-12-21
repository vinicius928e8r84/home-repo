import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy

FUNDO = [12, 12, 12]


def _pd():
    from scripts.video.montar import padrao
    return padrao.carregar()


def _mapa(alto=300, largo=400):
    import numpy as np
    return np.full((alto, largo, 3), 12, dtype=np.uint8)


def _por_cursor(img, x, y, forma):
    for j, linha in enumerate(forma):
        for i, c in enumerate(linha):
            if c == "#":
                img[y + j, x + i] = 255
    return img


def _disco(img, centro, raio, cor):
    import numpy as np
    ys, xs = np.ogrid[:img.shape[0], :img.shape[1]]
    img[(ys - centro[1]) ** 2 + (xs - centro[0]) ** 2 <= raio ** 2] = cor
    return img


@exige_numpy
class FundoUnico(unittest.TestCase):
    def test_mutante_o_que_esta_perto_do_fundo_vira_o_fundo_exato(self):
        import numpy as np
        from scripts.video.montar.fundo import no_fundo
        a = np.array([[[11, 11, 11], [16, 16, 17], [10, 12, 18], [19, 12, 12], [200, 10, 10]]], dtype=np.uint8)
        self.assertEqual(no_fundo(a, FUNDO, 6).tolist(), [[FUNDO, FUNDO, FUNDO, [19, 12, 12], [200, 10, 10]]])
        self.assertEqual(a[0, 0].tolist(), [11, 11, 11])

    def test_imagem_com_alfa_guarda_o_alfa(self):
        from PIL import Image
        from scripts.video.montar.fundo import imagem_no_fundo
        im = imagem_no_fundo(Image.new("RGBA", (2, 2), (16, 16, 17, 90)), FUNDO, 6)
        self.assertEqual((im.mode, im.getpixel((0, 0))), ("RGBA", (12, 12, 12, 90)))
        self.assertEqual(imagem_no_fundo(Image.new("L", (2, 2), 14), FUNDO, 6).getpixel((1, 1)), (12, 12, 12))

    def test_mutante_a_cor_vai_e_volta_pela_conversao_declarada(self):
        from scripts.video.montar import imagem
        pd = _pd()
        with mock.patch.object(imagem.subprocess, "Popen") as popen:
            imagem.abrir_rgb(pd, "/x/a.mp4", 2.5, 7)
        cmd = popen.call_args.args[0]
        self.assertIn("in_color_matrix=bt709:in_range=tv:out_range=pc", cmd[cmd.index("-vf") + 1])
        self.assertTrue(cmd[cmd.index("-vf") + 1].endswith(imagem.EM_RGB))
        self.assertEqual((cmd[cmd.index("-ss") + 1], cmd[cmd.index("-frames:v") + 1]), ("2.500000", "7"))
        self.assertIn("out_color_matrix=bt709:out_range=tv", imagem.DE_RGB)

    def test_mutante_o_mapa_em_tela_cheia_sai_no_mesmo_fundo(self):
        import tempfile
        from pathlib import Path
        from PIL import Image
        from scripts.video.montar.cobertura import MARGEM, _mapa_com_margem
        with tempfile.TemporaryDirectory() as d:
            im = Image.new("RGB", (60, 40), (16, 16, 17))
            im.paste((200, 10, 10), (10, 10, 20, 20))
            im.paste((90, 90, 90), (40, 0, 60, 10))
            im.save(Path(d) / "mapa.png")
            c = {"imagem": str(Path(d) / "mapa.png"), "fundo": FUNDO, "pintar": [[40, 0, 60, 10]]}
            pronto = _mapa_com_margem(c, 6)
        cores = [pronto.getpixel((MARGEM + x, MARGEM + y)) for x, y in ((2, 2), (15, 15), (50, 5))]
        self.assertEqual(cores, [(12, 12, 12), (200, 10, 10), (12, 12, 12)])
        self.assertEqual(pronto.getpixel((3, 3)), (12, 12, 12))


@exige_numpy
class CursorDoMouse(unittest.TestCase):
    def test_mutante_o_cursor_e_achado_pela_forma_e_um_bloco_branco_nao_e_cursor(self):
        from scripts.video.montar.cursor import achar_cursor
        cur = _pd().mapa.cursor
        img = _por_cursor(_mapa(), 120, 80, cur.forma)
        img[200:230, 300:330] = 255
        img[20:24, 20:24] = 255
        self.assertEqual(achar_cursor(img, cur), [[120, 80, 134, 100]])
        self.assertEqual(achar_cursor(_mapa(), cur), [])
        self.assertEqual(achar_cursor(_mapa(10, 10), cur), [])

    def test_mutante_o_cursor_sai_e_fica_o_fundo(self):
        from scripts.video.montar.cursor import tirar_cursor
        cur = _pd().mapa.cursor
        img = _por_cursor(_mapa(), 120, 80, cur.forma)
        img[250, 50] = [90, 90, 90]
        limpa, caixas = tirar_cursor(img, FUNDO, cur)
        self.assertEqual(caixas, [[120, 80, 134, 100]])
        self.assertEqual(int((limpa != 12).any(axis=2).sum()), 1)
        self.assertGreater(int((img == 255).sum()), 0)
        mesma, nada = tirar_cursor(_mapa(), FUNDO, cur)
        self.assertEqual(nada, [])


@exige_numpy
class PlacaDoMapa(unittest.TestCase):
    def test_mutante_a_placa_e_o_que_fica_parado_no_trecho(self):
        from scripts.video.montar.placa import mediana
        quadros = []
        for i in range(5):
            q = _mapa()
            q[100:140, 100:140] = [200, 60, 60]
            quadros.append(_disco(q, (200 + 30 * i, 220), 12, [230, 230, 230]))
        pl = mediana(quadros)
        self.assertEqual(pl[120, 120].tolist(), [200, 60, 60])
        self.assertEqual(int((pl[200:240] != 12).sum()), 0)

    def test_mutante_a_placa_limpa_nao_tem_cursor_nem_o_que_a_lista_manda_pintar(self):
        from scripts.video.montar.placa import limpar
        pd = _pd()
        pl = _por_cursor(_mapa(), 120, 80, pd.mapa.cursor.forma)
        pl[0:30, 300:400] = [78, 78, 78]
        pl[150:160, 150:160] = [11, 13, 12]
        pl[200:210, 200:210] = [174, 62, 201]
        limpa, cursores = limpar(pl, pd, [[300, 0, 400, 30]])
        self.assertEqual(cursores, [[120, 80, 134, 100]])
        self.assertEqual(int((limpa != 12).any(axis=2).sum()), 100)
        self.assertEqual(limpa[205, 205].tolist(), [174, 62, 201])


@exige_numpy
class RecorteDoDono(unittest.TestCase):
    def _cena(self):
        pd = _pd()
        pd.quadro.largura, pd.quadro.altura = 400, 300
        pd.mapa.alcance = [200, 150]
        placa = _mapa()
        quadro = placa.copy()
        quadro[220:300, 270:400] = [150, 120, 100]
        _disco(quadro, (190, 240), 30, [150, 120, 100])
        quadro[60:84, 110:134] = [150, 120, 100]
        return pd, placa, quadro, [250, 200, 400, 300]

    def test_mutante_morfologia_do_opencv_igual_a_do_scipy_ate_na_borda_do_quadro(self):
        import numpy as np
        from scipy import ndimage
        from scripts.video.montar import dono
        m = np.random.default_rng(3).random((60, 80)) > 0.45
        self.assertTrue((dono._abrir(m, 2) == ndimage.binary_opening(m, iterations=2)).all())
        self.assertTrue((dono._dilatar(m, 3) == ndimage.binary_dilation(m, iterations=3)).all())
        for z in (0, -1):
            self.assertTrue((dono._abrir(m, z) == ndimage.binary_opening(m, iterations=z)).all())
            self.assertTrue((dono._dilatar(m, z) == ndimage.binary_dilation(m, iterations=z)).all())
        n, rot, areas = dono._rotular(m)
        velho, n_velho = ndimage.label(m)
        self.assertEqual(n, n_velho)
        self.assertEqual(sorted(areas[1:]), sorted(np.bincount(velho.ravel())[1:]))

    def test_mutante_colar_o_dono_na_roi_da_o_mesmo_que_o_paste_do_pil_mesmo_saindo_do_quadro(self):
        import numpy as np
        from PIL import Image
        from scripts.video.montar.compor import _colar_dono
        r = np.random.default_rng(5)
        base = r.integers(0, 256, (50, 70, 3), dtype=np.uint8)
        rec = Image.fromarray(r.integers(0, 256, (30, 40, 3), dtype=np.uint8))
        masc = Image.fromarray(r.integers(0, 256, (30, 40), dtype=np.uint8))
        for onde in ((10, 8), (-15, -9), (45, 30)):
            esperado = Image.fromarray(base).copy()
            esperado.paste(rec, onde, masc)
            arr = base.copy()
            _colar_dono(arr, rec, masc, onde)
            self.assertTrue((arr == np.asarray(esperado)).all(), onde)

    def test_mutante_a_mao_fora_da_caixa_entra_no_recorte_com_a_forma_dela(self):
        import numpy as np
        from scripts.video.montar.dono import Dono
        pd, placa, quadro, caixa = self._cena()
        im, masc, onde = Dono(pd, (placa, caixa), 1.0).camada(quadro)
        self.assertEqual((onde, im.size), ((50, 50), (350, 250)))
        m = np.asarray(masc)
        self.assertEqual(int(m[190, 140]), 255)
        self.assertEqual(int(m[200, 250]), 255)
        self.assertEqual(int(m[156, 206]), 255)
        self.assertEqual(int(m[190 - 28, 140 - 28]), 0)
        self.assertEqual(int(m[140, 140]), 0)
        self.assertEqual(int(m[:60, :120].max()), 0)

    def test_mutante_o_cursor_que_passa_pelo_recorte_nao_vai_com_o_dono(self):
        import numpy as np
        from scripts.video.montar.dono import Dono
        pd, placa, quadro, caixa = self._cena()
        _por_cursor(quadro, 213, 210, pd.mapa.cursor.forma)
        self.assertEqual(int(quadro.max()), 255)
        im, _, _ = Dono(pd, (placa, caixa), 1.0).camada(quadro)
        self.assertEqual(int(np.asarray(im).max()), 150)
        self.assertEqual(int(quadro.max()), 255)

    def test_mutante_dois_cursores_no_quadro_seguinte_saem_os_dois(self):
        import numpy as np
        from scripts.video.montar.dono import Dono
        pd, placa, quadro, caixa = self._cena()
        d = Dono(pd, (placa, caixa), 1.0)
        _por_cursor(quadro, 213, 210, pd.mapa.cursor.forma)
        d.camada(quadro)
        _por_cursor(quadro, 330, 280, pd.mapa.cursor.forma)
        im, _, _ = d.camada(quadro)
        self.assertEqual(int(np.asarray(im).max()), 150)

    def test_mutante_com_zoom_o_dono_cresce_preso_ao_canto_de_baixo(self):
        import numpy as np
        from PIL import Image
        from scripts.video.montar.dono import Dono
        from scripts.video.montar.geo import destino
        pd, placa, quadro, caixa = self._cena()
        d = Dono(pd, (placa, caixa), 1.12)
        im, masc, onde = d.camada(quadro)
        X0, _, X1, Y1 = destino(caixa, 1.12, 400)
        escala = (X1 - X0) / 150
        inteiro, canto = (round(350 * escala), round(250 * escala)), (round(X0 - 200 * escala), round(Y1 - 250 * escala))
        self.assertEqual(masc.size, im.size)
        self.assertEqual(im.size, inteiro)
        self.assertEqual(onde, canto)
        rx0, ry0, rx1, ry1 = d.r
        antigo = Image.fromarray(quadro[ry0:ry1, rx0:rx1]).resize(inteiro, Image.LANCZOS)
        self.assertEqual(np.asarray(im).tolist(), np.asarray(antigo).tolist())
        self.assertGreater(escala, 1.0)


@exige_numpy
class MapaProntoDaCena(unittest.TestCase):
    MAPA = {"arquivo": "mapa.mp4", "velocidade": 1.09, "ancoras": [[100.0, 102.0, 0.0], [110.0, 113.27, 1.8349], [200.0, 201.0, 4.8349]]}

    def test_mutante_a_hora_do_clipe_vem_da_ancora_do_original(self):
        from scripts.video.montar.mapa_pronto import hora_no_clipe
        self.assertAlmostEqual(hora_no_clipe(self.MAPA, 100.0), 0.0)
        self.assertAlmostEqual(hora_no_clipe(self.MAPA, 101.09), 1.0)
        self.assertAlmostEqual(hora_no_clipe(self.MAPA, 111.09), 2.8349)
        self.assertAlmostEqual(hora_no_clipe(self.MAPA, 104.0), 2.0 / 1.09)
        self.assertAlmostEqual(hora_no_clipe(self.MAPA, 108.5), 1.8349)
        self.assertAlmostEqual(hora_no_clipe(self.MAPA, 300.0), 4.8349 + 1.0 / 1.09)
        self.assertAlmostEqual(hora_no_clipe(self.MAPA, 50.0), 0.0)

    def test_ancora_com_velocidade_propria_vale_so_para_ela(self):
        from scripts.video.montar.mapa_pronto import hora_no_clipe
        mapa = {"arquivo": "m.mp4", "velocidade": 1.0, "ancoras": [[100.0, 104.0, 10.0, 1.25], [200.0, 202.0, 20.0]]}
        self.assertAlmostEqual(hora_no_clipe(mapa, 102.5), 12.0)
        self.assertAlmostEqual(hora_no_clipe(mapa, 201.0), 21.0)

    def _pronto(self, quadros):
        import numpy as np
        from scripts.video.montar import mapa_pronto
        fila = [np.full((2, 2, 3), i, dtype=np.uint8) for i in range(quadros)]
        aberturas = []

        def abrir(pd, arq, desde, quantos=None):
            aberturas.append(desde)
            return iter(fila[int(round(desde * 30 + 0.25)):])

        P = SimpleNamespace(pd=_pd(), raiz=None)
        arq = mock.Mock(exists=lambda: True)
        arq.name = "mapa.mp4"
        caminhos = mock.patch.object(mapa_pronto, "caminho_de", return_value=arq)
        with caminhos, mock.patch.object(mapa_pronto, "quantos_quadros", return_value=quadros):
            pronto = mapa_pronto.MapaPronto(P, {**self.MAPA, "velocidade": 1.0})
        ligas = [mock.patch.object(mapa_pronto, "abrir_rgb", side_effect=abrir), mock.patch.object(mapa_pronto, "fechar_rgb"),
                 mock.patch.object(mapa_pronto, "ler_rgb", side_effect=lambda proc, pd: next(proc, None))]
        for liga in ligas:
            liga.start()
            self.addCleanup(liga.stop)
        return pronto, aberturas

    def test_mutante_o_clipe_e_lido_em_ordem_e_depois_do_fim_segura_o_ultimo_quadro(self):
        pronto, aberturas = self._pronto(160)
        vistos = [int(pronto.quadro(s)[0, 0, 0]) for s in (100.0, 100.1, 100.1, 101.0, 110.0, 201.0, 260.0)]
        self.assertEqual(vistos, [0, 3, 3, 30, 55, 159, 159])
        self.assertEqual(len(aberturas), 2)
        self.assertEqual(int(pronto.quadro(100.5)[0, 0, 0]), 15)
        self.assertEqual(len(aberturas), 3)
        outro, _ = self._pronto(160)
        self.assertEqual(int(outro.quadro(260.0)[0, 0, 0]), 159)

    def test_clipe_que_nao_existe_para_a_montagem(self):
        from scripts.video.montar.base import ErroDeMontagem
        from scripts.video.montar.mapa_pronto import MapaPronto
        with self.assertRaises(ErroDeMontagem) as erro:
            MapaPronto(SimpleNamespace(pd=_pd(), raiz="/nao/existe"), self.MAPA)
        self.assertIn("nao achei", str(erro.exception))


@exige_numpy
class PecaDeMapaComposta(unittest.TestCase):
    def test_mutante_peca_nao_revelada_fica_coberta_pelo_fundo(self):
        from scripts.video.montar.compor import revelar
        limpa = _mapa()
        limpa[50:80, 50:150] = [200, 200, 200]
        limpa[150:180, 50:150] = [100, 100, 100]
        els = [{"caixa": [40, 40, 160, 90], "alfa": 1.0}, {"caixa": [40, 140, 160, 190], "alfa": 1.0}]
        oculto = revelar(limpa, els, (0.0, 1.0), FUNDO)
        self.assertEqual(int((oculto[40:90] != 12).sum()), 0)
        self.assertEqual(oculto[160, 100].tolist(), [100, 100, 100])
        meio = revelar(limpa, els, (0.5, 1.0), FUNDO)
        self.assertEqual(meio[60, 100].tolist(), [106, 106, 106])
        self.assertEqual(limpa[60, 100].tolist(), [200, 200, 200])

    def test_mutante_o_dono_fica_sobre_o_painel_e_sob_as_pecas_de_cima(self):
        from PIL import Image
        from scripts.video.montar.compor import compor
        base = _mapa(40, 40)
        baixo = Image.new("RGBA", (40, 40), (50, 0, 0, 255))
        cima = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
        cima.paste((0, 0, 90, 255), (20, 20, 30, 30))
        dono = (Image.new("RGB", (20, 20), (0, 70, 0)), Image.new("L", (20, 20), 255), (10, 10))
        im = compor(base, (baixo, cima), dono)
        self.assertEqual([im[y, x].tolist() for x, y in ((5, 5), (15, 15), (25, 25))], [[50, 0, 0], [0, 70, 0], [0, 0, 90]])
        self.assertEqual(compor(base, (None, None), None)[5, 5].tolist(), [12, 12, 12])
        self.assertEqual(base[15, 15].tolist(), FUNDO)

    def test_mutante_toda_peca_de_tela_com_o_dono_vai_pelo_caminho_do_mapa(self):
        from scripts.video.montar.compor import e_de_mapa
        P = SimpleNamespace(telas={"mapa": {"zoom": "dono"}, "camera": {"zoom": "quadro"}, "demo": {"zoom": "quadro", "conta_como": "mapa"}})
        self.assertTrue(e_de_mapa(P, {"tela": "mapa"}))
        self.assertFalse(e_de_mapa(P, {"tela": "mapa", "cob": 0}))
        self.assertFalse(e_de_mapa(P, {"tela": "camera"}))
        self.assertFalse(e_de_mapa(P, {"tela": "demo"}))

    def test_mutante_com_mapa_pronto_a_base_e_o_clipe_e_nada_e_revelado_por_caixa(self):
        import numpy as np
        from scripts.video.montar import compor
        P = SimpleNamespace(pd=_pd(), trechos=[{"i": 0}], cenas={4: {"mapa": {"arquivo": "m.mp4"}}, 2: {}}, cfg={})
        clipe = np.full((4, 4, 3), 11, dtype=np.uint8)
        clipe[0, 0] = [90, 90, 90]
        pronto = mock.Mock(quadro=mock.Mock(return_value=clipe))
        g = {"dono": [1, 1, 3, 3], "zoom_ok": True, "dx": 0, "dy": 0, "nota": 1.0}
        rev = {4: {"els": [{"caixa": [0, 0, 2, 2], "t": 5.0, "alfa": 1.0}]}, 2: {"els": [{"caixa": [0, 0, 2, 2], "t": 5.0, "alfa": 1.0}]}}
        ligas = [mock.patch.object(compor, "geo_do", return_value=g), mock.patch.object(compor, "MapaPronto", return_value=pronto),
                 mock.patch.object(compor, "revelacoes", return_value=rev), mock.patch.object(compor, "placa_limpa", return_value=np.full((4, 4, 3), 200, dtype=np.uint8))]
        with ligas[0], ligas[1], ligas[2], ligas[3]:
            com = compor.Base(P, {"k": 0, "cena": 4})
            sem = compor.Base(P, {"k": 0, "cena": 2})
        q = com.quadro(1.0, 1500.0)
        self.assertEqual((com.els, q[0, 0].tolist(), q[2, 2].tolist()), ([], [90, 90, 90], FUNDO))
        pronto.quadro.assert_called_with(1500.0)
        antes, depois = sem.quadro(1.0, 1500.0), sem.quadro(9.0, 1508.0)
        self.assertEqual((antes[0, 0].tolist(), antes[2, 2].tolist(), antes[3, 0].tolist()), (FUNDO, FUNDO, [200, 200, 200]))
        self.assertEqual(depois[0, 0].tolist(), [200, 200, 200])
        com.fechar()
        pronto.fechar.assert_called_once()


@exige_numpy
class MotionEmCamadas(unittest.TestCase):
    def _pintor(self, dono):
        from PIL import Image
        from scripts.video.montar.motion_video import Pintor
        pd = _pd()
        pintor = Pintor.__new__(Pintor)
        pintor.P, pintor.q = SimpleNamespace(pd=pd, raiz=None), SimpleNamespace(largura=40, altura=30)
        pintor.g = {"dono": dono, "zoom_ok": False, "dx": 0, "dy": 0}
        pintor.imgs, pintor.leitores, pintor.paineis = {}, {}, {}
        pintor.ultimo, pintor.bytes = (None, (None, None)), (None, None)
        pintor.vazio = Image.new("RGBA", (40, 30), (0, 0, 0, 0))
        peca = {"d": {"tipo": "x"}, "x": 5, "y": 5, "t": 0.0, "dur": 0.1, "efeito": "some", "fim": None, "centro": False, "pulsos": [], "niveis": []}
        base = {"a": 0.0, "b": 9.0, "fundido": 0.0, "ancora": None, "fundo": FUNDO, "imagem": None}
        pintor.ms = [{**base, "painel": "dono", "els": []}, {**base, "painel": None, "els": [peca]}]
        pintor.imgs[(1, 0)] = Image.new("RGBA", (4, 4), (0, 200, 0, 255))
        return pintor

    def test_mutante_o_painel_fica_embaixo_do_dono_e_as_pecas_soltas_em_cima(self):
        baixo, cima = self._pintor([20, 10, 40, 30]).camadas(1.0)
        self.assertEqual((baixo.getpixel((30, 20)), baixo.getpixel((6, 6))), ((12, 12, 12, 255), (12, 12, 12, 255)))
        self.assertEqual((cima.getpixel((6, 6)), cima.getpixel((30, 20))), ((0, 200, 0, 255), (0, 0, 0, 0)))

    def test_sem_o_dono_no_trecho_tudo_e_uma_camada_so_por_cima(self):
        pintor = self._pintor(None)
        baixo, cima = pintor.camadas(1.0)
        self.assertIsNone(baixo)
        self.assertEqual((cima.getpixel((6, 6)), cima.getpixel((30, 20))), ((0, 200, 0, 255), (12, 12, 12, 255)))
        self.assertIs(pintor.camadas(1.0)[1], cima)
        self.assertEqual(len(pintor.quadro(1.0)), 40 * 30 * 4)

    def test_mutante_video_com_alfa_e_lido_com_a_transparencia_dele(self):
        from scripts.video.montar import motion_video
        P = SimpleNamespace(pd=_pd(), raiz=None)
        d = {"arquivo": "/x/logo.mov", "largura": 4, "altura": 2, "raio": 0, "borda": None}
        meio = bytes([200, 0, 0, 255] * 4 + [0, 0, 0, 0] * 4)
        with mock.patch.object(motion_video.subprocess, "Popen") as popen:
            popen.return_value.stdout.read.side_effect = [meio, b""]
            com = motion_video.Leitor(P, {**d, "alfa": True}, 0.0)
            img, fim = com.proximo(), com.proximo()
            motion_video.Leitor(P, d, 0.0)
        formatos = [c.args[0][c.args[0].index("-pix_fmt") + 1] for c in popen.call_args_list]
        self.assertEqual(formatos, ["rgba", "rgb24"])
        self.assertEqual((img.getpixel((1, 0)), img.getpixel((1, 1))[3]), ((200, 0, 0, 255), 0))
        self.assertIs(fim, img)
        popen.return_value.stdout.read.assert_called_with(4 * 2 * 4)
