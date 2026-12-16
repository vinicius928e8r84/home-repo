import unittest

from scripts.video import prosodia

TEXTO = "the callers are the files that use it"
ENTRADA = {
    "frase": "The callers are the files that use it.", "forte": ["callers"],
    "blocos": ["The callers are", "the files that use it."], "entonacao": "desce", "intencao": "segura",
}
BOM = {
    "forte": {"ok": 1, "de": 1}, "pausas": {"n": 2, "no_lugar": 2}, "contorno": {"dito": "desce", "esperado": "desce"},
    "tom_faixa_st": 6.0, "ppm": 150,
}


def fala(forte, pausa=0.3, **por_palavra):
    base = {"tom_hz": 120.0, "tom_max_hz": 120.0, "energia_max_db": 60.0, "duracao_s": 0.25, "tom_ini_hz": 120.0, "tom_fim_hz": 120.0}
    palavras = []
    for i, texto in enumerate(TEXTO.split()):
        medidas = {**base, **(forte if texto == "callers" else {}), **por_palavra.get(texto, {})}
        inicio = i * 0.4 + (pausa if i > 2 else 0)
        palavras.append({"palavra": texto, "inicio": inicio, "fim": inicio + 0.25, **medidas})
    return palavras


MARCADA = {"tom_hz": 180.0, "tom_max_hz": 180.0, "energia_max_db": 70.0, "duracao_s": 0.4}
DESCE = {"tom_ini_hz": 130.0, "tom_fim_hz": 100.0}


class Notas(unittest.TestCase):
    def test_forte_pela_parte_que_saiu(self):
        self.assertEqual([prosodia.nota_de_forte({"ok": o, "de": 2}) for o in (2, 1, 0)], [0, 1, 2])

    def test_faixa_de_tom_pelos_dois_limites(self):
        self.assertEqual([prosodia.nota_de_faixa(f) for f in (6.0, 3.0, 1.0)], [0, 1, 2])

    def test_pausas_pela_parte_que_caiu_no_lugar(self):
        self.assertEqual([prosodia.nota_de_pausas({"n": 4, "no_lugar": k}) for k in (4, 2, 1)], [0, 1, 2])

    def test_contorno_certo_reto_e_contrario(self):
        casos = [("desce", 0), ("plano", 1), ("sobe", 2)]
        self.assertEqual([prosodia.nota_de_contorno({"dito": d, "esperado": "desce"}) for d, _ in casos], [0, 1, 2])

    def test_ritmo_pelas_duas_faixas(self):
        self.assertEqual([prosodia.nota_de_ritmo(p) for p in (150, 125, 100, 190, 250)], [0, 1, 2, 1, 2])


class Cor(unittest.TestCase):
    def test_tudo_certo_e_verde(self):
        self.assertEqual(prosodia.cor_da_frase(BOM), (0, "verde"))

    def test_uma_falha_feia_e_amarela(self):
        self.assertEqual(prosodia.cor_da_frase({**BOM, "forte": {"ok": 0, "de": 1}}), (2, "amarela"))

    def test_forte_perdida_com_voz_reta_e_vermelha(self):
        achatada = {**BOM, "forte": {"ok": 0, "de": 1}, "tom_faixa_st": 0.0, "contorno": {"dito": "plano", "esperado": "desce"}}
        self.assertEqual(prosodia.cor_da_frase(achatada), (5, "vermelha"))

    def test_medida_que_falta_nao_pesa(self):
        self.assertEqual(prosodia.cor_da_frase({**BOM, "pausas": None, "contorno": None}), (0, "verde"))

    def test_sem_nenhuma_medida_nao_tem_cor(self):
        self.assertEqual(prosodia.cor_da_frase({c: None for c in BOM}), (None, None))


class Avaliar(unittest.TestCase):
    def test_frase_do_mapa_sai_com_as_cinco_medidas_e_a_cor(self):
        frase = prosodia.avaliar(fala(MARCADA, it=DESCE), [ENTRADA])[0]
        self.assertEqual(frase["forte"], {"ok": 1, "de": 1})
        self.assertEqual(frase["contorno"], {"dito": "desce", "esperado": "desce"})
        self.assertEqual((frase["cor"], frase["pontos"]), ("verde", 0))
        self.assertEqual((frase["inicio"], frase["fim"], frase["achado"]), (0.0, 3.35, 1.0))

    def test_voz_sem_destaque_nem_variacao_nem_queda_fica_vermelha(self):
        frase = prosodia.avaliar(fala({}), [ENTRADA])[0]
        self.assertEqual(frase["forte"], {"ok": 0, "de": 1})
        self.assertEqual(frase["cor"], "vermelha")

    def test_frase_do_mapa_que_nao_foi_dita_fica_de_fora(self):
        outra = {**ENTRADA, "frase": "Delete it and the callers call the next one."}
        self.assertEqual(prosodia.avaliar(fala(MARCADA), [outra]), [])

    def test_entrada_sem_frase_ou_que_nao_e_objeto_e_ignorada(self):
        self.assertEqual(prosodia.avaliar(fala(MARCADA), [{"forte": ["x"]}, "texto", None]), [])

    def test_palavras_sem_medida_de_tom_dizem_o_motivo_e_nao_quebram(self):
        sem = [{k: v for k, v in p.items() if k not in ("tom_hz", "tom_max_hz", "tom_ini_hz", "tom_fim_hz")} for p in fala({})]
        frase = prosodia.avaliar(sem, [ENTRADA])[0]
        self.assertIsNone(frase["forte"])
        self.assertIn("forte", frase["notas"])
        self.assertIn("tom_faixa_st", frase["notas"])


class Agregar(unittest.TestCase):
    def frases(self):
        verde = prosodia.avaliar(fala(MARCADA, it=DESCE), [ENTRADA])
        vermelha = prosodia.avaliar(fala({}), [ENTRADA])
        return verde + vermelha

    def test_conta_cada_cor_e_as_partes(self):
        agregado = prosodia.agregar(self.frases())
        self.assertEqual(agregado["prosodia"], ({"verde": 1, "amarela": 0, "vermelha": 1}, None))
        self.assertEqual(agregado["enfase_pct"], (50, None))
        self.assertEqual(agregado["contorno_pct"], (50, None))

    def test_sem_frase_achada_tudo_fica_nulo_com_o_motivo(self):
        agregado = prosodia.agregar([])
        self.assertTrue(all(v is None and m == prosodia.SEM_FRASE for v, m in agregado.values()))

    def test_medida_que_nenhuma_frase_teve_diz_o_motivo_da_frase(self):
        um_bloco = {**ENTRADA, "blocos": [ENTRADA["frase"]]}
        agregado = prosodia.agregar(prosodia.avaliar(fala(MARCADA, pausa=0.0), [um_bloco]))
        self.assertIsNone(agregado["pausas_no_lugar_pct"][0])
        self.assertIn("pausa", agregado["pausas_no_lugar_pct"][1])


if __name__ == "__main__":
    unittest.main()
