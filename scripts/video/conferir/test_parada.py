import io
import shutil
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy
from scripts.video.montar.relogio import uniforme

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import imagem, parada, telas
    from scripts.video.conferir.base import LIMITES, Relatorio
    from scripts.video.montar.base import ErroDeMontagem

TAXA = 6
LEGENDA = (7, 8)


def quadros(trechos):
    n = sum(q for q, _ in trechos)
    celulas = np.zeros((n, 9, 16), np.float32)
    i = 0
    for q, mexe in trechos:
        for j in range(q):
            for linha, coluna, fracao in mexe(j):
                celulas[i + j, linha, coluna] = fracao
        i += q
    return celulas


def sempre(linha, coluna, fracao=0.5):
    return lambda j: [(linha, coluna, fracao)]


def troca_da_legenda(j):
    return [(8, 3, 0.5)] if j % 7 == 0 else [(7, 9, 0.5)] if j % 11 == 0 else []


def parado_com_legenda(segundos):
    return quadros([(12, sempre(2, 2)), (int(segundos * TAXA), troca_da_legenda), (12, sempre(2, 2))])


def video(celulas):
    n = len(celulas)
    return {"taxa": TAXA, "celulas": celulas, "classes": ["mapa"] * n, "mudou": np.zeros(n), "brilho": np.full(n, 100.0), "canto": np.full(n, 50.0)}


def estilo(celulas, parte=None):
    c = SimpleNamespace(parte=parte, rel=Relatorio())
    parada.conferir_tela_parada(c, video(celulas))
    return c.rel.itens


def quadro_cheio(valor=0):
    return np.full((imagem.ALTURA, imagem.LARGURA), valor, np.int16)


def bloco(quadro, celula, quantos, nivel):
    linha, coluna = celula
    quadro[linha * 30:(linha + 1) * 30, coluna * 30:(coluna + 1) * 30].flat[:quantos] = nivel
    return quadro


@exige_numpy
class Celulas(unittest.TestCase):
    def fracoes(self, linha, coluna, quantos, nivel):
        return imagem.fracoes_da_grade(bloco(quadro_cheio(), (linha, coluna), quantos, nivel), quadro_cheio())

    def test_a_grade_tem_16_por_9_e_cada_celula_olha_o_seu_pedaco(self):
        f = self.fracoes(1, 2, 46, 30)
        self.assertEqual(f.shape, (9, 16))
        self.assertEqual(np.argwhere(f > 0).tolist(), [[1, 2]])
        self.assertAlmostEqual(float(f[1, 2]), 46 / 900)

    def test_a_celula_so_conta_quando_mais_de_5_por_cento_dos_pontos_mudam(self):
        for quantos, conta in ((44, False), (45, False), (46, True)):
            f = self.fracoes(1, 2, quantos, 30)[np.newaxis]
            self.assertEqual(bool(parada.quadros_que_mudaram(f)[0]), conta, quantos)

    def test_o_ponto_so_muda_com_mais_de_20_niveis_de_diferenca(self):
        self.assertEqual(float(self.fracoes(1, 2, 46, 20).max()), 0.0)
        self.assertGreater(float(self.fracoes(1, 2, 46, 21).max()), 0.05)
        self.assertGreater(float(self.fracoes(1, 2, 46, -25).max()), 0.05)

    def test_a_faixa_da_legenda_sao_os_22_por_cento_de_baixo(self):
        self.assertEqual(parada.linhas_com_imagem(), 7)
        acima = quadros([(1, sempre(6, 0))])
        dentro = quadros([(1, sempre(7, 0))])
        self.assertEqual(parada.quadros_que_mudaram(acima).tolist(), [True])
        self.assertEqual(parada.quadros_que_mudaram(dentro).tolist(), [False])
        ultima = self.fracoes(6, 0, 46, 50)[np.newaxis]
        primeira_da_legenda = self.fracoes(7, 0, 46, 50)[np.newaxis]
        self.assertEqual(parada.quadros_que_mudaram(ultima).tolist(), [True])
        self.assertEqual(parada.quadros_que_mudaram(primeira_da_legenda).tolist(), [False])

    def lidos(self, niveis):
        dados = b"".join(np.full(imagem.LARGURA * imagem.ALTURA * 3, n, np.uint8).tobytes() for n in niveis)
        falso = SimpleNamespace(stdout=io.BytesIO(dados), wait=lambda: 0)
        with mock.patch.object(imagem.subprocess, "Popen", return_value=falso):
            return imagem.amostrar("x.mp4", {}, TAXA)["celulas"]

    def test_cada_quadro_e_comparado_com_o_anterior_e_nao_com_o_primeiro(self):
        deriva = self.lidos([0, 15, 30, 45, 60])
        self.assertEqual(float(deriva.max()), 0.0)
        self.assertEqual(parada.quadros_que_mudaram(deriva).tolist(), [False] * 5)
        degrau = self.lidos([0, 0, 30, 30, 0])
        self.assertEqual(parada.quadros_que_mudaram(degrau).tolist(), [False, False, True, False, True])
        volta = self.lidos([0, 30, 0, 0])
        self.assertEqual(parada.quadros_que_mudaram(volta).tolist(), [False, True, True, False])

    def test_o_primeiro_quadro_nao_tem_anterior_e_os_seguintes_levam_a_grade(self):
        def bruto(f):
            return f.astype(np.uint8).repeat(3).tobytes()

        legenda = quadro_cheio()
        legenda[215:235, 0:240] = 200
        imagem_nova = quadro_cheio()
        imagem_nova[60:90, 0:30] = 200
        dados = b"".join(bruto(f) for f in (quadro_cheio(), quadro_cheio(), legenda, imagem_nova))
        falso = SimpleNamespace(stdout=io.BytesIO(dados), wait=lambda: 0)
        with mock.patch.object(imagem.subprocess, "Popen", return_value=falso):
            im = imagem.amostrar("x.mp4", {}, TAXA)
        self.assertEqual(im["celulas"].shape, (4, 9, 16))
        self.assertEqual(float(im["celulas"][:2].max()), 0.0)
        self.assertAlmostEqual(float(im["celulas"][2, 7, :8].min()), 20 / 30)
        self.assertEqual(float(im["celulas"][2, :7].max()), 0.0)
        self.assertEqual(float(im["celulas"][3, 2, 0]), 1.0)
        self.assertEqual(parada.quadros_que_mudaram(im["celulas"]).tolist(), [False, False, False, True])


@exige_numpy
class SemMudanca(unittest.TestCase):
    def primeira(self, celulas):
        return estilo(celulas)[0]

    def test_7_s_de_imagem_parada_com_a_legenda_trocando_reprovam_e_5_s_passam(self):
        item = self.primeira(parado_com_legenda(7))
        self.assertEqual(item["estado"], "falha")
        self.assertIn("7.0 s", item["detalhes"][0])
        self.assertIn("00:02.00", item["detalhes"][0])
        self.assertEqual(self.primeira(parado_com_legenda(5))["estado"], "ok")

    def test_no_limiar_de_6_s_passa_e_um_quadro_a_mais_reprova(self):
        self.assertEqual(self.primeira(parado_com_legenda(6))["estado"], "ok")
        celulas = quadros([(12, sempre(2, 2)), (37, troca_da_legenda), (12, sempre(2, 2))])
        self.assertEqual(self.primeira(celulas)["estado"], "falha")

    def test_o_limiar_e_o_do_arquivo_de_limites(self):
        self.assertEqual(LIMITES["parada"]["sem_mudanca_s"], 6.0)
        self.assertEqual(LIMITES["parada"]["faixa_legenda"], 0.22)
        self.assertEqual(LIMITES["parada"]["grade"], [16, 9])

    def test_o_dono_se_mexendo_no_canto_conta_como_movimento(self):
        parado = quadros([(12, sempre(2, 2)), (42, lambda j: [(5, 13, 0.3)] if j % 5 == 0 else []), (12, sempre(2, 2))])
        self.assertEqual(self.primeira(parado)["estado"], "ok")

    def test_qualquer_celula_fora_da_legenda_conta_e_uma_so_basta(self):
        so_uma = quadros([(12, sempre(2, 2)), (42, lambda j: [(0, 15, 0.9)] if j % 20 == 0 else []), (12, sempre(2, 2))])
        self.assertEqual(self.primeira(so_uma)["estado"], "ok")
        pouco = quadros([(12, sempre(2, 2)), (42, sempre(4, 4, 0.05)), (12, sempre(2, 2))])
        self.assertEqual(self.primeira(pouco)["estado"], "falha")
        sobra = quadros([(12, sempre(2, 2)), (42, sempre(4, 4, 0.06)), (12, sempre(2, 2))])
        self.assertEqual(self.primeira(sobra)["estado"], "ok")

    def test_a_medida_de_quadro_inteiro_nao_pegaria_a_tela_parada(self):
        celulas = quadros([(12, sempre(2, 2)), (84, lambda j: [(8, 3, 0.5)] if j % 24 == 0 else []), (12, sempre(2, 2))])
        inteiro = (celulas > LIMITES["parada"]["celula_fracao"]).any(axis=(1, 2))
        maior = max(b - a for a, b in imagem.corridas(~inteiro, TAXA))
        self.assertLess(maior, 4.1)
        item = self.primeira(celulas)
        self.assertEqual(item["estado"], "falha")
        self.assertIn("14.0 s", item["detalhes"][0])

    def test_cada_trecho_parado_acima_do_limiar_vai_listado_com_a_minutagem(self):
        celulas = quadros([(6, sempre(2, 2)), (54, troca_da_legenda), (6, sempre(2, 2)), (66, troca_da_legenda), (6, sempre(2, 2))])
        item = self.primeira(celulas)
        self.assertEqual(len(item["detalhes"]), 2)
        self.assertIn("00:01.00", item["detalhes"][0])
        self.assertIn("00:11.00", item["detalhes"][1])

    def test_o_trecho_que_passa_diz_o_maior_e_onde(self):
        item = self.primeira(parado_com_legenda(4))
        self.assertEqual(item["estado"], "ok")
        self.assertIn("4.0 s", item["texto"])
        self.assertIn("00:02.00", item["texto"])


def peca(tela, v0, v1, cena=2, **mais):
    return {"tela": tela, "v0": v0, "v1": v1, "cena": cena, "zoom": 1.0, "k": 0, **mais}


def parte(coberturas=(), motions=(), velocidade=1.0):
    telas_do_corte = {"camera": {"zoom": "quadro"}, "mapa": {"zoom": "dono"}, "mapa cheio": {"zoom": "nenhum", "conta_como": "mapa"}, "terminal": {"zoom": "quadro"}}
    return SimpleNamespace(telas=telas_do_corte, coberturas=list(coberturas), motions=list(motions), relogio=uniforme(velocidade))


def medir(P, pecas, revelacao):
    c = SimpleNamespace(parte=P, rel=Relatorio())
    with mock.patch.object(parada, "pecas_no_video", return_value=pecas), mock.patch.object(parada, "revelacoes", return_value=revelacao):
        parada.conferir_tela_parada(c, video(parado_com_legenda(0)))
    return c.rel.itens[1]


def entradas(*tempos):
    return {2: {"els": [{"t": t} for t in tempos]}}


@exige_numpy
class SemPeca(unittest.TestCase):
    def mapa_com_zoom(self, fim):
        return [peca("mapa", 0, 10), peca("mapa", 10, 25, k=1, zoom=1.12), peca("mapa", 25, 40, k=2), peca("mapa", 40, fim, k=3, zoom=1.12)]

    def test_atrasar_uma_peca_ate_abrir_13_s_sem_peca_nova_reprova_e_12_s_passam(self):
        item = medir(parte(), self.mapa_com_zoom(50), entradas(1, 13, 26, 38))
        self.assertEqual(item["estado"], "falha")
        self.assertEqual(len(item["detalhes"]), 1)
        self.assertIn("13.0 s", item["detalhes"][0])
        self.assertIn("00:13.00 a 00:26.00", item["detalhes"][0])
        self.assertEqual(medir(parte(), self.mapa_com_zoom(49), entradas(1, 13, 25, 37))["estado"], "ok")

    def test_o_zoom_e_a_troca_de_tomada_nao_contam_como_peca_nova(self):
        item = medir(parte(), self.mapa_com_zoom(60), entradas(1))
        self.assertEqual(item["estado"], "falha")
        self.assertIn("59.0 s", item["detalhes"][0])

    def test_a_troca_para_o_mapa_conta_e_o_fim_do_mapa_fecha_a_espera(self):
        pecas = [peca("camera", 0, 30), peca("mapa", 30, 40, k=1), peca("camera", 40, 90, k=2), peca("mapa", 90, 100, k=3)]
        self.assertEqual(medir(parte(), pecas, entradas())["estado"], "ok")
        longo = [peca("camera", 0, 30), peca("mapa", 30, 60, k=1), peca("camera", 60, 90, k=2)]
        item = medir(parte(), longo, entradas())
        self.assertIn("30.0 s, de 00:30.00 a 01:00.00", item["detalhes"][0])

    def test_so_a_tela_do_mapa_e_medida(self):
        pecas = [peca("mapa", 0, 5), peca("terminal", 5, 60, k=1), peca("camera", 60, 90, k=2)]
        self.assertEqual(medir(parte(), pecas, entradas())["estado"], "ok")

    def test_o_mapa_cheio_conta_como_mapa_e_usa_as_pecas_da_cobertura_nao_as_da_revelacao(self):
        P = parte(coberturas=[{"els": [{"t": 3}, {"t": 5}]}])
        pecas = [peca("mapa cheio", 0, 30, cob=0), peca("mapa cheio", 30, 60, k=1, cob=0)]
        item = medir(P, pecas, entradas(20, 40))
        self.assertEqual(item["estado"], "falha")
        self.assertIn("55.0 s, de 00:05.00 a 01:00.00", item["detalhes"][0])

    def test_a_peca_de_motion_conta(self):
        P = parte(motions=[{"els": [{"t": 12}]}, {"els": [{"t": 36}]}])
        com = [peca("mapa", 0, 24, mot=[0]), peca("mapa", 24, 48, k=1, mot=[1])]
        sem = [peca("mapa", 0, 24), peca("mapa", 24, 48, k=1)]
        self.assertEqual(medir(P, com, entradas(1, 24))["estado"], "ok")
        self.assertEqual(medir(P, sem, entradas(1, 24))["estado"], "falha")

    def test_o_tempo_do_corte_e_o_do_video_depois_da_velocidade(self):
        P = parte(velocidade=2.0)
        item = medir(P, [peca("mapa", 0, 24)], entradas(24))
        self.assertEqual(item["estado"], "ok")
        self.assertIn("12.0 s", item["texto"])

    def test_a_cena_nova_no_mesmo_mapa_conta_como_peca_nova(self):
        mesma = [peca("mapa", 0, 22), peca("mapa", 22, 44, k=1)]
        nova = [peca("mapa", 0, 22), peca("mapa", 22, 44, k=1, cena=3)]
        self.assertEqual(medir(parte(), mesma, entradas(11, 33))["estado"], "falha")
        self.assertEqual(medir(parte(), nova, entradas(11, 33))["estado"], "ok")

    def test_no_limiar_de_12_s_passa(self):
        self.assertEqual(medir(parte(), [peca("mapa", 0, 12)], entradas())["estado"], "ok")
        self.assertEqual(medir(parte(), [peca("mapa", 0, 12.5)], entradas())["estado"], "falha")
        self.assertEqual(LIMITES["parada"]["mapa_sem_peca_s"], 12.0)

    def test_esperas_sem_peca_devolve_todas_com_o_comeco_e_o_fim(self):
        esperas = parada.esperas_sem_peca([[0, 40], [60, 70]], [5, 15, 20, 65, 500])
        self.assertEqual(sorted(esperas), [(5, 0, 5), (5, 15, 20), (5, 60, 65), (5, 65, 70), (10, 5, 15), (20, 20, 40)])

    def test_sem_a_lista_de_cortes_a_segunda_medida_sai_como_nao_medida(self):
        item = estilo(parado_com_legenda(2))[1]
        self.assertEqual(item["estado"], "sem medida")
        self.assertIn("--parte", item["texto"])

    def test_lista_de_cortes_que_nao_fecha_sai_como_nao_medida_e_nao_como_aprovada(self):
        c = SimpleNamespace(parte=parte(), rel=Relatorio())
        with mock.patch.object(parada, "mapa_da_parte", side_effect=ErroDeMontagem("a deixa não é dita")):
            parada.conferir_tela_parada(c, video(parado_com_legenda(0)))
        self.assertEqual(c.rel.itens[1]["estado"], "sem medida")
        self.assertIn("a deixa não é dita", c.rel.itens[1]["texto"])


@exige_numpy
class NoRelatorio(unittest.TestCase):
    def test_a_trava_substitui_a_medida_de_quadro_inteiro(self):
        c = SimpleNamespace(parte=None, rel=Relatorio())
        with mock.patch.object(telas, "reais_antes_dos_10s", return_value=[]), mock.patch.object(telas, "rostos_vistos", return_value=[["rosto", 0.0, 1.0]] * 3):
            telas.conferir_estilo_de_imagem(c, video(parado_com_legenda(7)))
        nomes = [i["nome"] for i in c.rel.itens]
        self.assertEqual([n for n in nomes if n.startswith("2 ")], ["2 tela sem mudança, fora da faixa da legenda", "2 mapa sem peça nova"])
        self.assertEqual(next(i for i in c.rel.itens if i["nome"].startswith("2 tela"))["estado"], "falha")
        self.assertFalse(hasattr(imagem, "maior_parado"))
        self.assertNotIn("maior_sem_mudanca_s", LIMITES["imagem"])
        self.assertNotIn("a construir", " ".join(i["texto"] for i in c.rel.itens))

    def test_a_tela_parada_reprova_como_falha_nunca_como_aviso(self):
        item = estilo(parado_com_legenda(7))[0]
        self.assertEqual((item["grupo"], item["estado"]), ("estilo", "falha"))


def gravar(destino, segundos, legenda_embaixo):
    fundo = f"color=c=0x203040:s=640x360:r=6:d={segundos}"
    faixa = f"color=c=gray:s=640x{'60' if legenda_embaixo else '360'}:r=6:d={segundos},noise=alls=100:allf=t"
    grafo = "[0][1]overlay=0:300" if legenda_embaixo else "[1]null"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "lavfi", "-i", fundo, "-f", "lavfi", "-i", faixa,
                    "-filter_complex", grafo, "-c:v", "libx264", "-pix_fmt", "yuv420p", destino], check=True)


@exige_numpy
@unittest.skipUnless(shutil.which("ffmpeg"), "precisa do ffmpeg")
class NoVideoDeVerdade(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.com_legenda = f"{cls.tmp.name}/legenda.mp4"
        cls.com_movimento = f"{cls.tmp.name}/movimento.mp4"
        gravar(cls.com_legenda, 8, True)
        gravar(cls.com_movimento, 8, False)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def conferir(self, arquivo):
        c = SimpleNamespace(parte=None, rel=Relatorio())
        with mock.patch("os.nice"):
            im = imagem.amostrar(arquivo, imagem.provas_da_parte(None), TAXA)
        parada.conferir_tela_parada(c, im)
        return im, c.rel.itens[0]

    def test_imagem_parada_com_so_a_legenda_trocando_reprova_embora_o_quadro_inteiro_mude(self):
        im, item = self.conferir(self.com_legenda)
        self.assertGreater(float((im["mudou"] > 0.004).mean()), 0.8)
        self.assertEqual(item["estado"], "falha")
        self.assertIn("a partir de 00:00.00", item["detalhes"][0])

    def test_imagem_que_se_mexe_fora_da_legenda_passa(self):
        _, item = self.conferir(self.com_movimento)
        self.assertEqual(item["estado"], "ok")


if __name__ == "__main__":
    unittest.main()
