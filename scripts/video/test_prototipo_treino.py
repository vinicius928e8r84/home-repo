import os
import tempfile
import unittest
from unittest import mock

from scripts.video import audio, transcricao
from scripts.video.prototipo_treino import comparar, config, curva, escuta, referencia


def curvas_de(tom_hz, passo=0.01):
    tempos = [round(i * passo, 3) for i in range(len(tom_hz))]
    return {"tom_t": tempos, "tom_hz": list(tom_hz), "energia_t": tempos, "energia_db": [60.0] * len(tom_hz)}


def palavra(texto, inicio, fim):
    return {"t": texto, "forma": texto.lower().strip(".,?"), "inicio": inicio, "fim": fim}


FRASE = {
    "id": "c9-p1-f1", "fortes": [1], "pausas": [1], "mapa": {"entonacao": "desce"},
    "palavras": [palavra("the", 0.0, 0.2), palavra("Chrome", 0.2, 0.6), palavra("extension.", 1.0, 1.6)],
}


def dita(texto, inicio, certeza=0.9):
    return {"palavra": texto, "inicio": inicio, "fim": inicio + 0.3, "certeza": certeza}


class Curva(unittest.TestCase):
    def test_trecho_vozeado_curto_some_e_o_longo_fica(self):
        tom = [0, 200, 200, 0, *([150] * 8), 0]
        self.assertEqual(curva.sem_trechos_curtos(tom), [0, 0, 0, 0, *([150] * 8), 0])

    def test_alisar_tira_o_salto_de_um_quadro_sem_vozear_o_silencio(self):
        self.assertEqual(curva.alisado([100, 100, 100, 300, 100, 100, 100, 0]), [100.0] * 7 + [0.0])

    def test_semitons_uma_oitava_acima_da_base_sao_doze(self):
        self.assertEqual(curva.semitons(200, 100), 12.0)

    def test_contorno_marca_onde_a_voz_comeca_e_acaba(self):
        desenho = curva.contorno(curvas_de([0] * 10 + [100] * 20 + [200] * 20 + [0] * 5), 200)
        self.assertEqual((desenho["inicio"], desenho["fim"]), (0.1, 0.49))
        self.assertEqual((desenho["pontos"][0][1], desenho["pontos"][-1][1]), (-12.0, 0.0))
        self.assertLessEqual(len(desenho["pontos"]), config.PONTOS_DO_CONTORNO)

    def test_contorno_sem_voz_vem_vazio(self):
        self.assertEqual(curva.contorno(curvas_de([0] * 30))["pontos"], [])

    def test_semelhanca_e_a_correlacao_dos_pares_medidos(self):
        self.assertEqual(curva.semelhanca([1, 2, None, 3, 4], [2, 4, 9, 6, 8]), {"r": 1.0, "n": 4})
        self.assertEqual(curva.semelhanca([1, 2, 3], [3, 2, 1])["r"], -1.0)

    def test_semelhanca_com_menos_de_tres_pares_nao_e_medida(self):
        self.assertIsNone(curva.semelhanca([1, 2, None], [2, 4, 6]))


class Referencia(unittest.TestCase):
    def test_marcas_que_nao_batem_com_o_texto_sao_recusadas(self):
        with self.assertRaises(referencia.ErroDeReferencia):
            referencia.palavras_do_texto("the Chrome extension.", [{"t": "the", "ini": 0, "fim": 0.2}])

    def test_cortes_dao_um_ponto_a_mais_que_as_palavras_com_folga_nas_pontas(self):
        palavras = [palavra("on", 0.5, 0.7), palavra("my", 0.75, 0.9), palavra("repo,", 1.0, 1.4)]
        cortes = referencia.cortes(curvas_de([0] * 200), palavras, 1.45)
        self.assertEqual(len(cortes), 4)
        self.assertEqual((cortes[0], cortes[-1]), (0.38, 1.45))
        self.assertEqual(cortes, sorted(cortes))

    def test_o_corte_cai_no_quadro_mais_fraco_entre_as_duas_palavras(self):
        curvas = curvas_de([0] * 100)
        curvas["energia_db"][40] = 20.0
        self.assertEqual(referencia.vale(curvas, 0.3, 0.6, 0.45), 0.4)

    def test_pausa_e_bloco_saem_do_silencio_entre_as_palavras(self):
        self.assertEqual(referencia.pausas(FRASE["palavras"]), [1])
        self.assertEqual(referencia.blocos(FRASE["palavras"]), ["the Chrome", "extension."])


class Comparar(unittest.TestCase):
    def test_faixa_so_vale_dentro_da_frase(self):
        self.assertTrue(comparar.faixa_valida(FRASE, 1, 3))
        for de, ate in ((2, 2), (0, 4), (-1, 2), (None, 2)):
            self.assertFalse(comparar.faixa_valida(FRASE, de, ate))

    def test_trecho_do_meio_nao_espera_a_entonacao_do_fim(self):
        self.assertIsNone(comparar.entrada_do_trecho(FRASE, 0, 2)["entonacao"])
        inteiro = comparar.entrada_do_trecho(FRASE, 0, 3)
        self.assertEqual((inteiro["entonacao"], inteiro["forte"], inteiro["blocos"]), ("desce", ["chrome"], ["the Chrome", "extension."]))

    def test_o_trecho_so_leva_as_fortes_e_as_pausas_que_caem_dentro_dele(self):
        entrada = comparar.entrada_do_trecho(FRASE, 2, 3)
        self.assertEqual((entrada["frase"], entrada["forte"], entrada["blocos"]), ("extension.", [], ["extension."]))

    def test_ok_conta_como_okay(self):
        self.assertEqual(comparar.forma_dita({"palavra": "Ok,"}), "okay")

    def test_palavra_ouvida_com_pouca_certeza_fica_fraca(self):
        alvo = FRASE["palavras"][2]
        self.assertEqual(comparar.palavra_comparada(alvo, (0, 1), [dita("extension.", 0.1, 0.3)])["estado"], "fraca")

    def test_palavra_nao_ouvida_faltou_e_a_ouvida_diferente_e_trocada(self):
        alvo = FRASE["palavras"][1]
        self.assertEqual(comparar.palavra_comparada(alvo, None, []), {"t": "Chrome", "estado": "faltou"})
        trocada = comparar.palavra_comparada(alvo, (0, 1), [dita("crow", 0.1)])
        self.assertEqual((trocada["estado"], trocada["dito"]), ("trocada", "crow"))

    def test_duas_palavras_que_o_whisper_colou_nao_contam_como_trocadas(self):
        alvo = [palavra("my", 0, 0.1), palavra("real", 0.1, 0.3)]
        ditas = [dita("myreal", 0.0)]
        palavras = [comparar.palavra_comparada(a, (0, 1), ditas) for a in alvo]
        soltas = comparar.soltar_coladas(alvo, palavras, ditas)
        self.assertEqual([(p["estado"], p["colada"]) for p in soltas], [("clara", True), ("clara", True)])

    def test_palavra_a_mais_e_a_que_nao_casou_com_nenhuma_do_trecho(self):
        self.assertEqual(comparar.a_mais([(0, 1), None, (2, 3)], [dita("a", 0), dita("um", 1), dita("b", 2)]), ["um"])

    def test_pausa_dita_ignora_a_palavra_que_faltou(self):
        palavras = [{"inicio": 0, "fim": 0.3}, {"t": "x", "estado": "faltou"}, {"inicio": 1.0, "fim": 1.2}, {"inicio": 1.6, "fim": 1.9}]
        self.assertEqual(comparar.pausas_ditas(palavras), [2])


class Fila(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        remendo = mock.patch.object(config, "PASTA", pasta.name)
        remendo.start()
        self.addCleanup(remendo.stop)
        self.pedido = {"id": "t1", "quando": "agora", "gravacao": os.path.join(pasta.name, "t1.webm")}

    def test_tentativa_medida_fica_pronta_guardada_e_com_a_previa_no_caminho(self):
        vistos = []

        def medir_uma(motor, pedido, ao_ter_previa):
            ao_ter_previa({"pontos": [[0, 1]]})
            vistos.append(dict(fila.estados["t1"]))
            return {"frase": "c9-p1-f1", "ouvido": "ok"}

        fila = escuta.Fila(carregar=lambda threads: "motor", medir_uma=medir_uma)
        fila.motor = "motor"
        fila.pedir(self.pedido)
        self.assertEqual(fila.estado("t1")["estado"], "na fila")
        fila.atender(fila.pedidos.get())
        self.assertEqual((vistos[0]["estado"], vistos[0]["previa"]), ("medindo", {"pontos": [[0, 1]]}))
        estado = fila.estado("t1")
        self.assertEqual((estado["estado"], estado["resultado"]["arquivo"], estado["modelo_pronto"]), ("pronto", "t1.webm", True))
        self.assertIn("costuma_s", estado)
        self.assertEqual([t["id"] for t in escuta.guardadas()], ["t1"])

    def test_gravacao_ilegivel_vira_erro_dito_e_nao_e_guardada(self):
        def medir_uma(motor, pedido, ao_ter_previa):
            raise audio.ErroDeAudio("o ffmpeg não leu a gravação")

        fila = escuta.Fila(carregar=lambda threads: "motor", medir_uma=medir_uma)
        fila.atender(self.pedido)
        self.assertEqual(fila.estado("t1")["erro"], "o ffmpeg não leu a gravação")
        self.assertEqual(escuta.guardadas(), [])

    def test_sem_o_modelo_a_tentativa_diz_o_que_falta(self):
        def sem_modelo(threads):
            raise transcricao.ErroDeTranscricao("o modelo não está no cache local")

        fila = escuta.Fila(carregar=sem_modelo, medir_uma=lambda *a: self.fail("não era para medir"))
        fila.atender(self.pedido)
        self.assertEqual(fila.estado("t1"), {"estado": "erro", "erro": "o modelo não está no cache local", "modelo_pronto": False})

    def test_mutante_whisper_carregado_antes_da_primeira_tentativa_reprova(self):
        carregados = []
        fila = escuta.Fila(carregar=lambda threads: carregados.append(1) or "motor", medir_uma=lambda *a: {"frase": "c9-p1-f1"})
        self.assertEqual((carregados, fila.motor), ([], None))
        fila.atender(self.pedido)
        fila.atender(self.pedido)
        self.assertEqual(len(carregados), 1)
        fila.soltar()
        self.assertIsNone(fila.motor)

    def test_tentativa_que_nao_existe_nao_tem_estado(self):
        self.assertIsNone(escuta.Fila().estado("outra"))


if __name__ == "__main__":
    unittest.main()
