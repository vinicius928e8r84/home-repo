import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video import aprovado
    from scripts.video.conferir import area_da_peca, nada_some, visual_da_mencao
    from scripts.video.conferir.base import Relatorio

CENAS = {1: (0.0, 10.0), 2: (10.0, 20.0)}
LOGO = {"id": "logo", "deixa": "PerpetualMiner", "quando": "primeira citação da cena", "min_s": 2.0}
DEMO = {"id": "demo", "deixa": "saves sentences", "quando": "na explicação do produto", "min_s": 4.0}
TODA = {"id": "toda", "deixa": "PerpetualMiner", "quando": "toda citação", "min_s": 2.0}
UMA_CENA = "I built it on PerpetualMiner and PerpetualMiner is a tool and PerpetualMiner saves sentences"
DUAS_CENAS = "PerpetualMiner one two three four five six seven eight nine ten eleven twelve PerpetualMiner"


def fluxo_de(texto, passo=1.0):
    formas = texto.lower().split()
    return nada_some.Fluxo(formas, [i * passo for i in range(len(formas))], {})


def elemento(t, fim=None):
    return {"t": t, "fim": fim, "dur": 0.3, "e": {"x": 100, "y": 100, "centro": False, "d": {"largura": 200, "altura": 100}}}


def peca(a, b, tempos, nome="logo", **extras):
    return {"nome": nome, "cena": 1, "a": a, "b": b, "painel": None, "revelacao": extras.get("revelacao", False), "els": [elemento(t) for t in tempos]}


def mudando(*_):
    return 1.0


def conferir(declaradas, itens, texto=UMA_CENA, **extras):
    cenas, area, experimental = extras.get("cenas", CENAS), extras.get("area", mudando), extras.get("experimental", False)
    c = SimpleNamespace(rel=Relatorio(), video="v.mp4", parte=SimpleNamespace(raiz="."), lembrar=lambda chave, faz: declaradas if chave == "pecas_aprovadas" else cenas)
    lido = aprovado.Aprovado("x.json", {}, [], [], list(itens), [{"alvo": a} for a in extras.get("remocoes", ())], [])
    fluxo = fluxo_de(texto)
    ouvido = {"palavras": [{"palavra": f, "inicio": t} for f, t in zip(fluxo.formas, fluxo.inicios)]}
    with mock.patch.object(area_da_peca, "fracao_que_mudou", area), mock.patch.object(visual_da_mencao, "experimental", return_value=experimental):
        visual_da_mencao.conferir_visuais(c, ouvido, lido)
    return c.rel.itens


def achados(*args, **kwargs):
    itens = conferir(*args, **kwargs)
    return list(itens[0]["detalhes"]) if itens[0]["estado"] != "ok" else []


def quadros(parados):
    def par(video, antes, depois):
        vazio = np.zeros((1080, 1920), np.uint8)
        return vazio, (vazio if parados else np.full((1080, 1920), 200, np.uint8))
    return par


@exige_numpy
class Trava(unittest.TestCase):
    def test_peca_na_hora_da_deixa_com_tempo_e_area_passa(self):
        self.assertEqual(achados({"visuais/logo": [peca(2.0, 6.0, (3.0,))]}, [LOGO], "a b c PerpetualMiner d"), [])

    def test_a_peca_entra_ate_03_s_antes_ou_depois(self):
        for entrada in (2.7, 3.3):
            with self.subTest(entrada):
                self.assertEqual(achados({"visuais/logo": [peca(2.0, 6.0, (entrada,))]}, [LOGO], "a b c PerpetualMiner d"), [])

    def test_a_peca_entra_mais_de_03_s_depois_reprova(self):
        saida = achados({"visuais/logo": [peca(2.0, 6.0, (3.4,))]}, [LOGO], "a b c PerpetualMiner d")
        self.assertIn("entra em 00:03.40, a 0.4 s da deixa", saida[0])

    def test_deixa_com_uma_palavra_trocada_pela_transcricao_passa(self):
        self.assertEqual(achados({"visuais/logo": [peca(2.0, 6.0, (3.0,))]}, [LOGO], "a b c PerpetualMine d"), [])

    def test_trava_experimental_so_diz_que_reprovaria(self):
        self.assertEqual([i["estado"] for i in conferir({}, [LOGO], experimental=True)], ["experimental"])
        self.assertEqual([i["estado"] for i in conferir({}, [LOGO], experimental=False)], ["falha"])

    def test_remocao_do_dono_dispensa_o_visual(self):
        self.assertEqual([i["estado"] for i in conferir({}, [LOGO], remocoes=["visuais/logo"])], ["ok"])

    def test_sem_a_lista_de_cortes_nao_mede(self):
        c = SimpleNamespace(rel=Relatorio(), parte=None)
        visual_da_mencao.conferir_visuais(c, {"palavras": []}, aprovado.Aprovado("x", {}, [], [], [LOGO], [], []))
        self.assertEqual(c.rel.itens[0]["estado"], "sem medida")

    def test_peca_de_outro_visual_nao_conta(self):
        saida = achados({"visuais/outro": [peca(2.0, 6.0, (3.0,))]}, [LOGO], "a b c PerpetualMiner d")
        self.assertIn("nenhuma peça da lista de cortes tem aprovado igual a visuais/logo", saida[0])

    def test_toda_citacao_exige_a_peca_em_cada_uma(self):
        saida = achados({"visuais/toda": [peca(0.0, 4.0, (0.0,))]}, [TODA], DUAS_CENAS)
        self.assertEqual(len(saida), 1)
        self.assertIn("a deixa em 00:13.00: a peça “logo” entra em 00:00.00, a 13.0 s da deixa", saida[0])

    def test_a_primeira_de_cada_cena_exige_a_peca(self):
        pecas = {"visuais/logo": [peca(0.0, 4.0, (0.0,))]}
        saida = achados(pecas, [LOGO], DUAS_CENAS, cenas={1: (0.0, 12.0), 2: (12.0, 20.0)})
        self.assertEqual(len(saida), 1)
        self.assertIn("00:13.00", saida[0])

    def test_item_sem_quando_olha_so_a_primeira_citacao(self):
        item = {**LOGO, "quando": None}
        self.assertEqual(achados({"visuais/logo": [peca(0.0, 4.0, (0.0,))]}, [item], DUAS_CENAS), [])


@exige_numpy
class Mutantes(unittest.TestCase):
    def test_mutante_os_defeitos_reprovam_e_a_peca_certa_passa(self):
        from scripts.video.conferir.visual_da_mencao import visual_na_tela
        tela = [{"a": 1.0, "b": 2.0}]
        self.assertEqual([visual_na_tela(t, tela) for t in (0.99, 1.0, 2.0, 2.01)], [False, True, True, False], "a peça conta na tela do primeiro ao último instante, inclusive")
        certa = peca(2.0, 6.0, (3.0,))
        texto = "a b c PerpetualMiner d"
        pecas = lambda p: {"visuais/logo": p}
        tres = "PerpetualMiner a b PerpetualMiner c d PerpetualMiner e"
        visual_so_na_primeira = {"visuais/logo": [peca(0.0, 2.0, (0.0,))]}
        visual_na_segunda = {"visuais/logo": [peca(0.0, 2.0, (0.0,))], "animacoes/x": [peca(2.5, 4.5, (2.5,), nome="x")]}
        defeitos = {
            "tirar a peça da lista de cortes": (pecas([]), LOGO, texto, "a deixa em 00:03.00: nenhuma peça da lista de cortes tem aprovado igual a visuais/logo"),
            "encurtar a peça abaixo de min_s": (pecas([peca(2.0, 4.5, (3.0,))]), LOGO, texto, "fica 1.5 s na tela, menos que o mínimo de 2.0 s"),
            "peça longe da deixa": (pecas([peca(2.0, 8.0, (4.0,))]), LOGO, texto, "entra em 00:04.00, a 1.0 s da deixa (o limite é 0.3 s)"),
            "peça sem elemento desenhado": (pecas([peca(2.0, 6.0, ())]), LOGO, texto, "não tem nenhum elemento desenhado"),
            "deixa que o vídeo não tem": (pecas([certa]), LOGO, "nada a ver com o pedido", "a deixa não está no vídeo"),
            "cena com três citações e visual só na primeira": (visual_so_na_primeira, LOGO, tres, "3 citações e nenhuma depois da primeira (00:03.00, 00:06.00)"),
        }
        self.assertEqual(achados(pecas([certa]), [LOGO], texto), [])
        self.assertEqual(achados(visual_na_segunda, [LOGO], tres), [])
        self.assertEqual(achados(pecas([peca(2.7, 5.3, (3.3,))]), [LOGO], texto), [])
        self.assertEqual(achados(pecas([peca(2.0, 5.0, (3.0,))]), [LOGO], texto), [])
        self.assertEqual(achados({"visuais/logo": [peca(0.0, 2.0, (0.0,))]}, [LOGO], "PerpetualMiner a b"), [])
        self.assertEqual(achados({**visual_na_segunda, "visuais/outro": [peca(8.0, 9.0, (8.0,))]}, [LOGO], tres, remocoes=["visuais/x"]), [])
        self.assertEqual([i["estado"] for i in conferir({}, [LOGO], remocoes=["visuais/logo"])], ["ok"])
        self.assertEqual(achados(pecas([peca(2.0, 6.0, (2.7,))]), [LOGO], texto), [])
        self.assertEqual(achados(pecas([peca(2.0, 6.0, (3.305,))]), [LOGO], texto), [])
        self.assertEqual(achados(pecas([peca(2.0, 3.5, (3.0,))]), [{**LOGO, "min_s": True}], texto), [])
        self.assertEqual(visual_da_mencao.ocorrencias(["go", "go"], fluxo_de("go go go go")), [0.0, 2.0])
        self.assertEqual(achados(pecas([peca(10.0, 14.0, (10.0,)), certa]), [LOGO], texto), [])
        self.assertEqual(achados(pecas([peca(2.0, 6.0, (3.0, 4.0))]), [LOGO], texto), [])
        self.assertEqual(achados(pecas([peca(2.0, 6.0, (3.0,))]), [{**LOGO, "min_s": None}], texto), [])
        self.assertEqual(achados(pecas([peca(0.0, 6.0, (0.0,))]), [{**LOGO, "quando": "na explicação"}], tres, cenas={1: (0.0, 2.0), 2: (2.0, 8.0)}), [])
        com_fim = {**peca(2.0, 6.0, ()), "els": [elemento(3.0, 3.5), elemento(3.1)]}
        self.assertEqual(achados(pecas([com_fim]), [LOGO], texto), [])
        rev = {"visuais/logo": [peca(0.0, 2.0, (0.0,))], "animacoes/mapa": [peca(2.5, 4.5, (2.5,), nome="m", revelacao=True)]}
        self.assertTrue(achados(rev, [LOGO], tres))
        no_fim = {"visuais/logo": [peca(0.0, 2.0, (0.0,))], "animacoes/x": [peca(5.0, 8.0, (5.0,), nome="x")]}
        self.assertEqual(achados(no_fim, [LOGO], "PerpetualMiner a b c d e PerpetualMiner", cenas={1: (0.0, 6.0)}), [])
        um = {"cenas": {1: (0.0, 20.0)}}
        self.assertIn("a 1.0 s da deixa", achados({"visuais/logo": [peca(1.0, 6.0, (2.0,))]}, [LOGO], texto, **um)[0])
        self.assertIn("a 0.4 s da deixa", achados({"visuais/logo": [peca(2.0, 6.0, (3.4,))]}, [LOGO], texto, **um)[0])
        self.assertIn("00:13.00", achados({"visuais/toda": [peca(0.0, 4.0, (0.0,))]}, [TODA], DUAS_CENAS)[0])
        self.assertIn("00:13.00", achados({"visuais/logo": [peca(0.0, 4.0, (0.0,))]}, [LOGO], DUAS_CENAS, cenas={1: (0.0, 12.0), 2: (12.0, 20.0)})[0])
        self.assertIn("visuais/logo", achados({"visuais/outro": [certa]}, [LOGO], texto, **um)[0])
        self.assertEqual([i["estado"] for i in conferir({}, [LOGO], experimental=True)], ["experimental"])
        curta = {**peca(2.0, 6.0, ()), "els": [elemento(3.0, 4.0)]}
        self.assertIn("fica 1.0 s na tela", achados({"visuais/logo": [curta]}, [LOGO], texto, **um)[0])
        self.assertEqual(achados({"visuais/logo": [peca(0.0, 2.5, (0.0,)), certa]}, [LOGO], texto, **um), [])
        cinco = {**LOGO, "deixa": "same five steps"}
        self.assertEqual(achados({"visuais/logo": [certa]}, [cinco], "a b c same uh um five steps d", **um), [])
        demo = {**LOGO, "deixa": "saves sentences"}
        self.assertEqual(achados({"visuais/logo": [certa]}, [demo], "a b c saves things d", **um), [])
        self.assertEqual(achados({"visuais/logo": [peca(0.0, 2.0, (0.0,))]}, [{**LOGO, "quando": "na explicação"}], tres, **um), [])
        P = SimpleNamespace(pd=SimpleNamespace(quadro=SimpleNamespace(fps=30), ritmo=SimpleNamespace(velocidade=2.0)))
        with mock.patch.object(visual_da_mencao, "plano", return_value=([], None)), mock.patch.object(visual_da_mencao, "inicio_das_cenas", return_value={1: 0.0, 2: 10.0}), mock.patch.object(visual_da_mencao, "fim_das_cenas", return_value={1: 10.0, 2: 20.0}):
            self.assertEqual(visual_da_mencao.cenas_em_segundos(P), {1: (0.0, 5.0), 2: (5.0, 10.0)})
        P.trechos, P._fatias_de_velocidade = [{"velocidade": 1.0}, {"velocidade": 0.5}], ([0.0, 4.0], [1.0, 0.5], [0.0, 4.0])
        with mock.patch.object(visual_da_mencao, "plano", return_value=([], None)), mock.patch.object(visual_da_mencao, "inicio_das_cenas", return_value={1: 0.0, 2: 6.0}), mock.patch.object(visual_da_mencao, "fim_das_cenas", return_value={1: 6.0, 2: 8.0}):
            self.assertEqual(visual_da_mencao.cenas_em_segundos(P), {1: (0.0, 8.0), 2: (8.0, 12.0)})
        for nome, (declaradas, item, fala, esperado) in defeitos.items():
            with self.subTest(nome):
                saida = achados(declaradas, [item], fala, cenas={1: (0.0, 20.0)})
                self.assertTrue([a for a in saida if esperado in a], saida)
        with self.subTest("declarar a peça sem desenhá-la"), mock.patch.object(area_da_peca, "par_de_quadros", quadros(True)):
            saida = achados(pecas([certa]), [LOGO], texto, area=area_da_peca.fracao_que_mudou)
            self.assertTrue([a for a in saida if "peça declarada e não desenhada" in a], saida)
        with self.subTest("desenhar a peça"), mock.patch.object(area_da_peca, "par_de_quadros", quadros(False)):
            self.assertEqual(achados(pecas([certa]), [LOGO], texto, area=area_da_peca.fracao_que_mudou), [])


if __name__ == "__main__":
    unittest.main()
