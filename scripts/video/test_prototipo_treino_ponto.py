import unittest
from unittest import mock

from scripts.video.limiares import LIMIARES
from scripts.video.prototipo_treino import comparar, config, curva, divergencia, escuta, referencia


def do_modelo(texto, inicio, fim, **medidas):
    return {
        "t": texto, "forma": texto.lower().strip(".,?"), "inicio": inicio, "fim": fim, "tom_st": medidas.get("tom_st", 0.0),
        "saiu_forte": medidas.get("forte", False), "proeminencia": {"altura": medidas.get("altura", 0.0)},
    }


def sua(inicio, fim, **medidas):
    return {
        "estado": medidas.get("estado", "clara"), "inicio": inicio, "fim": fim, "tom_st": medidas.get("tom_st", 0.0),
        "forte": medidas.get("forte", False), "proeminencia": {"altura": medidas.get("altura", 0.0)},
    }


def em_fila(duracoes, tons, fabrica):
    palavras, t = [], 0.0
    for k, (duracao, tom) in enumerate(zip(duracoes, tons)):
        palavras.append(fabrica(k, t, t + duracao, tom))
        t += duracao + 0.05
    return palavras


def modelo_de(duracoes, tons):
    return em_fila(duracoes, tons, lambda k, inicio, fim, tom: do_modelo(f"p{k}", inicio, fim, tom_st=tom))


def voz_de(duracoes, tons):
    return em_fila(duracoes, tons, lambda k, inicio, fim, tom: sua(inicio, fim, tom_st=tom))


IGUAIS = [0.2, 0.2, 0.2, 0.2]
PLANO = [0.0, 0.0, 0.0, 0.0]
TOM_PERTO, TOM_LONGE = LIMIARES["faixa_de_tom"]["amarela_st"], LIMIARES["faixa_de_tom"]["verde_st"]
TEMPO_PERTO, TEMPO_LONGE = LIMIARES["pausas"]["entre_blocos_s"], LIMIARES["pausas"]["dentro_do_bloco_s"]


class Marcador(unittest.TestCase):
    def test_tom_fora_do_modelo_e_marcado_com_o_tamanho_da_diferenca(self):
        marcas = divergencia.marcar(modelo_de(IGUAIS, PLANO), voz_de(IGUAIS, [0.0, 0.0, 6.0, 0.0]))
        self.assertEqual(marcas[2]["tom"], {"d": 4.5, "grau": 2, "voce": 4.5, "modelo": 0.0})
        self.assertEqual([m for k, m in enumerate(marcas) if k != 2], [{}, {}, {}])

    def test_tom_perto_e_longe_saem_dos_limiares_do_repo(self):
        for diferenca, grau in ((TOM_PERTO - 0.2, None), (TOM_PERTO + 0.2, 1), (TOM_LONGE + 0.2, 2)):
            suas = voz_de([0.2] * 8, [diferenca * 8 / 7] + [0.0] * 7)
            marca = divergencia.marcar(modelo_de([0.2] * 8, [0.0] * 8), suas)[0].get("tom")
            self.assertEqual(marca and marca["grau"], grau, diferenca)

    def test_palavra_esticada_e_marcada_na_duracao_com_quantas_vezes(self):
        marcas = divergencia.marcar(modelo_de(IGUAIS, PLANO), voz_de([0.24, 0.24, 0.24, 0.72], PLANO))
        self.assertEqual(marcas[3]["duracao"], {"d": 0.36, "grau": 2, "vezes": 2.0, "voce": 0.72, "modelo": 0.36})
        self.assertEqual(marcas[:3], [{}, {}, {}])

    def test_forca_que_o_modelo_da_e_voce_nao_e_marcada_como_faltou(self):
        modelo = [do_modelo("the", 0.0, 0.2), do_modelo("Chrome", 0.2, 0.6, forte=True, altura=2.4), do_modelo("extension.", 0.7, 1.2)]
        suas = [sua(0.0, 0.2), sua(0.2, 0.6, altura=0.3), sua(0.7, 1.2, forte=True, altura=3.0)]
        marcas = divergencia.marcar(modelo, suas)
        self.assertEqual(marcas[1]["forca"], {"tipo": "faltou", "d": -2.1, "grau": 2})
        self.assertEqual(marcas[2]["forca"], {"tipo": "a_mais", "d": 3.0, "grau": 2})
        self.assertNotIn("forca", marcas[0])

    def test_anexar_grava_a_marca_em_cada_palavra_de_cada_frase_do_ponto(self):
        frases = {"f1": {"palavras": modelo_de(IGUAIS, PLANO)}, "f2": {"palavras": modelo_de(IGUAIS, PLANO)}}
        partes = [
            {"frase": "f1", "de": 0, "ate": 4, "palavras": voz_de(IGUAIS, [0.0, 0.0, 6.0, 0.0])},
            {"frase": "f2", "de": 0, "ate": 4, "palavras": voz_de([0.25, 0.25, 0.25, 0.75], PLANO)},
        ]
        tentativa = divergencia.anexar({"ponto": "p1", "frases": partes}, frases)
        achadas = [[sorted(p["diverge"]) for p in parte["palavras"]] for parte in tentativa["frases"]]
        self.assertEqual(achadas, [[[], [], ["tom"], []], [[], [], [], ["duracao"]]])


class SemAMarcacao(unittest.TestCase):
    MUTANTES = {
        "nenhuma diferença de tom ou de duração conta": lambda: mock.patch.object(divergencia, "grau", lambda *a: 0),
        "a força deixa de ser comparada": lambda: mock.patch.object(divergencia, "forca_da_palavra", lambda *a: None),
        "a marca não é mais anexada à palavra": lambda: mock.patch.object(divergencia, "marcar", lambda modelo, ditas: [{} for _ in ditas]),
    }

    def rodar(self):
        resultado = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromTestCase(Marcador).run(resultado)
        return resultado

    def test_sem_mutante_o_teste_do_marcador_passa(self):
        resultado = self.rodar()
        self.assertEqual((resultado.testsRun > 0, resultado.failures, resultado.errors), (True, [], []))

    def test_tirar_a_marcacao_faz_o_teste_do_marcador_reprovar(self):
        for nome, mutante in self.MUTANTES.items():
            with mutante():
                resultado = self.rodar()
            self.assertTrue(resultado.failures or resultado.errors, nome)


class Divergencia(unittest.TestCase):
    def test_voz_mais_grave_com_o_mesmo_desenho_nao_diverge(self):
        marcas = divergencia.marcar(modelo_de(IGUAIS, [0.0, 2.0, 5.0, -1.0]), voz_de(IGUAIS, [-7.0, -5.0, -2.0, -8.0]))
        self.assertEqual(marcas, [{}, {}, {}, {}])

    def test_fala_mais_lenta_por_igual_nao_diverge_na_duracao(self):
        self.assertEqual(divergencia.marcar(modelo_de(IGUAIS, PLANO), voz_de([0.5] * 4, PLANO)), [{}, {}, {}, {}])

    def test_com_poucas_palavras_a_duracao_e_comparada_sem_ajuste_de_ritmo(self):
        marcas = divergencia.marcar(modelo_de([0.2, 0.2], PLANO), voz_de([0.6, 0.6], PLANO))
        self.assertEqual([m["duracao"]["d"] for m in marcas], [0.4, 0.4])

    def test_palavra_que_nao_foi_ouvida_nao_e_comparada(self):
        suas = voz_de(IGUAIS, [0.0, 0.0, 9.0, 0.0])
        suas[2] = {"t": "p2", "estado": "faltou"}
        self.assertEqual(divergencia.marcar(modelo_de(IGUAIS, PLANO), suas), [{}, {}, {}, {}])
        suas[2] = sua(0.5, 0.7, tom_st=9.0, estado="trocada")
        self.assertEqual(divergencia.marcar(modelo_de(IGUAIS, PLANO), suas)[2], {})

    def test_os_limiares_sao_os_de_prosodia_limiares_json(self):
        usados = divergencia.LIMIARES_USADOS
        self.assertEqual(usados["tom_st"], [TOM_PERTO, TOM_LONGE])
        self.assertEqual(usados["duracao_s"], [TEMPO_PERTO, TEMPO_LONGE])
        self.assertEqual(usados["pares_minimos"], LIMIARES["alinhamento"]["palavras_minimas"])
        self.assertEqual(usados["forca"]["altura_acima_da_linha_st"], LIMIARES["forte"]["altura_acima_da_linha_st"])

    def test_mudar_o_limiar_muda_a_marca(self):
        suas = voz_de(IGUAIS, [0.0, 0.0, 6.0, 0.0])
        with mock.patch.object(divergencia, "TOM", {"amarela_st": 5.0, "verde_st": 9.0}):
            self.assertEqual(divergencia.marcar(modelo_de(IGUAIS, PLANO), suas), [{}, {}, {}, {}])
        with mock.patch.object(divergencia, "TOM", {"amarela_st": 1.0, "verde_st": 9.0}):
            graus = [m.get("tom", {}).get("grau") for m in divergencia.marcar(modelo_de(IGUAIS, PLANO), suas)]
        self.assertEqual(graus, [1, 1, 1, 1])

    def test_anexar_no_trecho_compara_com_as_palavras_do_trecho(self):
        frases = {"f1": {"palavras": modelo_de([0.2] * 6, [0.0, 0.0, 0.0, 0.0, 6.0, 0.0])}}
        tentativa = {"frase": "f1", "de": 3, "ate": 6, "palavras": voz_de([0.2] * 3, [0.0, 6.0, 0.0])}
        self.assertEqual([p["diverge"] for p in divergencia.anexar(tentativa, frases)["palavras"]], [{}, {}, {}])

    def test_tentativa_de_frase_que_saiu_do_roteiro_fica_como_esta(self):
        tentativa = {"frase": "outra", "de": 0, "ate": 1, "palavras": [sua(0.0, 0.2)]}
        self.assertNotIn("diverge", divergencia.anexar(tentativa, {})["palavras"][0])


def frase_de(identidade, texto):
    palavras = [{"t": t, "forma": t.lower().strip(".,?")} for t in texto.split()]
    return {"id": identidade, "texto": texto, "palavras": palavras}


def ditas_de(texto):
    return [{"palavra": t, "inicio": k * 0.4, "fim": k * 0.4 + 0.3, "certeza": 0.9} for k, t in enumerate(texto.split())]


PONTO = {"id": "c9-p1", "frases": [frase_de("f1", "the Chrome extension."), frase_de("f2", "Here on the left.")]}


def frase_falsa(ditas, curvas, frase, faixa):
    return {"frase": frase["id"], "faixa": faixa, "ouvido": " ".join(p["palavra"] for p in ditas), "voce": {"cor": "verde"} if ditas else None}


class PontoInteiro(unittest.TestCase):
    def fatias(self, texto):
        return [" ".join(p["palavra"] for p in fatia) for fatia in comparar.fatias(PONTO["frases"], ditas_de(texto))]

    def test_a_gravacao_do_ponto_e_fatiada_por_frase_pelas_palavras(self):
        self.assertEqual(self.fatias("the Chrome extension. Here on the left."), ["the Chrome extension.", "Here on the left."])

    def test_o_que_veio_antes_da_primeira_palavra_fica_com_a_primeira_frase(self):
        self.assertEqual(self.fatias("okay the Chrome extension. Here on the left."), ["okay the Chrome extension.", "Here on the left."])

    def test_palavra_errada_no_meio_fica_na_frase_em_que_foi_dita(self):
        self.assertEqual(self.fatias("the Crow extension. Here in the left."), ["the Crow extension.", "Here in the left."])

    def test_frase_que_nao_foi_dita_fica_vazia_e_a_outra_leva_tudo(self):
        self.assertEqual(self.fatias("Here on the left."), ["", "Here on the left."])
        self.assertEqual(self.fatias("the Chrome extension."), ["the Chrome extension.", ""])

    def test_as_medidas_do_ponto_saem_por_frase_inteira(self):
        with mock.patch.object(comparar, "da_frase", frase_falsa):
            lido = comparar.comparar(ditas_de("the Chrome extension. Here on the left."), {}, {"ponto": PONTO})
        self.assertEqual((lido["ponto"], lido["frase"], lido["aviso"]), ("c9-p1", None, None))
        self.assertEqual(lido["texto"], "the Chrome extension. Here on the left.")
        self.assertEqual([(f["frase"], f["faixa"], f["ouvido"]) for f in lido["frases"]], [("f1", (0, 3), "the Chrome extension."), ("f2", (0, 4), "Here on the left.")])

    def test_frase_do_ponto_sem_medida_vira_aviso(self):
        with mock.patch.object(comparar, "da_frase", frase_falsa):
            lido = comparar.comparar(ditas_de("the Chrome extension."), {}, {"ponto": PONTO})
        self.assertEqual(lido["aviso"], "1 de 2 frases do ponto ficaram sem medida de prosódia")

    def test_pedido_de_frase_continua_indo_para_a_frase(self):
        with mock.patch.object(comparar, "da_frase", frase_falsa):
            lido = comparar.comparar(ditas_de("Chrome extension."), {}, {"frase": PONTO["frases"][0], "faixa": (1, 3)})
        self.assertEqual((lido["frase"], lido["faixa"]), ("f1", (1, 3)))

    def test_o_contorno_de_cada_frase_e_o_pedaco_dela_na_gravacao(self):
        tempos = [round(i * 0.01, 3) for i in range(300)]
        curvas = {"tom_t": tempos, "tom_hz": [100.0] * 100 + [200.0] * 200}
        parte = {"inicio": 1.5, "fim": 2.0, "tom_base_hz": 200.0}
        desenho = escuta.contorno_da_parte(curvas, parte)
        folga = config.FOLGA_DA_VOZ_S
        self.assertEqual((desenho["inicio"], desenho["fim"], desenho["base_hz"]), (round(1.5 - folga, 3), round(2.0 + folga, 3), 200.0))
        self.assertEqual({st for _, st in desenho["pontos"]}, {0.0})

    def test_frase_que_nao_foi_ouvida_fica_sem_contorno(self):
        self.assertEqual(escuta.contorno_da_parte({"tom_t": [0.0], "tom_hz": [100.0]}, {"inicio": None, "fim": None})["pontos"], [])

    def test_contorno_recortado_fora_da_voz_vem_vazio(self):
        curvas = {"tom_t": [round(i * 0.01, 3) for i in range(50)], "tom_hz": [100.0] * 50}
        self.assertEqual(curva.contorno(curvas, None, 2.0, 3.0)["pontos"], [])

    def test_a_cena_12_entra_com_as_outras(self):
        self.assertEqual(config.CENAS, (9, 10, 11, 12))


class ForcaDoModelo(unittest.TestCase):
    def test_cada_palavra_do_modelo_leva_se_saiu_forte_e_quanto(self):
        palavras = [{"t": "the"}, {"t": "Chrome"}]
        fortes = mock.patch.object(referencia.enfase, "saiu_forte", lambda lista, i: i == 1)
        alturas = mock.patch.object(divergencia, "proeminencia", lambda lista, i: {"altura": float(i)})
        with fortes, alturas:
            referencia.com_forca(palavras)
        self.assertEqual([(p["saiu_forte"], p["proeminencia"]) for p in palavras], [(False, {"altura": 0.0}), (True, {"altura": 1.0})])


if __name__ == "__main__":
    unittest.main()
