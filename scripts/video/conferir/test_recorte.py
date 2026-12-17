import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import recorte
    from scripts.video.conferir.base import LIMITES, Relatorio

CLARO, ESCURO, CINZA = 200, 0, 40
X0, Y0, X1, Y1 = 900, 420, 1830, 1075


def quadro(fundo=ESCURO, *retangulos):
    y = np.full((1080, 1920), fundo, np.uint8)
    for x, topo, largura, altura, valor in retangulos:
        y[topo:topo + altura, x:x + largura] = valor
    return y


def elipse(cx, cy, rx, ry):
    y = np.full((1080, 1920), ESCURO, np.uint8)
    linhas, colunas = np.ogrid[:1080, :1920]
    y[((colunas - cx) / rx) ** 2 + ((linhas - cy) / ry) ** 2 <= 1.0] = CLARO
    return y


def com_tira(lado):
    x, topo, largura, altura = 1100, 600, 60, 100
    tiras = {"cima": (x, topo - 1, largura, 1), "baixo": (x, topo + altura, largura, 1), "esquerda": (x - 1, topo, 1, altura), "direita": (x + largura, topo, 1, altura)}
    return quadro(CINZA, (x, topo, largura, altura, CLARO), (*tiras[lado], ESCURO))


def clipada(lado, dentro):
    fora = 40
    formas = {
        "esquerda": (X0 - fora, 600, fora + dentro, 12),
        "direita": (X1 - dentro, 600, fora + dentro, 12),
        "cima": (1000, Y0 - fora, 12, fora + dentro),
        "baixo": (1000, Y1 - dentro, 12, fora + dentro),
    }
    x, topo, largura, altura = formas[lado]
    return quadro(ESCURO, (x, topo, largura, altura, CLARO))


def casos():
    return (
        ("retângulo de 60×100 no canto", quadro(ESCURO, (1100, 600, 60, 100, CLARO)), 100, "v", [1100, 600]),
        ("elipse do mesmo tamanho", elipse(1130, 650, 30, 50), None, None, None),
        ("retângulo de 100×60", quadro(ESCURO, (1050, 700, 100, 60, CLARO)), 100, "h", [1050, 700]),
        ("quadrado de 60: o empate fica com a horizontal", quadro(ESCURO, (1100, 600, 60, 60, CLARO)), 60, "h", [1100, 600]),
        ("borda reta de 30 px", quadro(ESCURO, (1100, 600, 30, 30, CLARO)), 0, None, None),
        ("linha do mapa de 200 px", quadro(ESCURO, (1000, 600, 200, 12, CLARO)), 200, None, None),
        ("linha do mapa vertical de 200 px", quadro(ESCURO, (1000, 600, 12, 200, CLARO)), 200, None, None),
        ("retângulo de 60×100 fora da região", quadro(ESCURO, (100, 600, 60, 100, CLARO)), 0, None, None),
        ("retângulo acima da região", quadro(ESCURO, (1100, 100, 60, 100, CLARO)), 0, None, None),
        ("47 px passa", quadro(ESCURO, (1100, 600, 47, 47, CLARO)), 0, None, None),
        ("48 px reprova", quadro(ESCURO, (1100, 600, 48, 48, CLARO)), 48, "h", [1100, 600]),
        ("150 px reprova", quadro(ESCURO, (1000, 600, 150, 12, CLARO)), 150, "h", [1000, 600]),
        ("151 px passa", quadro(ESCURO, (1000, 600, 151, 12, CLARO)), 151, None, None),
        ("vertical de 150 px reprova", quadro(ESCURO, (1000, 500, 12, 150, CLARO)), 150, "v", [1000, 500]),
        ("vertical de 151 px passa", quadro(ESCURO, (1000, 500, 12, 151, CLARO)), 151, None, None),
        ("barra de 60 com 11 px de espessura não é borda", quadro(ESCURO, (1000, 600, 60, 11, CLARO)), 0, None, None),
        ("barra de 60 com 12 px de espessura é borda", quadro(ESCURO, (1000, 600, 60, 12, CLARO)), 60, "h", [1000, 600]),
        ("barra em pé de 60 com 11 px de espessura não é borda", quadro(ESCURO, (1000, 500, 11, 60, CLARO)), 0, None, None),
        ("barra em pé de 60 com 12 px de espessura é borda", quadro(ESCURO, (1000, 500, 12, 60, CLARO)), 60, "v", [1000, 500]),
        ("claro de 70 não conta", quadro(ESCURO, (1100, 600, 60, 100, 70)), 0, None, None),
        ("claro de 71 conta", quadro(ESCURO, (1100, 600, 60, 100, 71)), 100, "v", [1100, 600]),
        ("escuro de 18 conta", quadro(18, (1100, 600, 60, 100, CLARO)), 100, "v", [1100, 600]),
        ("escuro de 19 não conta", quadro(19, (1100, 600, 60, 100, CLARO)), 0, None, None),
        ("fundo cinza sem escuro", quadro(CINZA, (1100, 600, 60, 100, CLARO)), 0, None, None),
        ("tudo claro", quadro(CLARO), 0, None, None),
        ("claro que sai pelo fundo da região: o fundo conta como claro", quadro(ESCURO, (1000, Y1 - 6, 100, 20, CLARO)), 100, "h", [1000, Y1 - 6]),
        ("tudo escuro", quadro(ESCURO), 0, None, None),
        ("escuro só em cima", com_tira("cima"), 60, "h", [1100, 600]),
        ("escuro só embaixo", com_tira("baixo"), 60, "h", [1100, 699]),
        ("escuro só à esquerda", com_tira("esquerda"), 100, "v", [1100, 600]),
        ("escuro só à direita", com_tira("direita"), 100, "v", [1159, 600]),
        ("dois quadrados de 30 na mesma linha, com vão, não somam", quadro(ESCURO, (1000, 600, 30, 30, CLARO), (1035, 600, 30, 30, CLARO)), 30, None, None),
        ("o maior dos dois retângulos", quadro(ESCURO, (1000, 500, 60, 60, CLARO), (1300, 800, 90, 20, CLARO)), 90, "h", [1300, 800]),
        *[(f"{lado} da região com {dentro} px dentro", clipada(lado, dentro), reta, eixo if reta else None, onde if reta else None)
          for lado, eixo, onde in (("esquerda", "h", [X0, 600]), ("direita", "h", [X1 - 48, 600]), ("cima", "v", [1000, Y0]), ("baixo", "v", [1000, Y1 - 48]))
          for dentro, reta in ((48, 48), (47, 0))],
    )


def com_reta(k, reta, eixo="h", onde=(1000, 600)):
    return (k, {"reta": reta, "eixo": eixo, "onde": list(onde)})


def fluxo(*pares):
    return iter(pares)


@exige_numpy
class Recorte(unittest.TestCase):
    def test_cada_caso_da_tabela_tem_a_medida_e_a_resposta_dele(self):
        for nome, y, reta, eixo, onde in casos():
            with self.subTest(nome):
                m = recorte.medir_quadro(y)
                if reta is not None:
                    self.assertEqual(m["reta"], reta)
                self.assertEqual(recorte.e_mao_cortada(m), eixo is not None)
                if eixo is not None:
                    self.assertEqual((m["eixo"], m["onde"]), (eixo, onde))

    def test_a_elipse_nao_tem_borda_reta_de_48_px(self):
        self.assertLess(recorte.medir_quadro(elipse(1130, 650, 30, 50))["reta"], LIMITES["recorte"]["reta_minima_px"])

    def test_os_limites_vem_do_arquivo(self):
        lim = LIMITES["recorte"]
        self.assertEqual((lim["claro"], lim["escuro"], lim["espessura"], lim["reta_minima_px"], lim["reta_maxima_px"]), (70, 18, 12, 48, 150))
        self.assertEqual((lim["regiao"], lim["taxa"], lim["quadro"]), ([900, 420, 1830, 1075], 10, [1920, 1080]))

    def test_quadro_sem_nada_mede_zero(self):
        self.assertEqual(recorte.medir_quadro(quadro())["reta"], 0)

    def test_janela_cheia_pede_todos_os_pixels_da_espessura_e_conta_a_borda_da_regiao_como_claro(self):
        m = np.zeros((6, 3), bool)
        m[1:5, 0] = True
        m[1:4, 1] = True
        m[0:3, 2] = True
        cheia = recorte.janelas_cheias(m, 4, 0)
        self.assertEqual(cheia.shape, (9, 3))
        self.assertEqual(cheia[:, 0].tolist(), [False, False, False, False, True, False, False, False, False])
        self.assertEqual(cheia[:, 1].tolist(), [False] * 9)
        self.assertEqual(cheia[:, 2].tolist(), [True, True, True] + [False] * 6)

    def test_maior_corrida_acha_a_mais_longa_e_onde_ela_comeca(self):
        linhas = np.zeros((4, 120), bool)
        linhas[1, 10:40] = True
        linhas[1, 50:110] = True
        linhas[3, 5:60] = True
        self.assertEqual(recorte.maior_corrida(linhas), (60, 1, 50))
        self.assertEqual(recorte.maior_corrida(np.zeros((2, 120), bool)), (0, 0, 0))

    def test_linha_com_menos_de_48_pixels_nao_conta(self):
        linhas = np.zeros((2, 120), bool)
        linhas[0, 0:47] = True
        self.assertEqual(recorte.maior_corrida(linhas)[0], 0)
        linhas[0, 0:48] = True
        self.assertEqual(recorte.maior_corrida(linhas), (48, 0, 0))


@exige_numpy
class Trechos(unittest.TestCase):
    def test_dois_quadros_seguidos_fazem_um_trecho(self):
        g = recorte.agrupar([com_reta(230, 48), com_reta(231, 60)])
        self.assertEqual([len(x) for x in g], [2])

    def test_um_quadro_so_nao_faz_trecho(self):
        self.assertEqual(recorte.agrupar([com_reta(230, 48)]), [])

    def test_vao_de_tres_quadros_junta_e_de_quatro_separa(self):
        self.assertEqual([len(x) for x in recorte.agrupar([com_reta(230, 48), com_reta(233, 48)])], [2])
        self.assertEqual(recorte.agrupar([com_reta(230, 48), com_reta(234, 48)]), [])
        self.assertEqual([len(x) for x in recorte.agrupar([com_reta(230, 48), com_reta(231, 48), com_reta(235, 48)])], [2])
        self.assertEqual([len(x) for x in recorte.agrupar([com_reta(230, 48), com_reta(231, 48), com_reta(234, 48), com_reta(238, 48), com_reta(239, 48)])], [3, 2])

    def test_o_trecho_vai_do_primeiro_quadro_ao_fim_do_ultimo_e_traz_o_pior(self):
        g = recorte.agrupar([com_reta(240, 60, "v", (1080, 984)), com_reta(241, 88, "h", (1081, 985)), com_reta(242, 70, "v", (1082, 986))])
        t = recorte.trecho_do_grupo(g[0])
        self.assertEqual((t["de"], t["ate"], t["reta"], t["eixo"], t["onde"]), (24.0, 24.3, 88, "h", [1081, 985]))

    def test_o_texto_diz_a_minutagem_o_tamanho_o_lado_e_o_ponto(self):
        t = {"de": 24.0, "ate": 24.7, "reta": 88, "eixo": "h", "onde": [1080, 984]}
        texto = recorte.texto_do_trecho(t)
        self.assertIn("00:24.00 a 00:24.70", texto)
        self.assertIn("88 px na horizontal", texto)
        self.assertIn("(1080, 984)", texto)
        self.assertIn("na vertical", recorte.texto_do_trecho({**t, "eixo": "v"}))


def peca(v0, v1, tela):
    return {"v0": v0, "v1": v1, "tela": tela}


def parte_de_teste():
    telas = {"camera": {}, "mapa": {}, "terminal": {}, "mapa cheio": {"conta_como": "mapa"}, "camera 2": {"conta_como": "camera"}}
    return SimpleNamespace(telas=telas)


@exige_numpy
class Quadros(unittest.TestCase):
    def test_so_os_quadros_do_dono_no_canto_entram(self):
        pecas = [peca(0.0, 17.2, "camera"), peca(17.2, 34.4, "mapa"), peca(34.4, 40.0, "terminal"), peca(40.0, 41.0, "mapa cheio"), peca(41.0, 42.0, "camera 2")]
        with mock.patch.object(recorte, "pecas_no_video", return_value=pecas):
            no_canto = recorte.dono_no_canto(parte_de_teste())
        self.assertEqual([no_canto(k) for k in (0, 100, 171, 172, 343, 344, 399, 400, 409, 410, 419)], [False, False, False, True, True, True, True, True, True, False, False])

    def test_achar_mede_so_o_que_o_filtro_deixa_e_conta_os_medidos(self):
        com_mao, limpo = quadro(ESCURO, (1100, 600, 60, 100, CLARO)), quadro()
        pares = [(0, com_mao), (1, com_mao), (2, limpo), (3, com_mao), (4, com_mao), (20, com_mao), (21, com_mao)]
        trechos, medidos = recorte.achar(fluxo(*pares), lambda k: k != 3 and k < 20)
        self.assertEqual(medidos, 4)
        self.assertEqual([(t["de"], t["ate"]) for t in trechos], [(0.0, 0.5)])

    def test_achar_sem_defeito_devolve_vazio(self):
        self.assertEqual(recorte.achar(fluxo((0, quadro()), (1, quadro())), lambda k: True), ([], 2))

    def test_achar_dois_trechos_separados(self):
        com_mao, limpo = quadro(ESCURO, (1100, 600, 60, 100, CLARO)), quadro()
        pares = [(0, com_mao), (1, com_mao), (2, limpo), (3, limpo), (4, limpo), (5, limpo), (6, limpo), (7, com_mao), (8, com_mao)]
        trechos, medidos = recorte.achar(fluxo(*pares), lambda k: True)
        self.assertEqual((medidos, [(t["de"], t["ate"]) for t in trechos]), (9, [(0.0, 0.2), (0.7, 0.9)]))


def casos_errados():
    reprova = lambda y: recorte.e_mao_cortada(recorte.medir_quadro(y))
    erros = [nome for nome, y, _reta, eixo, _onde in casos() if reprova(y) != (eixo is not None)]
    erros += ["retângulo" for _ in range(1) if not reprova(quadro(ESCURO, (1100, 600, 60, 100, CLARO)))]
    return erros + ["elipse" for _ in range(1) if reprova(elipse(1130, 650, 30, 50))]


PADRAO = SimpleNamespace(telas={})


def conferencia(parte=PADRAO, largura=1920, altura=1080):
    sonda = {"streams": [{"codec_type": "audio"}, {"codec_type": "video", "width": largura, "height": altura}]}
    return SimpleNamespace(parte=parte, rel=Relatorio(), video="v.mp4", sonda=lambda: sonda)


@exige_numpy
class Conferir(unittest.TestCase):
    def rodar(self, c, pares):
        with mock.patch.object(recorte.cinza, "quadros_em_cinza", return_value=fluxo(*pares)) as em, mock.patch.object(recorte, "dono_no_canto", return_value=lambda k: True):
            recorte.conferir_recorte(c)
        return c.rel.itens[0], em

    def test_sem_a_lista_de_cortes_nao_mede(self):
        c = conferencia(None)
        recorte.conferir_recorte(c)
        self.assertEqual((c.rel.itens[0]["grupo"], c.rel.itens[0]["estado"]), ("dono", "sem medida"))
        self.assertIn("--parte", c.rel.itens[0]["texto"])

    def test_video_de_outro_tamanho_nao_mede_e_diz_o_tamanho(self):
        item, em = self.rodar(conferencia(largura=1280, altura=720), [])
        self.assertEqual(item["estado"], "sem medida")
        self.assertIn("1280x720", item["texto"])
        em.assert_not_called()

    def test_mao_cortada_reprova_com_a_minutagem_e_o_ponto(self):
        com_mao = quadro(ESCURO, (1100, 600, 60, 100, CLARO))
        item, em = self.rodar(conferencia(), [(240, com_mao), (241, com_mao), (242, quadro())])
        self.assertEqual((item["grupo"], item["estado"], item["texto"]), ("dono", "experimental", "1 problema(s)"))
        self.assertIn("00:24.00 a 00:24.20", item["detalhes"][0])
        self.assertIn("100 px na vertical", item["detalhes"][0])
        self.assertIn("(1100, 600)", item["detalhes"][0])
        em.assert_called_once_with("v.mp4", 10)

    def test_a_regra_decide_se_e_experimental(self):
        pares = [(240, quadro(ESCURO, (1100, 600, 60, 100, CLARO))), (241, quadro(ESCURO, (1100, 600, 60, 100, CLARO)))]
        with mock.patch.object(recorte, "experimental", return_value=False):
            self.assertEqual(self.rodar(conferencia(), pares)[0]["estado"], "falha")
        with mock.patch.object(recorte, "experimental", return_value=True):
            self.assertEqual(self.rodar(conferencia(), pares)[0]["estado"], "experimental")

    def test_a_regra_do_registro_diz_experimental(self):
        self.assertTrue(recorte.experimental())

    def test_recorte_limpo_passa_e_diz_quantos_quadros_mediu(self):
        item, _ = self.rodar(conferencia(), [(0, quadro()), (1, elipse(1130, 650, 30, 50))])
        self.assertEqual(item["estado"], "ok")
        self.assertIn("2 quadros", item["texto"])
        self.assertIn("48 e 150 px", item["texto"])

    def test_o_nome_diz_o_defeito(self):
        item, _ = self.rodar(conferencia(), [(0, quadro())])
        self.assertEqual(item["nome"], "recorte do dono sem mão cortada em reta")


if __name__ == "__main__":
    unittest.main()
