import importlib.util
import os
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video.conferir import fim_de_take
    from scripts.video.conferir.base import LIMITES, Relatorio

TEM_CV2 = importlib.util.find_spec("cv2") is not None
LARGURA = 200


def exige_cv2(classe):
    if os.environ.get("CI"):
        return classe
    return unittest.skipUnless(TEM_CV2, "precisa de opencv (pip install -r scripts/video/requirements-montar.txt)")(classe)


def rosto(dx=0, dy=0, tipo="frontal", largura=LARGURA):
    return {"tipo": tipo, "caixa": [1500 + dx, 800 + dy, largura, largura]}


def sem_rosto():
    return {"tipo": "nenhum", "caixa": None}


def base(n=8):
    return [rosto(i % 3 - 1, i % 2) for i in range(n)]


def cauda(desvio=0.0, **opcoes):
    quadros = [rosto(round(desvio * LARGURA), 0) for _ in range(4)]
    for i in range(opcoes.get("sem", 0)):
        quadros[i] = sem_rosto()
    for i in range(opcoes.get("perfil", 0)):
        quadros[3 - i] = {**quadros[3 - i], "tipo": "perfil"}
    return quadros


def veredito(b, c):
    m = fim_de_take.medir(b, c)
    return None if m is None else fim_de_take.suspeito(m)


def casos():
    return (
        ("a cauda deslocada 0,5 largura", base(), cauda(0.5), True),
        ("a cauda deslocada 0,1 largura", base(), cauda(0.1), False),
        ("quatro quadros sem rosto na cauda", base(), cauda(sem=4), True),
        ("cauda no mesmo lugar", base(), cauda(0.0), False),
        ("0,2 largura acusa", base(), cauda(0.2), True),
        ("0,19 largura passa", base(), cauda(0.19), False),
        ("um quadro sem rosto passa", base(), cauda(sem=1), False),
        ("dois quadros sem rosto acusam", base(), cauda(sem=2), True),
        ("três quadros sem rosto acusam", base(), cauda(sem=3), True),
        ("um quadro de perfil passa", base(), cauda(perfil=1), False),
        ("dois quadros de perfil acusam", base(), cauda(perfil=2), True),
        ("quatro quadros de perfil acusam", base(), cauda(perfil=4), True),
        ("rosto 0,5 para o outro lado", base(), cauda(-0.5), True),
        ("três quadros em ordem e um fora do lugar: a mediana ignora", base(), cauda(0.0)[:3] + [rosto(300)], False),
        ("dois quadros em ordem e dois fora do lugar: a mediana acusa", base(), cauda(0.0)[:2] + [rosto(300), rosto(300)], True),
    )


@exige_numpy
class Medida(unittest.TestCase):
    def test_cada_caso_da_tabela_tem_a_resposta_dele(self):
        for nome, b, c, esperado in casos():
            with self.subTest(nome):
                self.assertEqual(veredito(b, c), esperado)

    def test_mutante_cauda_a_meia_largura_reprova_a_um_decimo_passa_e_sem_rosto_reprova(self):
        self.assertTrue(veredito(base(), cauda(0.5)))
        self.assertFalse(veredito(base(), cauda(0.1)))
        self.assertTrue(veredito(base(), cauda(sem=4)))

    def test_mutante_trecho_sem_base_nao_mede(self):
        self.assertIsNone(fim_de_take.medir(base(2) + [sem_rosto()] * 6, cauda(0.5)))
        self.assertIsNone(fim_de_take.medir([], cauda(0.5)))
        self.assertIsNotNone(fim_de_take.medir(base(3), cauda(0.5)))

    def test_o_desvio_e_em_larguras_de_rosto_da_base(self):
        grande = [rosto(largura=400)] * 4
        m = fim_de_take.medir(grande, [{"tipo": "frontal", "caixa": [1500 + 100, 800, 400, 400]}] * 4)
        self.assertEqual(m["desvio"], 0.25)

    def test_o_desvio_conta_a_vertical_pela_distancia(self):
        c = [rosto(30, 40)] * 4
        m = fim_de_take.medir([rosto()] * 4, c)
        self.assertEqual(m["desvio"], 0.25)

    def test_a_base_e_a_mediana_nao_a_media(self):
        b = [rosto()] * 5 + [rosto(900)] * 2
        self.assertEqual(fim_de_take.medir(b, cauda(0.0))["desvio"], 0.0)

    def test_a_vertical_da_base_tambem_e_mediana(self):
        b = [rosto()] * 5 + [rosto(0, 900)] * 2
        self.assertEqual(fim_de_take.medir(b, cauda(0.0))["desvio"], 0.0)

    def test_a_largura_da_base_e_mediana(self):
        b = [rosto(largura=200)] * 5 + [rosto(largura=2000)] * 2
        m = fim_de_take.medir(b, [{"tipo": "frontal", "caixa": [1500 + 100, 800, 200, 200]}] * 4)
        self.assertEqual(m["desvio"], 0.5)

    def test_a_medida_conta_o_que_perdeu_o_que_e_perfil_e_a_base(self):
        m = fim_de_take.medir(base(5) + [sem_rosto()], cauda(0.0, sem=1, perfil=1))
        self.assertEqual((m["sem_rosto"], m["perfil"], m["base"]), (1, 1, 5))

    def test_os_limites_vem_do_arquivo(self):
        lim = LIMITES["fim_de_take"]
        self.assertEqual((lim["desvio_minimo"], lim["sem_rosto_minimo"], lim["perfil_minimo"], lim["base_minima"], lim["cauda_quadros"], lim["taxa"]), (0.2, 2, 2, 3, 4, 10))
        self.assertEqual((lim["quadro"], lim["regiao_do_canto"], lim["rosto_minimo_px"]), ([1920, 1080], [1200, 560, 1920, 1080], 70))
        self.assertEqual((lim["base_amostras"], lim["meio_depois_s"], lim["meio_antes_s"]), (9, 0.3, 1.0))


@exige_numpy
class Quadros(unittest.TestCase):
    def test_a_cauda_sao_os_4_quadros_antes_do_ultimo(self):
        self.assertEqual(fim_de_take.quadros_da_cauda(63.547), [630, 631, 632, 633])
        self.assertEqual(fim_de_take.quadros_da_cauda(10.0), [95, 96, 97, 98])

    def test_o_meio_comeca_0_3_s_depois_e_acaba_1_s_antes_do_fim(self):
        k = fim_de_take.quadros_do_meio(10.0, 14.0)
        self.assertEqual((k[0], k[-1]), (103, 130))

    def test_o_meio_arredonda_o_comeco_para_cima_e_o_fim_para_baixo(self):
        k = fim_de_take.quadros_do_meio(10.05, 14.05)
        self.assertEqual((k[0], k[-1]), (104, 130))

    def test_o_meio_tem_no_maximo_9_quadros_espalhados(self):
        k = fim_de_take.quadros_do_meio(0.0, 20.0)
        self.assertEqual(len(k), 9)
        self.assertEqual(k, sorted(set(k)))
        self.assertEqual((k[0], k[-1]), (3, 190))

    def test_trecho_curto_usa_todos_os_quadros_do_meio(self):
        self.assertEqual(fim_de_take.quadros_do_meio(10.0, 11.6), [103, 104, 105, 106])
        self.assertEqual(fim_de_take.quadros_do_meio(10.0, 11.2), [])

    def test_o_plano_leva_o_numero_a_tela_e_os_quadros(self):
        p = fim_de_take.plano_de_quadros([{"num": 7, "t0": 10.0, "t1": 14.0, "tela": "mapa"}])[0]
        self.assertEqual((p["num"], p["tela"], p["cauda"]), (7, "mapa", [135, 136, 137, 138]))

    def test_camera_procura_no_quadro_inteiro_e_as_outras_no_canto(self):
        P = SimpleNamespace(telas={"camera": {}, "mapa": {}, "cheio": {"conta_como": "camera"}})
        lim = LIMITES["fim_de_take"]
        self.assertEqual(fim_de_take.regiao_da_tela(P, "camera"), [0, 0, 1920, 1080])
        self.assertEqual(fim_de_take.regiao_da_tela(P, "cheio"), [0, 0, 1920, 1080])
        self.assertEqual(fim_de_take.regiao_da_tela(P, "mapa"), lim["regiao_do_canto"])


def plano_de_teste():
    return [{"num": 1, "t0": 0.0, "t1": 3.0, "tela": "camera", "meio": [3, 4], "cauda": [26, 27]}, {"num": 2, "t0": 3.0, "t1": 6.0, "tela": "mapa", "meio": [4, 40], "cauda": [56, 57]}]


@exige_numpy
class Detectar(unittest.TestCase):
    def rodar(self, ate=100):
        vistos = []

        def achar(y, regiao):
            vistos.append((int(y[0, 0]), list(regiao)))
            return rosto(int(y[0, 0]))

        fluxo = ((k, np.full((2, 2), k, np.uint8)) for k in range(ate))
        saida = fim_de_take.detectar(fluxo, plano_de_teste(), lambda tela: [0, 0, 9, 9] if tela == "camera" else [1, 1, 8, 8], achar)
        return saida, vistos

    def test_cada_quadro_vai_para_o_trecho_e_o_papel_dele_na_ordem(self):
        saida, _ = self.rodar()
        self.assertEqual([r["caixa"][0] - 1500 for r in saida[0]["meio"]], [3, 4])
        self.assertEqual([r["caixa"][0] - 1500 for r in saida[1]["meio"]], [4, 40])
        self.assertEqual([r["caixa"][0] - 1500 for r in saida[1]["cauda"]], [56, 57])

    def test_um_quadro_de_dois_trechos_e_medido_duas_vezes_com_a_regiao_de_cada_um(self):
        _, vistos = self.rodar()
        self.assertEqual([v for v in vistos if v[0] == 4], [(4, [0, 0, 9, 9]), (4, [1, 1, 8, 8])])

    def test_so_mede_os_quadros_pedidos_e_para_quando_acaba(self):
        _, vistos = self.rodar()
        self.assertEqual(len(vistos), 8)
        self.assertEqual(max(v[0] for v in vistos), 57)

    def test_para_de_ler_o_fluxo_no_ultimo_quadro_pedido(self):
        lidos = []

        def fluxo():
            for k in range(100):
                lidos.append(k)
                yield k, np.full((2, 2), k, np.uint8)

        fim_de_take.detectar(fluxo(), plano_de_teste(), lambda tela: [0, 0, 2, 2], lambda y, regiao: rosto())
        self.assertEqual(lidos[-1], 57)

    def test_quadro_que_o_video_nao_tem_conta_como_sem_rosto(self):
        saida, _ = self.rodar(ate=30)
        self.assertEqual(saida[1]["cauda"], [fim_de_take.SEM_ROSTO] * 2)
        self.assertEqual(saida[0]["cauda"][0]["tipo"], "frontal")


class Cascata:
    def __init__(self, achados):
        self.achados = list(achados)
        self.chamadas = []
        self.imagens = []

    def detectMultiScale(self, imagem, escala, vizinhos, minSize):
        self.chamadas.append((imagem.shape, escala, vizinhos, minSize))
        self.imagens.append(imagem.copy())
        return self.achados.pop(0) if self.achados else []


def casos_errados():
    erros = [nome for nome, b, c, esperado in casos() if veredito(b, c) != esperado]
    return erros + ["base curta" for _ in range(1) if veredito(base(2), cauda(0.5)) is not None]


@exige_numpy
@exige_cv2
class Achar(unittest.TestCase):
    def achar(self, frontal, perfil, regiao=(1000, 500, 1400, 900)):
        y = np.zeros((1080, 1920), np.uint8)
        with mock.patch.object(fim_de_take, "cascatas", return_value=(Cascata(frontal), Cascata(perfil))) as c:
            r = fim_de_take.achar_rosto(y, regiao)
        return r, c

    def test_o_frontal_volta_em_coordenadas_do_quadro(self):
        r, _ = self.achar([[(10, 20, 100, 100), (50, 60, 120, 120)]], [])
        self.assertEqual(r, {"tipo": "frontal", "caixa": [1050, 560, 120, 120]})

    def test_sem_frontal_o_perfil_volta_em_coordenadas_do_quadro(self):
        r, _ = self.achar([[]], [[(30, 40, 90, 90)]])
        self.assertEqual(r, {"tipo": "perfil", "caixa": [1030, 540, 90, 90]})

    def test_sem_frontal_nem_perfil_o_perfil_espelhado_volta_na_posicao_certa(self):
        r, _ = self.achar([[]], [[], [(30, 40, 90, 90)]])
        self.assertEqual(r, {"tipo": "perfil", "caixa": [1000 + 400 - 30 - 90, 540, 90, 90]})

    def test_o_perfil_espelhado_procura_na_regiao_virada_da_esquerda_para_a_direita(self):
        y = np.arange(1080 * 1920, dtype=np.uint32).astype(np.uint8).reshape(1080, 1920) + np.arange(1920, dtype=np.uint8)
        with mock.patch.object(fim_de_take, "cascatas", return_value=(Cascata([[]]), Cascata([[], []]))) as c:
            fim_de_take.achar_rosto(y, (1000, 500, 1400, 900))
        regiao = y[500:900, 1000:1400]
        direto, espelhada = c.return_value[1].imagens
        self.assertTrue(np.array_equal(direto, regiao))
        self.assertTrue(np.array_equal(espelhada, regiao[:, ::-1]))

    def test_nenhum_rosto_volta_sem_caixa(self):
        r, _ = self.achar([[]], [[], []])
        self.assertEqual(r, {"tipo": "nenhum", "caixa": None})

    def test_procura_so_na_regiao_e_com_rosto_minimo_de_70_px(self):
        _, c = self.achar([[]], [[], []])
        frontal = c.return_value[0]
        self.assertEqual(frontal.chamadas, [((400, 400), 1.1, 5, (70, 70))])
        self.assertEqual(c.return_value[1].chamadas, [((400, 400), 1.1, 4, (70, 70))] * 2)

    def test_o_quadro_sem_rosto_nenhum_com_as_cascatas_de_verdade(self):
        fim_de_take.cascatas.cache_clear()
        r = fim_de_take.achar_rosto(np.zeros((1080, 1920), np.uint8), [0, 0, 1920, 1080])
        self.assertEqual(r, {"tipo": "nenhum", "caixa": None})


def trecho(num, t0, t1, tela="mapa"):
    return {"num": num, "t0": t0, "t1": t1, "tela": tela}


PADRAO = object()


def conferencia(parte=PADRAO, largura=1920, altura=1080):
    sonda = {"streams": [{"codec_type": "video", "width": largura, "height": altura}]}
    parte = SimpleNamespace(telas={"mapa": {}, "camera": {}}) if parte is not None and not isinstance(parte, SimpleNamespace) else parte
    return SimpleNamespace(parte=parte, rel=Relatorio(), video="v.mp4", sonda=lambda: sonda)


@exige_numpy
class Conferir(unittest.TestCase):
    def rodar(self, c, trechos, achados):
        with mock.patch.object(fim_de_take, "trechos_no_video", return_value=trechos), mock.patch.object(fim_de_take.cinza, "quadros_em_cinza", return_value=iter(())) as em, mock.patch.object(fim_de_take, "detectar", return_value=achados):
            fim_de_take.conferir_fim_de_take(c)
        return c.rel.itens, em

    def test_sem_a_lista_de_cortes_nao_mede(self):
        c = conferencia(None)
        fim_de_take.conferir_fim_de_take(c)
        self.assertEqual((c.rel.itens[0]["grupo"], c.rel.itens[0]["estado"]), ("dono", "sem medida"))
        self.assertIn("--parte", c.rel.itens[0]["texto"])

    def test_video_de_outro_tamanho_nao_mede_e_diz_o_tamanho(self):
        itens, em = self.rodar(conferencia(largura=1280, altura=720), [], [])
        self.assertEqual((itens[0]["estado"], len(itens)), ("sem medida", 1))
        self.assertIn("1280x720", itens[0]["texto"])
        em.assert_not_called()

    def test_trecho_com_o_rosto_fora_do_lugar_avisa_e_diz_o_trecho_o_minuto_e_o_desvio(self):
        trechos = [trecho(13, 59.4, 63.5), trecho(14, 63.5, 67.0)]
        achados = [{"meio": base(), "cauda": cauda(0.5)}, {"meio": base(), "cauda": cauda(0.1)}]
        itens, _ = self.rodar(conferencia(), trechos, achados)
        self.assertEqual((itens[0]["grupo"], itens[0]["estado"], itens[0]["texto"], len(itens)), ("dono", "aviso", "1 aviso(s)", 1))
        d = itens[0]["detalhes"][0]
        self.assertIn("trecho 13 (fim em 01:03.50)", d)
        self.assertIn("0.50 largura de rosto", d)

    def test_sem_rosto_no_fim_diz_isso_no_texto(self):
        itens, _ = self.rodar(conferencia(), [trecho(5, 0.0, 6.0)], [{"meio": base(), "cauda": cauda(sem=4)}])
        self.assertIn("nenhum dos 4 quadros do fim tem rosto", itens[0]["detalhes"][0])

    def test_perfil_e_quadros_sem_rosto_entram_no_texto(self):
        itens, _ = self.rodar(conferencia(), [trecho(5, 0.0, 6.0)], [{"meio": base(), "cauda": cauda(0.0, sem=2, perfil=2)}])
        d = itens[0]["detalhes"][0]
        self.assertIn("2 dos 4 quadros do fim sem rosto", d)
        self.assertIn("2 dos 4 quadros do fim de perfil", d)

    def test_tres_quadros_de_perfil_sem_quadro_sem_rosto_dizem_so_o_perfil(self):
        itens, _ = self.rodar(conferencia(), [trecho(5, 0.0, 6.0)], [{"meio": base(), "cauda": cauda(0.0, perfil=3)}])
        d = itens[0]["detalhes"][0]
        self.assertIn("3 dos 4 quadros do fim de perfil", d)
        self.assertNotIn("sem rosto", d)

    def test_fim_certo_passa_e_diz_quantos_mediu(self):
        itens, em = self.rodar(conferencia(), [trecho(1, 0.0, 6.0)], [{"meio": base(), "cauda": cauda(0.05)}])
        self.assertEqual(itens[0]["estado"], "ok")
        self.assertIn("1 fins de trecho medidos", itens[0]["texto"])
        em.assert_called_once_with("v.mp4", 10)

    def test_o_relatorio_lista_os_trechos_sem_medida_e_diz_que_nao_mediu(self):
        trechos = [trecho(1, 0.0, 6.0), trecho(2, 6.0, 9.0), trecho(3, 9.0, 12.0)]
        achados = [{"meio": base(), "cauda": cauda()}, {"meio": [sem_rosto()] * 8, "cauda": cauda()}, {"meio": base(2), "cauda": cauda()}]
        itens, _ = self.rodar(conferencia(), trechos, achados)
        self.assertEqual([i["estado"] for i in itens], ["ok", "sem medida"])
        self.assertEqual(itens[1]["texto"], "2 trechos sem medida")
        self.assertIn("trecho 2 (00:06.00 a 00:09.00): menos de 3 quadros com rosto no meio, não mediu", itens[1]["detalhes"][0])
        self.assertIn("trecho 3 ", itens[1]["detalhes"][1])
        self.assertIn("1 fins de trecho medidos", itens[0]["texto"])

    def test_o_nome_diz_o_defeito(self):
        itens, _ = self.rodar(conferencia(), [trecho(1, 0.0, 6.0)], [{"meio": base(), "cauda": cauda()}])
        self.assertEqual(itens[0]["nome"], "fim de take: o dono não vira o rosto nem relaxa antes da emenda (aviso, não trava)")


if __name__ == "__main__":
    unittest.main()
