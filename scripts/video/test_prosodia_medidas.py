import unittest

from scripts.video import prosodia_medidas as medidas
from scripts.video import roteiro
from scripts.video.prosodia_alinhar import Casada

TEXTO = "the callers are the files that use it"
FORMAS = roteiro.formas_do_texto(TEXTO)


def casada(inicios=None, **por_palavra):
    palavras = []
    for i, texto in enumerate(TEXTO.split()):
        inicio = inicios[i] if inicios else i * 0.3
        base = {"palavra": texto, "inicio": inicio, "fim": inicio + 0.25, "tom_hz": 120.0, "tom_max_hz": 120.0, "energia_max_db": 60.0, "duracao_s": 0.25}
        base.update(tom_ini_hz=120.0, tom_fim_hz=120.0)
        palavras.append({**base, **por_palavra.get(texto, {})})
    return Casada(palavras, list(range(len(palavras))), 1.0)


FORTE = {"callers": {"tom_hz": 180.0, "tom_max_hz": 180.0, "energia_max_db": 70.0, "duracao_s": 0.4}}


class Fortes(unittest.TestCase):
    def test_palavra_mais_alta_forte_e_longa_sai_marcada(self):
        self.assertEqual(medidas.fortes(casada(**FORTE), FORMAS, ["callers"]), ({"ok": 1, "de": 1}, None))

    def test_palavra_igual_as_vizinhas_nao_sai(self):
        self.assertEqual(medidas.fortes(casada(), FORMAS, ["callers"])[0], {"ok": 0, "de": 1})

    def test_um_pouquinho_acima_nao_basta(self):
        quase = {"callers": {"tom_max_hz": 120.5, "energia_max_db": 60.2, "duracao_s": 0.26}}
        self.assertEqual(medidas.fortes(casada(**quase), FORMAS, ["callers"])[0], {"ok": 0, "de": 1})

    def test_duas_fortes_contam_cada_uma(self):
        dois = {**FORTE, "files": {"tom_max_hz": 90.0}}
        self.assertEqual(medidas.fortes(casada(**dois), FORMAS, ["callers", "files"])[0], {"ok": 1, "de": 2})

    def test_forte_de_duas_palavras_exige_as_duas(self):
        dupla = {**FORTE, "are": FORTE["callers"]}
        self.assertEqual(medidas.fortes(casada(**dupla), FORMAS, ["callers are"])[0], {"ok": 1, "de": 1})
        self.assertEqual(medidas.fortes(casada(**FORTE), FORMAS, ["callers are"])[0], {"ok": 0, "de": 1})

    def test_palavra_nao_dita_nao_tem_o_que_medir(self):
        sem = casada(**FORTE)
        sem.posicoes[1] = None
        valor, motivo = medidas.fortes(sem, FORMAS, ["callers"])
        self.assertIsNone(valor)
        self.assertIn("nenhuma palavra forte", motivo)


class Pausas(unittest.TestCase):
    BLOCOS = ["the callers are", "the files that use it"]

    def test_pausa_entre_os_blocos_cai_no_lugar(self):
        inicios = [0, 0.3, 0.6, 1.8, 2.1, 2.4, 2.7, 3.0]
        self.assertEqual(medidas.pausas(casada(inicios), self.BLOCOS, 8), ({"n": 1, "no_lugar": 1}, None))

    def test_pausa_dentro_do_bloco_cai_fora_do_lugar(self):
        inicios = [0, 0.3, 1.5, 1.8, 2.1, 2.4, 2.7, 3.0]
        self.assertEqual(medidas.pausas(casada(inicios), self.BLOCOS, 8), ({"n": 2, "no_lugar": 0}, None))

    def test_falta_de_pausa_entre_os_blocos_conta_como_fora_do_lugar(self):
        self.assertEqual(medidas.pausas(casada(), self.BLOCOS, 8), ({"n": 1, "no_lugar": 0}, None))

    def test_pausa_curta_de_bloco_conta_quando_passa_do_dobro_das_de_dentro(self):
        inicios = [0, 0.3, 0.6, 1.05, 1.35, 1.65, 1.95, 2.25]
        self.assertEqual(medidas.pausas(casada(inicios), self.BLOCOS, 8)[0], {"n": 1, "no_lugar": 1})

    def test_pausa_de_bloco_que_nao_passa_das_de_dentro_nao_conta(self):
        inicios = [0, 0.4, 0.8, 1.2, 1.6, 2.0, 2.4, 2.8]
        self.assertEqual(medidas.pausas(casada(inicios), self.BLOCOS, 8)[0], {"n": 1, "no_lugar": 0})

    def test_frase_de_um_bloco_sem_pausa_nao_tem_o_que_medir(self):
        um_bloco = [TEXTO]
        self.assertEqual(medidas.pausas(casada(), um_bloco, 8), (None, medidas.SEM_PAUSA))

    def test_frase_de_um_bloco_com_pausa_no_meio_conta_a_pausa_como_fora(self):
        inicios = [0, 0.3, 0.6, 1.8, 2.1, 2.4, 2.7, 3.0]
        self.assertEqual(medidas.pausas(casada(inicios), [TEXTO], 8)[0], {"n": 1, "no_lugar": 0})

    def test_blocos_que_nao_refazem_a_frase_nao_servem(self):
        valor, motivo = medidas.pausas(casada(), ["the callers"], 8)
        self.assertIsNone(valor)
        self.assertIn("blocos", motivo)

    def test_palavra_a_mais_nao_muda_o_lugar_da_pausa(self):
        base = casada([0, 0.3, 0.6, 2.4, 2.7, 3.0, 3.3, 3.6])
        extra = {"palavra": "uh", "inicio": 1.0, "fim": 1.2}
        palavras = base.palavras[:3] + [extra] + base.palavras[3:]
        com_extra = Casada(palavras, [0, 1, 2, 4, 5, 6, 7, 8], 1.0)
        self.assertEqual(medidas.pausas(com_extra, self.BLOCOS, 8)[0], {"n": 1, "no_lugar": 1})


class Tom(unittest.TestCase):
    def test_faixa_em_semitons_entre_a_mais_grave_e_a_mais_aguda(self):
        self.assertEqual(medidas.faixa_de_tom(casada(callers={"tom_hz": 240.0})), (12.0, None))

    def test_voz_sem_tom_diz_o_motivo(self):
        semtom = casada(**{p: {"tom_hz": None} for p in TEXTO.split()})
        self.assertEqual(medidas.faixa_de_tom(semtom), (None, medidas.SEM_TOM))

    def test_fim_que_desce_confere_com_desce_e_lista(self):
        desce = casada(it={"tom_ini_hz": 130.0, "tom_fim_hz": 100.0})
        for marca in ("desce", "lista", "contraste", "Desce"):
            self.assertEqual(medidas.contorno(desce, marca)[0], {"dito": "desce", "esperado": "desce"})

    def test_fim_que_sobe_confere_com_sobe_e_pergunta(self):
        sobe = casada(it={"tom_ini_hz": 100.0, "tom_fim_hz": 130.0})
        for marca in ("sobe", "pergunta"):
            self.assertEqual(medidas.contorno(sobe, marca)[0], {"dito": "sobe", "esperado": "sobe"})

    def test_fim_reto_e_plano(self):
        self.assertEqual(medidas.contorno(casada(), "desce")[0], {"dito": "plano", "esperado": "desce"})

    def test_usa_a_penultima_quando_a_ultima_nao_tem_tom(self):
        sem_fim = casada(it={"tom_ini_hz": None, "tom_fim_hz": None}, use={"tom_ini_hz": 130.0, "tom_fim_hz": 100.0})
        self.assertEqual(medidas.contorno(sem_fim, "desce")[0]["dito"], "desce")

    def test_sem_entonacao_no_mapa_nao_mede(self):
        self.assertEqual(medidas.contorno(casada(), None)[0], None)

    def test_ritmo_em_palavras_por_minuto_da_primeira_a_ultima_palavra(self):
        self.assertEqual(medidas.ritmo(casada()), (round(8 / (2.35 / 60)), None))


if __name__ == "__main__":
    unittest.main()
