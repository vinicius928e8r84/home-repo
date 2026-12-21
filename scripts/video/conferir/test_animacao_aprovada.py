import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    import numpy as np

    from scripts.video import aprovado
    from scripts.video.conferir import animacao_aprovada, area_da_peca, nada_some
    from scripts.video.conferir.base import Relatorio

FALA = "so the agent part runs inside a sandbox and the three parts together make the factory and that is why the whole thing works"


def fluxo_de(texto, passo=0.4):
    formas = texto.split()
    return nada_some.Fluxo(formas, [i * passo for i in range(len(formas))], {})


def elemento(t, fim=None):
    return {"t": t, "fim": fim, "dur": 0.3, "e": {"x": 100, "y": 100, "centro": False, "d": {"largura": 200, "altura": 100}}}


def peca(a=2.0, b=8.0, tempos=(2.5, 4.0, 5.0), **extras):
    return {"nome": extras.get("nome", "caixa"), "cena": 1, "a": a, "b": b, "painel": extras.get("painel"), "revelacao": extras.get("revelacao", False),
            "els": [elemento(t) for t in tempos]}


ITEM = {"id": "tres-partes", "cena": 1, "deixa": "the three parts together", "min_s": 5.0, "assenta_s": 1.5}


def mudando(*_):
    return 1.0


def parado(*_):
    return 0.0


def achar(pecas, item=None, texto=FALA, area=mudando):
    c = SimpleNamespace(video="v.mp4", parte=SimpleNamespace(raiz="."))
    with mock.patch.object(area_da_peca, "fracao_que_mudou", area):
        return animacao_aprovada.achados_do_item(c, item or ITEM, pecas, fluxo_de(texto))


def conferir(declaradas, itens=(ITEM,), remocoes=(), **extras):
    texto, experimental = extras.get("texto", FALA), extras.get("experimental", False)
    c = SimpleNamespace(rel=Relatorio(), video="v.mp4", parte=SimpleNamespace(raiz="."), lembrar=lambda _chave, faz: declaradas)
    lido = aprovado.Aprovado("x.json", {}, [], list(itens), [], [{"alvo": a} for a in remocoes], [])
    with mock.patch.object(area_da_peca, "fracao_que_mudou", mudando), mock.patch.object(animacao_aprovada, "experimental", return_value=experimental):
        fluxo = fluxo_de(texto)
        animacao_aprovada.conferir_animacoes(c, {"palavras": [{"palavra": f, "inicio": t} for f, t in zip(fluxo.formas, fluxo.inicios)]}, lido)
    return c.rel.itens


@exige_numpy
class Trava(unittest.TestCase):
    def test_peca_na_hora_da_deixa_com_tempo_e_area_passa(self):
        self.assertEqual(achar([peca()]), [])

    def test_deixa_com_uma_palavra_trocada_pela_transcricao_passa(self):
        self.assertEqual(achar([peca()], texto=FALA.replace("three", "tree")), [])

    def test_deixa_com_metade_das_palavras_passa(self):
        self.assertEqual(achar([peca()], texto=FALA.replace("parts together", "pars tugether")), [])

    def test_varias_pecas_somam_a_duracao(self):
        self.assertEqual(achar([peca(2.0, 5.0, (2.5,)), peca(5.0, 8.0, (5.5,), nome="outra")]), [])

    def test_deixa_longe_da_peca_reprova(self):
        achados = achar([peca(30.0, 40.0, (31.0,))])
        self.assertEqual(len(achados), 1)
        self.assertIn("não dentro do tempo da peça", achados[0])

    def test_painel_cheio_confere_a_tela_toda(self):
        caixas = []
        achar([peca(painel={"x": 0})], area=lambda video, caixa, a, b: caixas.append(caixa) or 1.0)
        self.assertEqual(set(caixas), {area_da_peca.TELA_TODA})

    def test_trava_experimental_so_diz_que_reprovaria(self):
        self.assertEqual([i["estado"] for i in conferir({}, experimental=True)], ["experimental"])
        self.assertEqual([i["estado"] for i in conferir({}, experimental=False)], ["falha"])

    def test_remocao_do_dono_dispensa_a_animacao(self):
        self.assertEqual([i["estado"] for i in conferir({}, remocoes=["animacoes/tres-partes"])], ["ok"])

    def test_item_sem_min_s_nao_mede_a_duracao(self):
        self.assertEqual(achar([peca(3.0, 5.0, (3.2,))], {**ITEM, "min_s": None, "assenta_s": None}), [])

    def test_a_revelacao_conta_as_pecas_que_o_aprovado_pede(self):
        item = {**ITEM, "pecas": 3, "min_s": None}
        reveladas = peca(revelacao=True, tempos=(2.5, 4.0, 5.0))
        self.assertEqual(achar([reveladas], item), [])


def quadros(parados):
    def par(video, antes, depois):
        vazio = np.zeros((1080, 1920), np.uint8)
        return vazio, (np.full((1080, 1920), 200, np.uint8) if not parados and depois > 4.45 else vazio)
    return par


@exige_numpy
class Mutantes(unittest.TestCase):
    def test_mutante_os_cinco_defeitos_reprovam_e_a_peca_certa_passa(self):
        mapa = {**ITEM, "id": "mapa", "pecas": 3, "min_s": None}
        reveladas = peca(revelacao=True, tempos=(2.5, 4.0, 5.0))
        defeitos = {
            "tirar a peça": (ITEM, [], FALA, "nenhuma peça da lista de cortes"),
            "encurtar abaixo de min_s": (ITEM, [peca(2.0, 6.0, (2.5, 3.0, 3.5))], FALA, "menos que o mínimo de 5.0 s"),
            "última peça meio segundo antes do fim": (ITEM, [peca(2.0, 8.0, (2.5, 4.0, 7.5))], FALA, "fica 0.5 s, menos que 1.5 s"),
            "tirar uma peça da revelação": (mapa, [peca(revelacao=True, tempos=(2.5, 4.0))], FALA, "a revelação do mapa tem 2 peças, e o aprovado pede 3"),
            "deixa fora do vídeo": (ITEM, [peca()], "nada a ver com a deixa pedida " * 8, "a deixa não está no vídeo"),
        }
        self.assertEqual(achar([peca()]), [])
        self.assertEqual(achar([reveladas], mapa), [])
        for nome, (item, pecas, texto, esperado) in defeitos.items():
            with self.subTest(nome):
                achados = achar(pecas, item, texto=texto)
                self.assertTrue([a for a in achados if esperado in a], achados)
        with self.subTest("declarar a peça sem desenhá-la"):
            with mock.patch.object(area_da_peca, "par_de_quadros", quadros(True)):
                achados = achar([peca()], ITEM, area=area_da_peca.fracao_que_mudou)
            self.assertTrue([a for a in achados if "peça declarada e não desenhada" in a], achados)
        with self.subTest("assenta_s abaixo de 1,5 s vale 1,5 s"):
            achados = achar([peca(2.0, 8.0, (2.5, 4.0, 6.8))], {**ITEM, "assenta_s": 0.5})
            self.assertTrue([a for a in achados if "menos que 1.5 s" in a], achados)
        with self.subTest("deixa fora do tempo da peça"):
            achados = achar([peca(30.0, 40.0, (31.0,))], {**ITEM, "min_s": None})
            self.assertTrue([a for a in achados if "não dentro do tempo da peça" in a], achados)
        with self.subTest("a trava acha a peça pelo id e respeita a remoção e o experimental"):
            self.assertEqual([i["estado"] for i in conferir({"animacoes/tres-partes": [peca()]})], ["ok"])
            self.assertEqual([i["estado"] for i in conferir({}, remocoes=["animacoes/tres-partes"])], ["ok"])
            self.assertEqual([i["estado"] for i in conferir({}, experimental=True)], ["experimental"])
        with self.subTest("o motion e a revelação com aprovado viram peças"):
            motion = {"nome": "m", "aprovado": "animacoes/x", "cena": 1, "a": 10.0, "b": 20.0, "painel": None, "els": [{"t": 12.0, "fim": 18.0, "dur": 0.3}]}
            P = SimpleNamespace(motions=[motion], pd=SimpleNamespace(ritmo=SimpleNamespace(velocidade=2.0), quadro=SimpleNamespace(fps=25)), cenas={})
            with mock.patch.object(animacao_aprovada, "plano", return_value=([], None)), \
                    mock.patch.object(animacao_aprovada, "revelacoes", return_value={2: {"ref": "r", "aprovado": "animacoes/mapa", "els": [{"t": 3.0}]}}), \
                    mock.patch.object(animacao_aprovada, "inicio_das_cenas", return_value={2: 0.0}), \
                    mock.patch.object(animacao_aprovada, "fim_das_cenas", return_value={2: 20.0}):
                self.assertEqual(sorted(animacao_aprovada.pecas_declaradas(P)), ["animacoes/mapa", "animacoes/x"])
        with self.subTest("a revelação leva o aprovado até a peça"):
            from scripts.video.montar import revelacao
            P = SimpleNamespace(_rev=None, cenas={2: {"revelar": {"referencia": "r", "aprovado": "animacoes/mapa"}}})
            with mock.patch.object(revelacao, "plano", return_value=([], None)), mock.patch.object(revelacao, "palavras_no_corte"), \
                    mock.patch.object(revelacao, "inicio_das_cenas", return_value={2: 0.0}), mock.patch.object(revelacao, "_elementos", return_value=[]):
                self.assertEqual(revelacao.revelacoes(P)[2]["aprovado"], "animacoes/mapa")
        with self.subTest("o conferir roda as duas travas com --aprovado"):
            from scripts.video.conferir import material_presente, principal
            for experimentais, esperado in ((False, (1, 0)), (True, (0, 1))):
                c = SimpleNamespace(video="v.mp4", quer=lambda grupo: grupo in ("material", "animacoes"), op=SimpleNamespace(experimentais=experimentais))
                with mock.patch.object(principal.aprovado, "ler"), mock.patch.object(principal.ouvir, "ouvido"), \
                        mock.patch.object(material_presente, "conferir_material") as mat, mock.patch.object(animacao_aprovada, "conferir_animacoes") as ani:
                    principal.etapa_do_aprovado(c, SimpleNamespace(aprovado="a.json", threads=2, ouvido=None), None)
                self.assertEqual((mat.call_count, ani.call_count), esperado)

    def test_mutante_tirar_a_peca_reprova(self):
        achados = achar([])
        self.assertEqual(len(achados), 1)
        self.assertIn("nenhuma peça da lista de cortes tem aprovado igual a animacoes/tres-partes", achados[0])

    def test_mutante_peca_declarada_sem_o_item_no_aprovado_nao_conta_para_outro_item(self):
        itens = conferir({"animacoes/outra": [peca()]})
        self.assertEqual(itens[0]["estado"], "falha")
        self.assertIn("animacoes/tres-partes", itens[0]["detalhes"][0])

    def test_mutante_encurtar_para_menos_de_min_s_reprova(self):
        achados = achar([peca(2.0, 6.0, (2.5, 3.0, 3.5))])
        self.assertEqual(len(achados), 1)
        self.assertIn("menos que o mínimo de 5.0 s", achados[0])

    def test_mutante_ultima_peca_meio_segundo_antes_do_fim_reprova(self):
        achados = achar([peca(2.0, 8.0, (2.5, 4.0, 7.5))])
        self.assertEqual(len(achados), 1)
        self.assertIn("fica 0.5 s, menos que 1.5 s", achados[0])

    def test_mutante_ultima_peca_a_exatamente_assenta_s_passa(self):
        self.assertEqual(achar([peca(2.0, 8.0, (2.5, 4.0, 6.5))]), [])

    def test_mutante_declarar_a_peca_sem_desenhar_reprova(self):
        with mock.patch.object(area_da_peca, "par_de_quadros", quadros(True)):
            achados = achar([peca()], area=area_da_peca.fracao_que_mudou)
        self.assertEqual(len(achados), 1)
        self.assertIn("peça declarada e não desenhada", achados[0])

    def test_mutante_desenhar_a_peca_faz_a_area_mudar_e_passa(self):
        with mock.patch.object(area_da_peca, "par_de_quadros", quadros(False)):
            self.assertEqual(achar([peca(tempos=(4.5, 5.0))], area=area_da_peca.fracao_que_mudou), [])

    def test_mutante_tirar_uma_peca_da_revelacao_reprova(self):
        item = {**ITEM, "id": "revelacao", "pecas": 4, "min_s": None}
        achados = achar([peca(revelacao=True, tempos=(2.5, 4.0, 5.0))], item)
        self.assertEqual(len(achados), 1)
        self.assertIn("a revelação do mapa tem 3 peças, e o aprovado pede 4", achados[0])

    def test_mutante_deixa_que_nao_esta_no_video_reprova_e_diz_isso(self):
        achados = achar([peca()], texto="nada a ver com a deixa pedida " * 8)
        self.assertEqual(len(achados), 1)
        self.assertIn("a deixa não está no vídeo", achados[0])

    def test_mutante_peca_sem_nenhum_elemento_reprova(self):
        achados = achar([peca(tempos=())])
        self.assertIn("não tem nenhum elemento desenhado", achados[0])


@exige_numpy
class DasPecas(unittest.TestCase):
    def parte(self, motions, revelar=None):
        return SimpleNamespace(motions=motions, pd=SimpleNamespace(ritmo=SimpleNamespace(velocidade=2.0), quadro=SimpleNamespace(fps=25)))

    def test_o_motion_com_aprovado_vira_peca_em_segundos_do_video(self):
        motion = {"nome": "m", "aprovado": "animacoes/x", "cena": 1, "a": 10.0, "b": 20.0, "painel": None,
                  "els": [{"t": 12.0, "fim": 18.0, "dur": 0.3}]}
        with mock.patch.object(animacao_aprovada, "plano", return_value=([], None)), \
                mock.patch.object(animacao_aprovada, "revelacoes", return_value={}), \
                mock.patch.object(animacao_aprovada, "inicio_das_cenas", return_value={}), \
                mock.patch.object(animacao_aprovada, "fim_das_cenas", return_value={}):
            achadas = animacao_aprovada.pecas_declaradas(self.parte([motion, {**motion, "aprovado": None}]))
        self.assertEqual(list(achadas), ["animacoes/x"])
        self.assertEqual((achadas["animacoes/x"][0]["a"], achadas["animacoes/x"][0]["b"], achadas["animacoes/x"][0]["els"][0]["t"]), (5.0, 10.0, 6.0))

    def test_a_hora_da_peca_segue_a_velocidade_de_cada_trecho(self):
        motion = {"nome": "m", "aprovado": "animacoes/x", "cena": 1, "a": 2.0, "b": 6.0, "painel": None, "els": [{"t": 5.0, "fim": 6.0, "dur": 0.3}]}
        P = self.parte([motion])
        P.trechos = [{"velocidade": 1.0}, {"velocidade": 0.5}]
        P._fatias_de_velocidade = ([0.0, 4.0], [1.0, 0.5], [0.0, 4.0])
        with mock.patch.object(animacao_aprovada, "plano", return_value=([], None)), \
                mock.patch.object(animacao_aprovada, "revelacoes", return_value={2: {"ref": "r", "aprovado": "animacoes/mapa", "els": [{"t": 5.0}]}}), \
                mock.patch.object(animacao_aprovada, "inicio_das_cenas", return_value={2: 2.0}), \
                mock.patch.object(animacao_aprovada, "fim_das_cenas", return_value={2: 6.0}):
            achadas = animacao_aprovada.pecas_declaradas(P)
        m, r = achadas["animacoes/x"][0], achadas["animacoes/mapa"][0]
        self.assertEqual((m["a"], m["b"], m["els"][0]["t"], m["els"][0]["fim"]), (2.0, 8.0, 6.0, 8.0))
        self.assertEqual((r["a"], r["b"], r["els"][0]["t"]), (2.0, 8.0, 6.0))

    def test_a_revelacao_com_aprovado_vira_uma_peca_com_um_elemento_por_peca_do_mapa(self):
        revelacao = {"ref": "r", "aprovado": "animacoes/mapa", "els": [{"t": 3.0}, {"t": 6.0}]}
        with mock.patch.object(animacao_aprovada, "plano", return_value=([], None)), \
                mock.patch.object(animacao_aprovada, "revelacoes", return_value={2: revelacao, 3: {"ref": "r", "els": [{"t": 1.0}]}}), \
                mock.patch.object(animacao_aprovada, "inicio_das_cenas", return_value={2: 0.0, 3: 20.0}), \
                mock.patch.object(animacao_aprovada, "fim_das_cenas", return_value={2: 20.0, 3: 30.0}):
            achadas = animacao_aprovada.pecas_declaradas(self.parte([]))
        self.assertEqual(list(achadas), ["animacoes/mapa"])
        self.assertEqual(len(achadas["animacoes/mapa"][0]["els"]), 2)
        self.assertTrue(achadas["animacoes/mapa"][0]["revelacao"])


@exige_numpy
class DaArea(unittest.TestCase):
    def test_a_fracao_que_mudou_conta_so_a_caixa(self):
        def par(video, antes, depois):
            quadro = np.zeros((1080, 1920), np.uint8)
            mudado = quadro.copy()
            mudado[0:50, 0:50] = 255
            return quadro, mudado
        with mock.patch.object(area_da_peca, "par_de_quadros", par):
            self.assertEqual(area_da_peca.fracao_que_mudou("v", (0, 0, 100, 100), 0.5, 2.0), 0.25)
            self.assertEqual(area_da_peca.fracao_que_mudou("v", (500, 500, 600, 600), 0.5, 2.0), 0.0)

    def test_a_caixa_do_elemento_ganha_margem_e_fica_dentro_da_tela(self):
        e = {"x": 10, "y": 10, "centro": False, "d": {"largura": 200, "altura": 100}}
        self.assertEqual(area_da_peca.caixa_do_elemento(".", e), (0, 0, 270, 170))

    def test_elemento_sem_tamanho_conhecido_nao_conta_como_mudou(self):
        self.assertIsNone(area_da_peca.caixa_do_elemento(".", {"x": 1, "y": 1, "centro": False, "d": {"tipo": "inexistente"}}))


if __name__ == "__main__":
    unittest.main()
