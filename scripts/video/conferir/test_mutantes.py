import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import (
        fala,
        principal,
        passada,
        passada_imagem,
        test_aceleracao,
        test_bordas,
        test_cinza,
        test_compressao,
        test_cortes,
        test_fala,
        test_fim_de_take,
        test_fundo,
        test_mapa_e_motion,
        test_parada,
        test_pausa,
        test_passada,
        test_recorte,
        test_revelacao,
        test_sincronia,
        test_som,
        test_telas,
        test_ultima_palavra,
        uso,
    )
    from scripts.video.conferir.base import EXPERIMENTAL, ROTULOS, Relatorio
    from scripts.video.montar import test_aceleracao as montar_aceleracao
    from scripts.video.montar import test_velocidade


def estados(itens):
    return [i["estado"] for i in itens]


def chamadas_do_corte(quer, parte="lista"):
    c = SimpleNamespace(rel=Relatorio(), parte=parte, quer=quer, lembrar=lambda nome, fazer: "imagem")
    nomes = (("aceleracao", "conferir_aceleracao"), ("passada_parte", "conferir_passadas"), ("altura", "conferir_altura"), ("sincronia", "conferir_sincronia"))
    with mock.patch.multiple(principal.bordas, conferir_bordas=mock.DEFAULT), mock.patch.multiple(principal.ultima_palavra, conferir_ultima_palavra=mock.DEFAULT), \
            mock.patch.multiple(principal.som, conferir_salto=mock.DEFAULT, conferir_emendas=mock.DEFAULT), mock.patch.object(principal, "conferir_originais"), \
            mock.patch.object(principal.corte_seco, "conferir_corte_seco"), \
            mock.patch.multiple(principal.telas, conferir_telas=mock.DEFAULT, conferir_revelacao=mock.DEFAULT, conferir_estilo_de_imagem=mock.DEFAULT), \
            mock.patch.object(principal.etiqueta, "conferir_etiqueta"), mock.patch.object(principal.mapa_e_motion, "conferir_mapa_e_motion"), mock.patch.object(principal, "sem_lista_de_cortes"):
        pilha = [mock.patch.object(getattr(principal, modulo), funcao) for modulo, funcao in nomes]
        feitas = [p.start() for p in pilha]
        try:
            principal.etapa_do_corte(c)
        finally:
            for p in pilha:
                p.stop()
    return dict(zip((funcao for _, funcao in nomes), feitas)), c


@exige_numpy
class MutantesDasTravas(unittest.TestCase):
    def rodar_todos(self, *classes):
        resultado = unittest.TestResult()
        for classe in classes:
            unittest.defaultTestLoader.loadTestsFromTestCase(classe).run(resultado)
        self.assertGreater(resultado.testsRun, 0)
        self.assertEqual([], [teste.id() for teste, _ in resultado.failures + resultado.errors])

    def test_mutante_troca_de_tela_fora_do_roteiro(self):
        caso = test_telas.TrocaNoTempoCerto("test_troca_na_hora_passa")
        self.assertEqual(caso.conferir(9)["estado"], "ok")
        self.assertEqual(caso.conferir(25)["estado"], "aviso")
        self.assertEqual(caso.conferir_classes(["camera"] * 40)["estado"], "aviso")
        self.assertEqual(caso.conferir(9, ["tela que o roteiro não pede"])["estado"], "aviso")
        self.rodar_todos(test_telas.TrocaNoTempoCerto, test_telas.Trocas)

    def test_mutante_frase_do_roteiro_some_do_video(self):
        caso = test_fala.Frases("test_frase_que_some_do_video_reprova")
        self.assertEqual(estados(caso.conferir("the factory keeps working while you sleep", "brakes matter more than prompts here")), ["ok", "ok"])
        self.assertEqual(caso.conferir("the factory keeps working while you sleep", "and that is all")[0]["estado"], "aviso")
        vizinha = "the factory keeps working while you sleep brakes matter more than prompts here"
        self.assertEqual(caso.conferir(vizinha, "and that is all")[0]["estado"], "aviso")
        self.rodar_todos(test_fala.Frases)

    def test_mutante_folga_de_fim_e_de_comeco(self):
        caso = test_bordas.Folgas("test_folgas_certas_passam")
        self.assertEqual(estados(caso.conferencia(caso.trecho(1.0, 3.0), [(1.2, 2.5), (6.0, 7.0)]).itens), ["ok", "ok"])
        self.assertEqual(estados(caso.conferencia(caso.trecho(1.0, 3.0), [(1.05, 2.9), (3.1, 4.0)]).itens), ["falha", "falha"])
        self.assertEqual(estados(caso.conferencia(caso.trecho(1.0, 3.0, ","), [(1.2, 2.9), (3.1, 4.0)]).itens), ["falha", "ok"])
        self.rodar_todos(test_bordas.Folgas, test_cortes.Trechos, test_cortes.Enxerto)

    def test_mutante_cauda_da_frase_fora_do_corte(self):
        caso = test_ultima_palavra.Cauda("test_cada_caso_da_tabela_tem_a_resposta_dele")
        for nome, db, fim, esperado in test_ultima_palavra.casos():
            self.assertEqual(caso.conferir(db, ((1.0, fim),))["estado"], esperado, nome)
        self.rodar_todos(test_ultima_palavra.Cauda)

    def test_mutante_compressao_fora_do_padrao(self):
        caso = test_compressao.Trava("test_arquivo_no_padrao_passa_as_tres")
        self.assertEqual(caso.conferir(), ["ok", "ok", "ok"])
        ruim = caso.conferir(linha="cabac=1", imagem={**test_compressao.IMAGEM, "width": 1280}, som={**test_compressao.SOM, "channels": 1}, comando="-preset fast")
        self.assertEqual(ruim, ["falha", "falha", "falha"])
        self.rodar_todos(test_compressao.Trava, test_compressao.Lidos)

    def test_mutante_volume_fora_de_menos_14_e_pico_acima_de_menos_1(self):
        caso = test_som.Volume("test_menos_14_passa")
        self.assertEqual(caso.conferir(-14.0, -3.0), ["ok", "ok"])
        self.assertEqual(caso.conferir(-16.0, 0.5), ["falha", "falha"])
        self.rodar_todos(test_som.Volume)

    def test_mutante_salto_de_volume_entre_trechos(self):
        caso = test_som.Salto("test_trechos_com_o_mesmo_volume_passam")
        self.assertEqual(caso.conferir([-20.0, -21.5, -20.5])["estado"], "ok")
        self.assertEqual(caso.conferir([-20.0, -20.5, -26.0])["estado"], "falha")
        baixo = test_som.TrechoBaixo("test_trecho_com_o_mesmo_volume_passa")
        self.assertEqual(baixo.medir(-16.0)["estado"], "ok")
        self.assertEqual(baixo.medir(-36.0)["estado"], "falha")
        self.rodar_todos(test_som.Salto, test_som.TrechoBaixo)

    def test_mutante_som_e_imagem_fora_de_sincronia(self):
        caso = test_sincronia.Som("test_diferenca_acima_de_40_ms_reprova")
        medidas = [{"t": 1.0, "trecho": 1, "som": 1.0, "corr": 0.9, "imagem": 1.0}]
        por_peca = [{"t": 1.0, "trecho": 1, "som": 51.0, "corr": 0.9, "imagem": 1.0}]
        for audio, dados, esperado in ((0.0, medidas, ["ok", "ok"]), (0.098, medidas, ["falha", "ok"]), (0.0, por_peca, ["ok", "falha"])):
            c = test_sincronia.SimpleNamespace(parte=object(), rel=Relatorio(), sonda=lambda a=audio: caso.sonda(a, 0.0))
            with test_sincronia.mock.patch.object(test_sincronia.sincronia, "medir_pecas", return_value=dados):
                test_sincronia.sincronia.conferir_sincronia(c)
            self.assertEqual(estados(c.rel.itens), esperado)
        self.rodar_todos(test_sincronia.Som, test_sincronia.AtrasoDoSom)

    def test_mutante_trecho_repetido_na_fala_reprova_e_nao_avisa(self):
        repetido = "so the map shows every step you take now. later the map shows every step you take now again"
        for texto, esperado in (("one two three four five six seven eight", "ok"), (repetido, "falha")):
            palavras = test_fala.palavras(texto)
            c = test_fala.SimpleNamespace(rel=Relatorio())
            fala.conferir_denso(c, {"palavras": palavras, "ditas": len(palavras)})
            self.assertEqual(c.rel.itens[0]["estado"], esperado)
            self.assertNotEqual(c.rel.itens[0]["estado"], "aviso")
        self.rodar_todos(test_fala.Texto)

    def test_mutante_legenda_em_uma_linha_dentro_da_largura_livre(self):
        caso = test_fala.LegendaEmUmaLinha
        ok = caso("test_blocos_em_uma_linha_e_dentro_da_largura_passam")
        self.assertEqual(ok.achados(ok.PEDIDO, ok.CURTO), ([], []))
        quebra = ok.PEDIDO[:3] + ("to be in place before\\Nyou can turn one on.",)
        forma, _ = ok.achados(quebra, ok.CURTO)
        self.assertEqual(len(forma), 1)
        self.assertIn("00:23.16", forma[0])
        largo = ok.PEDIDO[:3] + (ok.PEDIDO[3] + ", and then the whole factory starts up by itself, every single time we ask it, and then it keeps going on and on",)
        forma, _ = ok.achados(largo, ok.CURTO)
        self.assertEqual(len(forma), 1)
        self.assertIn("largura livre", forma[0])
        pausa = ok.achados(("0:00:30.00", "0:00:30.90", "Fala960", "Then I will show you"), ("0:00:33.00", "0:00:34.50", "Fala960", "how it works"))
        self.assertEqual(len(pausa[1]), 1)
        self.rodar_todos(caso)

    def test_mutante_tela_parada_fora_da_legenda_e_mapa_sem_peca(self):
        sem_mudanca = test_parada.SemMudanca("test_no_limiar_de_6_s_passa_e_um_quadro_a_mais_reprova")
        self.assertEqual(sem_mudanca.primeira(test_parada.parado_com_legenda(6))["estado"], "ok")
        self.assertEqual(sem_mudanca.primeira(test_parada.parado_com_legenda(7))["estado"], "falha")
        legenda_sozinha = test_parada.quadros([(60, test_parada.troca_da_legenda)])
        self.assertEqual(sem_mudanca.primeira(legenda_sozinha)["estado"], "falha")
        dono_no_canto = test_parada.quadros([(60, lambda j: [(5, 13, 0.3)] if j % 5 == 0 else [])])
        self.assertEqual(sem_mudanca.primeira(dono_no_canto)["estado"], "ok")
        sem_peca = test_parada.SemPeca("test_no_limiar_de_12_s_passa")
        P = test_parada.parte()
        self.assertEqual(test_parada.medir(P, [test_parada.peca("mapa", 0, 12)], test_parada.entradas())["estado"], "ok")
        self.assertEqual(test_parada.medir(P, [test_parada.peca("mapa", 0, 13)], test_parada.entradas())["estado"], "aviso")
        zoom = sem_peca.mapa_com_zoom(60)
        self.assertEqual(test_parada.medir(P, zoom, test_parada.entradas(1))["estado"], "aviso")
        self.assertEqual(test_parada.medir(P, zoom, test_parada.entradas(1, 12, 24, 36, 48))["estado"], "ok")
        celulas = test_parada.Celulas("test_cada_quadro_e_comparado_com_o_anterior_e_nao_com_o_primeiro")
        self.assertEqual(float(celulas.lidos([0, 15, 30, 45, 60]).max()), 0.0)
        self.assertEqual(float(celulas.lidos([0, 0, 30]).max()), 1.0)
        self.rodar_todos(test_parada.Celulas, test_parada.SemMudanca, test_parada.SemPeca, test_parada.NoRelatorio)

    def test_mutante_mao_do_dono_cortada_em_reta(self):
        self.assertEqual(test_recorte.casos_errados(), [])
        self.rodar_todos(test_recorte.Recorte, test_recorte.Trechos, test_recorte.Quadros, test_recorte.Conferir, test_cinza.QuadrosEmCinza)

    def test_mutante_rosto_fora_do_lugar_no_fim_do_take(self):
        self.assertEqual(test_fim_de_take.casos_errados(), [])
        self.rodar_todos(test_fim_de_take.Medida, test_fim_de_take.Quadros, test_fim_de_take.Detectar, test_fim_de_take.Achar, test_fim_de_take.Conferir)

    def test_mutante_aceleracao_por_trecho_acima_do_teto_ou_toda_no_teto(self):
        caso = test_aceleracao.Trava("test_trechos_na_base_e_o_video_na_mesma_velocidade_passam")
        self.assertEqual(caso.estados([1.09, 1.3, 1.09], 1.16), ["ok", "ok"])
        self.assertEqual(caso.estados([1.09, 1.31, 1.09], 1.16), ["falha", "ok"])
        self.assertEqual(caso.estados([1.3, 1.3, 1.3], 1.3), ["falha", "ok"])
        self.assertEqual(caso.estados([1.09, 1.09, 1.09], 1.3), ["ok", "falha"])
        self.assertEqual(caso.estados([1.09, 1.3, 1.3], 1.22), ["falha", "ok"])
        self.assertEqual(caso.estados([1.09, 1.09, 1.3], 1.16), ["ok", "ok"])
        self.aceleracao_so_e_conferida_quando_o_grupo_fala_e_pedido()
        self.rodar_todos(test_aceleracao.Trava, montar_aceleracao.Velocidade, montar_aceleracao.NaLista, montar_aceleracao.ParaAMontagem, test_velocidade.Mapa, test_velocidade.NoFiltro)

    def aceleracao_so_e_conferida_quando_o_grupo_fala_e_pedido(self):
        feitas, c = chamadas_do_corte(lambda g: g == "fala")
        feitas["conferir_aceleracao"].assert_called_once_with(c)
        feitas, _ = chamadas_do_corte(lambda g: g == "som")
        feitas["conferir_aceleracao"].assert_not_called()
        feitas, _ = chamadas_do_corte(lambda g: g == "fala", parte=None)
        feitas["conferir_aceleracao"].assert_not_called()

    def emenda_so_e_conferida_com_a_lista_e_o_grupo_regras(self):
        feitas, c = chamadas_do_corte(lambda g: g == "regras")
        feitas["conferir_passadas"].assert_called_once_with(c, "imagem")
        for quer, parte in ((lambda g: g == "estilo", "lista"), (lambda g: g == "regras", None)):
            feitas, _ = chamadas_do_corte(quer, parte)
            feitas["conferir_passadas"].assert_not_called()

    def test_mutante_bloco_trocado_fora_da_pausa_ou_com_volume_sala_e_rosto_diferentes(self):
        self.assertEqual(passada.julgar_emenda(test_passada.medir()), [])
        for opcoes in ({"pausa": 60}, {"volume": 3.5}, {"sala": (-50.0, -40.0)}):
            self.assertEqual(len(passada.julgar_emenda(test_passada.medir(**opcoes))), 1, opcoes)
        rosto = test_passada.Enquadramento.ROSTO
        self.assertEqual(passada_imagem.julgar_rosto(rosto, rosto), [])
        self.assertEqual(len(passada_imagem.julgar_rosto(rosto, (rosto[0] + 40.0, rosto[1], rosto[2]))), 1)
        self.assertEqual(len(passada_imagem.julgar_rosto(rosto, (rosto[0], rosto[1], rosto[2] * 1.3))), 1)
        self.outra_gravacao_depois_do_ponto_e_troca_de_passada()
        self.rosto_do_lado_e_a_mediana_dos_quadros_e_nao_o_primeiro()
        self.emenda_so_e_conferida_com_a_lista_e_o_grupo_regras()
        self.trava_experimental_nao_muda_o_codigo_de_saida_e_diz_que_reprovaria()
        self.rodar_todos(test_passada.Passadas, test_passada.Enquadramento, test_passada.NoRelatorio)

    def outra_gravacao_depois_do_ponto_e_troca_de_passada(self):
        a, outra = test_passada.trecho("a", 10.0, 12.0), test_passada.trecho("b", 12.0, 14.0)
        self.assertTrue(passada.troca_de_passada(a, outra, 5.0))
        self.assertFalse(passada.troca_de_passada(a, test_passada.trecho("a", 12.0, 14.0), 5.0))

    def rosto_do_lado_e_a_mediana_dos_quadros_e_nao_o_primeiro(self):
        rosto = test_passada.Enquadramento.ROSTO
        ruim = (rosto[0] + 90.0, rosto[1], rosto[2])
        with mock.patch.object(passada_imagem, "quadros_do_lado", side_effect=lambda v, ts: [test_passada.np.zeros((360, 640), dtype=test_passada.np.uint8)] * len(ts)):
            for rostos in ([ruim, rosto, rosto], [rosto, ruim, ruim, rosto, rosto], [ruim, ruim, rosto, rosto, rosto]):
                achar = mock.Mock(side_effect=rostos)
                self.assertEqual(passada_imagem.rosto_do_lado("v.mp4", list(range(len(rostos))), "camera", achar), rosto)

    def trava_experimental_nao_muda_o_codigo_de_saida_e_diz_que_reprovaria(self):
        self.assertEqual(ROTULOS[EXPERIMENTAL], "experimental: reprovaria")
        rel = Relatorio()
        rel.trava_experimental("regras", "x", ["defeito"], "ok")
        self.assertIn("experimental: reprovaria", principal.texto_do_relatorio(rel, "v.mp4"))
        with tempfile.NamedTemporaryFile(suffix=".mp4") as video:
            args = SimpleNamespace(congelar=False, video=video.name, parte=None, prosodia=None, legendas=None, aprovado=None, soltas=None, raiz=".", comando_montar=None, so="regras",
                                   ouvido=None, trechos=None, threads=2, relatorio=None, saida=None)
            for estado, codigo in (("experimental", 0), ("falha", 1)):
                rel = Relatorio()
                rel.anotar("regras", "x", (estado, "t", ["d"]))
                with mock.patch.object(principal, "conferir", return_value=rel):
                    self.assertEqual(uso.comando(args, lambda texto, fluxo: None), codigo)

    def test_mutante_fundo_diferente_do_mapa_num_painel_de_motion(self):
        caso = test_fundo.FundoUnico("test_painel_de_nivel_16_por_1_s_num_mapa_de_12_reprova")
        for reprova in ([test_fundo.com_painel(16)] * 10, [test_fundo.moldura(16)] * 10, [test_fundo.com_painel(26)] * 10, [test_fundo.com_painel(6)] * 10, [test_fundo.com_halo(16, 14)] * 10):
            self.assertEqual(caso.conferir(reprova)["estado"], "aviso")
        passam = ([test_fundo.com_painel(12)] * 10, [test_fundo.com_painel(13)] * 10, [test_fundo.com_painel(16, (50, 50, 400, 300))] * 10, [test_fundo.com_painel(16)] + [test_fundo.mapa()] * 9)
        passam += ([test_fundo.com_painel(16, (400, 300, 1500, 760))] * 10, [test_fundo.com_painel(5)] * 10, [test_fundo.com_halo(30, 21)] * 10, [test_fundo.com_halo(16, 200)] * 10, [test_fundo.em_pedacos(16)] * 10)
        for passa in passam:
            self.assertEqual(caso.conferir(passa)["estado"], "ok")
        self.rodar_todos(test_fundo.FundoUnico)

    def test_mutante_revelacao_com_fantasma_apagado_que_clareia(self):
        caso = test_revelacao.Fantasma("test_texto_apagado_por_2_s_que_depois_sobe_a_200_reprova")
        self.assertEqual(caso.conferir(caso.achar(20, 5))["estado"], "experimental")
        self.assertEqual(len(caso.achar(20, 5, fracao=0.3)), 1)
        self.assertEqual(len(caso.achar(20, 5, nivel=55, nivel_depois=115)), 1)
        for sem_achado in (caso.achar(5, 5), caso.achar(20, 5, nivel_depois=40), caso.achar(20, 2, espera=105), caso.achar(20, 5, fracao=0.2), caso.achar(20, 5, nivel=55, nivel_depois=114)):
            self.assertEqual(sem_achado, [])
        self.assertTrue(test_revelacao.fantasma.experimental())
        self.rodar_todos(test_revelacao.Fantasma)

    def test_mutante_cursor_do_mouse_no_mapa(self):
        caso = test_revelacao.Cursor("test_a_seta_pintada_num_quadro_de_mapa_reprova")
        mapa, seta = test_revelacao.mapa(), test_revelacao.seta
        self.assertEqual(caso.conferir([mapa] * 3 + [seta()] * 3)["estado"], "falha")
        self.assertEqual(caso.conferir([mapa] * 3)["estado"], "ok")
        self.assertEqual(caso.conferir([seta(forma=test_revelacao.seta_deslocada(1))] * 3)["estado"], "falha")
        for passa in ([seta(forma=test_revelacao.modelo()[:, ::-1].copy())] * 3, [seta(forma=test_revelacao.seta_deslocada(2))] * 3):
            self.assertEqual(caso.conferir(passa)["estado"], "ok")
        self.assertEqual(test_revelacao.varrer([mapa] * 3 + [seta(test_revelacao.degrade())] * 3)["setas"], [])
        with test_revelacao.patch.dict(test_revelacao.LIMITES["cursor"], quadros_nenhum=3):
            self.assertEqual(caso.conferir([seta()] * 3)["estado"], "ok")
            self.assertEqual(caso.conferir([seta()] * 4)["estado"], "falha")
        self.assertEqual(test_revelacao.cursor.trechos_da_seta([(0, 0), (5, 0)], 10), [(0.0, 0.6)])
        self.assertEqual(len(test_revelacao.cursor.trechos_da_seta([(0, 0), (6, 0)], 10)), 2)
        self.rodar_todos(test_revelacao.Cursor)

    def test_mutante_pausa_curta_depois_da_ancora_ou_da_piada(self):
        conferir, com_pausa = test_pausa.conferir, test_pausa.com_pausa
        self.assertEqual(conferir(com_pausa(0.5))["estado"], "ok")
        self.assertEqual(conferir(com_pausa(0.3))["estado"], "falha")
        self.assertEqual(conferir(com_pausa(0.3), marcas=[(2, "piada", "the repo is.")])["estado"], "falha")
        self.rodar_todos(test_pausa.PausaDepoisDaAncora)

    def test_mutante_cena_de_mapa_so_com_revelacao_ou_so_com_motion(self):
        cena, avaliar = test_mapa_e_motion.cena, test_mapa_e_motion.avaliar
        self.assertEqual(avaliar({2: cena()})[0], [])
        self.assertEqual(len(avaliar({2: cena(motions=())})[0]), 1)
        self.assertEqual(len(avaliar({2: cena(revelacao=0)})[0]), 1)
        self.assertEqual(avaliar({2: cena(motions=())}, removidas=["mapa-e-motion/cena-2"])[0], [])
        self.assertEqual(len(avaliar({2: cena(cheio=0.42)})[0]), 1)
        self.assertEqual(avaliar({2: cena(cheio=0.38)})[0], [])
        self.rodar_todos(test_mapa_e_motion.Cenas, test_mapa_e_motion.NoVideo, test_mapa_e_motion.DoPlano, test_mapa_e_motion.Conferir)
