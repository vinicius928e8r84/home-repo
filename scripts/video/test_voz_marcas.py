import unittest

from scripts.video import voz_marcas

FRASE = "Look at this, it is real."
COMPLETA = {
    "frase": FRASE,
    "forte": ["real"],
    "blocos": ["Look at this,", "it is real."],
    "entonacao": "desce",
    "intencao": "conversacional",
}


def com(**mudancas):
    return {**COMPLETA, **mudancas}


def defeitos(entrada, completa=True):
    return voz_marcas.defeitos_da_prosodia(entrada, FRASE, completa)


class TesteDaProsodia(unittest.TestCase):
    def test_sem_a_chave_so_o_que_veio_e_conferido(self):
        self.assertEqual(defeitos({"frase": FRASE}, completa=False), [])
        self.assertEqual(voz_marcas.prosodia_do_ponto("c1-p1", [FRASE], []), [])
        self.assertEqual(len(defeitos(com(forte=["fast"]), completa=False)), 1)
        self.assertEqual(len(defeitos(com(entonacao="zigue-zague"), completa=False)), 1)
        self.assertEqual(len(defeitos({"frase": FRASE, "ligacoes": [["look", "this"]]}, completa=False)), 1)

    def test_mapa_completo_nao_acusa_nada(self):
        self.assertEqual(defeitos(COMPLETA), [])

    def test_frase_sem_nenhuma_entrada_e_trava(self):
        achados = voz_marcas.prosodia_do_ponto("c1-p1", [FRASE], [], True)
        self.assertEqual([(a.onde, a.regra) for a in achados], [("c1-p1", "prosodia")])
        self.assertEqual(achados[0].detalhe, f"sem mapa de prosódia: {FRASE}")

    def test_sem_palavra_forte_e_trava(self):
        self.assertEqual(defeitos(com(forte=[])), ["sem palavra forte"])
        self.assertEqual(defeitos({k: v for k, v in COMPLETA.items() if k != "forte"}), ["sem palavra forte"])

    def test_palavra_forte_fora_da_frase_e_trava(self):
        self.assertEqual(defeitos(com(forte=["real", "fast"])), ["palavra forte 'fast' não está na frase"])

    def test_palavra_forte_de_duas_palavras_vale_se_forem_seguidas(self):
        self.assertEqual(defeitos(com(forte=["look at"])), [])
        self.assertEqual(len(defeitos(com(forte=["at look"]))), 1)

    def test_sem_intencao_e_trava(self):
        self.assertEqual(defeitos(com(intencao="")), ["sem intenção"])
        self.assertEqual(defeitos(com(intencao="brava")), ["intenção 'brava' fora de ['conversacional', 'empolgada', 'expressiva', 'ironica', 'segura']"])

    def test_intencao_ironica_vale_com_ou_sem_acento(self):
        self.assertEqual(defeitos(com(intencao="irônica")), [])
        self.assertEqual(defeitos(com(intencao="Ironica")), [])

    def test_entonacao_ausente_ou_fora_da_lista_e_trava(self):
        self.assertEqual(defeitos(com(entonacao=None)), ["sem entonação"])
        self.assertEqual(len(defeitos(com(entonacao="zigue-zague"))), 1)

    def test_blocos_precisam_refazer_a_frase_na_ordem(self):
        self.assertEqual(defeitos(com(blocos=[])), ["sem blocos de pensamento"])
        self.assertEqual(len(defeitos(com(blocos=["it is real.", "Look at this,"]))), 1)
        self.assertEqual(len(defeitos(com(blocos=["Look at this,"]))), 1)

    def test_ligacao_precisa_ser_duas_palavras_seguidas_da_frase(self):
        self.assertEqual(defeitos(com(ligacoes=[["look", "at"], ["this", "it"]])), [])
        self.assertEqual(len(defeitos(com(ligacoes=[["look", "this"]]))), 1)
        self.assertEqual(len(defeitos(com(ligacoes=["look at"]))), 1)

    def test_entrada_de_frase_que_nao_esta_no_roteiro_e_acusada(self):
        achados = voz_marcas.prosodia_sobrando("c1-p1", [FRASE], [COMPLETA, com(frase="Another one.")])
        self.assertEqual(len(achados), 1)
        self.assertIn("frase que não está no roteiro: Another one.", achados[0].detalhe)

    def test_duas_entradas_para_a_mesma_frase_sao_acusadas(self):
        achados = voz_marcas.prosodia_sobrando("c1-p1", [FRASE], [COMPLETA, com(forte=["this"])])
        self.assertEqual([a.detalhe for a in achados], [f"duas entradas de prosódia para a mesma frase: {FRASE}"])

    def test_entrada_que_nao_e_objeto_e_acusada_sem_derrubar_o_comando(self):
        achados = voz_marcas.prosodia_sobrando("c1-p1", [FRASE], ["texto solto"])
        self.assertEqual(len(achados), 1)
        self.assertEqual(len(voz_marcas.prosodia_do_ponto("c1-p1", [FRASE], ["texto solto"], True)), 1)

    def test_espacos_a_mais_na_frase_nao_atrapalham_o_casamento(self):
        self.assertEqual(voz_marcas.prosodia_do_ponto("c1-p1", [FRASE], [com(frase="Look at  this, it is real.")]), [])


class TesteDosTermos(unittest.TestCase):
    def ponto(self, *termos):
        return {"en": {"say": list(termos)}}

    def test_termo_com_dica_e_saida_segura_passa(self):
        termo = {"word": "callers", "respell": "KAW-lerz", "saida_segura": "the files that call it"}
        self.assertEqual(voz_marcas.termos_do_ponto("c1-p1", self.ponto(termo)), [])

    def test_termo_sem_saida_segura_e_acusado(self):
        achados = voz_marcas.termos_do_ponto("c1-p1", self.ponto({"word": "callers", "respell": "KAW-lerz"}))
        self.assertEqual([(a.regra, a.detalhe) for a in achados], [("termo", "termo 'callers' sem saída segura")])

    def test_termo_sem_dica_e_acusado(self):
        achados = voz_marcas.termos_do_ponto("c1-p1", self.ponto({"word": "seam", "saida_segura": "the join"}))
        self.assertEqual([a.detalhe for a in achados], ["termo 'seam' sem dica de pronúncia"])

    def test_saida_segura_que_repete_o_termo_nao_vale(self):
        termo = {"word": "callers", "respell": "KAW-lerz", "saida_segura": "the Callers"}
        self.assertEqual(len(voz_marcas.termos_do_ponto("c1-p1", self.ponto(termo))), 1)

    def test_termo_que_veio_como_texto_e_acusado_sem_derrubar_o_comando(self):
        achados = voz_marcas.termos_do_ponto("c1-p1", self.ponto("callers"))
        self.assertEqual([a.regra for a in achados], ["termo"])

    def test_ponto_sem_termos_nao_acusa_nada(self):
        self.assertEqual(voz_marcas.termos_do_ponto("c0-p1", {"titulo": "x"}), [])
        self.assertEqual(voz_marcas.termos_do_ponto("c0-p1", {"en": None}), [])


if __name__ == "__main__":
    unittest.main()
