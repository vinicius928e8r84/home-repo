import re
import unittest
from unittest import mock

from scripts.video import roteiro_cenas, roteiro_mapa

PASTA = "scripts/video/dados_de_teste/roteiro/"
PASSOS = roteiro_mapa.ler_passos(PASTA + "codigo-mapa.json")
DA_PADARIA = roteiro_mapa.ler_passos(PASTA + "padaria-mapa.json")
FIM = "Step two is done. But there's one thing left."
SO_METADE = "Step two is done, and we're only halfway there. The next step on the map is making it testable."
FECHO = "So next we add a seam here, then plug in one adapter."


def recap(*falas, nome="Recap"):
    return roteiro_cenas.do_roteiro({"cenas": {"1": {"nome": nome, "falas": [{"titulo": "t", "texto": t} for t in falas]}}})


def corpo(*falas, nome="Recap"):
    return recap(*falas, "Thanks for watching.", nome=nome)


def regras_de(cenas, passo=None):
    return [(a.regra, a.onde) for a in roteiro_mapa.conferir(cenas, PASSOS, passo)]


class OsPassosDoMapa(unittest.TestCase):
    def test_o_mapa_de_teste_tem_seis_passos_e_o_terceiro_diz_seam_e_adapter(self):
        self.assertEqual([p["titulo"] for p in PASSOS], ["Name the goal", "Clean the code", "Make it testable", "Small modules", "Fast checks", "Ship it"])
        self.assertEqual(PASSOS[2]["termos"], ["seam", "adapter"])

    def test_o_passo_vem_do_texto_do_passo_n_da_tela_ou_do_argumento(self):
        self.assertEqual(roteiro_mapa.passo_atual(recap("That was step two.")[0], PASSOS), 2)
        self.assertEqual(roteiro_mapa.passo_atual(recap("That was step 4.")[0], PASSOS), 4)
        pelo_kit = roteiro_cenas.ler(PASTA + "cena-12-final.json")[0]
        self.assertEqual(roteiro_mapa.passo_atual(pelo_kit._replace(pontos=()), DA_PADARIA), 2)
        self.assertIsNone(roteiro_mapa.passo_atual(recap("Hello.")[0], PASSOS))
        self.assertEqual(roteiro_mapa.passo_atual(recap("Hello.")[0], PASSOS, 5), 5)


class PosicaoNoMapa(unittest.TestCase):
    def test_mutante_uma_coisa_so_com_quatro_passos_pela_frente_reprova(self):
        self.assertEqual(regras_de(corpo(FIM)), [("posicao-no-mapa", "c1-p1")])
        for fim in ("This is the last step.", "We are almost done.", "Just one more step.", "It's the final step.", "We're nearly there."):
            self.assertEqual(regras_de(corpo("Step two is done. " + fim)), [("posicao-no-mapa", "c1-p1")], fim)

    def test_so_metade_e_o_proximo_passo_do_mapa_passam(self):
        self.assertEqual(regras_de(corpo(SO_METADE)), [])

    def test_perto_do_fim_o_dito_vale(self):
        self.assertEqual(regras_de(corpo("Step five is done. Just the last step now.")), [])
        self.assertEqual(regras_de(corpo("Step six is done. We are almost done.")), [])
        self.assertEqual(regras_de(corpo("That is the last step.", nome="Cena"), 6), [])

    def test_recap_que_nao_diz_o_passo_reprova_e_a_cena_comum_nao(self):
        self.assertEqual(regras_de(corpo("But there's one thing left.")), [("posicao-no-mapa", "c1-p1")])
        self.assertEqual(regras_de(corpo("But there's one thing left.", nome="Cena")), [])
        self.assertEqual(regras_de(corpo("But there's one thing left.", nome="Cena"), 2), [("posicao-no-mapa", "c1-p1")])

    def test_mutante_sem_a_conta_dos_passos_a_frase_certa_reprova(self):
        with mock.patch.object(roteiro_mapa, "FIM_FALSO", re.compile(r"only halfway", re.IGNORECASE)):
            self.assertEqual(regras_de(corpo(SO_METADE)), [("posicao-no-mapa", "c1-p1")])
            self.assertEqual(regras_de(corpo(FIM)), [])

    def test_mutante_com_um_passo_so_depois_o_fim_falso_e_verdade(self):
        self.assertEqual(regras_de(corpo("Step five is done. But there's one thing left.")), [])
        fala = corpo("Step three is done. But there's one thing left.")
        self.assertEqual(roteiro_mapa.conferir(fala, PASSOS[:4]), [])
        self.assertEqual([a.regra for a in roteiro_mapa.conferir(fala, PASSOS)], ["posicao-no-mapa"])


class OProximoPassoDito(unittest.TestCase):
    def test_mutante_o_proximo_passo_trocado_reprova_e_diz_o_certo(self):
        errado = corpo("Step two is done. The next step on the map is naming the goal.")
        achados = roteiro_mapa.conferir(errado, PASSOS)
        self.assertEqual([(a.regra, a.onde) for a in achados], [("proximo-passo-errado", "c1-p1")])
        self.assertIn("'Make it testable'", achados[0].detalhe)
        self.assertIn("naming the goal", achados[0].detalhe)

    def test_o_nome_certo_em_outra_forma_passa(self):
        for certo in ("making it testable", "to make it testable", "make it testable"):
            self.assertEqual(regras_de(corpo(f"Step two is done. The next step is {certo}.")), [], certo)

    def test_mutante_o_nome_certo_com_palavras_a_mais_passa(self):
        self.assertEqual(regras_de(corpo("Step two is done. The next step is to make your whole codebase testable.")), [])

    def test_mutante_sem_comparar_o_passo_qualquer_nome_passa(self):
        with mock.patch.object(roteiro_mapa, "radicais", return_value=set()):
            self.assertEqual(regras_de(corpo("Step two is done. The next step is naming the goal.")), [])


def padaria(quantos):
    base = roteiro_mapa.ler_passos(PASTA + "padaria-mapa.json")
    extras = ["Serve it", "Wrap it", "Sell it", "Count the cash"]
    return base + [{"titulo": t, "termos": []} for t in extras[:quantos - len(base)]]


def regras_na_padaria(quantos, *falas):
    return [(a.regra, a.onde) for a in roteiro_mapa.conferir(corpo(*falas), padaria(quantos))]


class MapasDeMaisDeSeisPassos(unittest.TestCase):
    ULTIMO = "Step seven is done, and that was the last step."

    def test_os_mapas_de_teste_tem_sete_e_dez_passos(self):
        self.assertEqual((len(padaria(7)), len(padaria(10))), (7, 10))

    def test_o_passo_lido_vai_alem_do_seis_em_digitos_e_por_extenso(self):
        for dito, numero in (("seven", 7), ("Eight", 8), ("10", 10), ("ten", 10), ("twelve", 12), ("nineteen", 19), ("twenty-one", 21), ("thirty five", 35), ("16", 16), ("sixteen", 16)):
            self.assertEqual(roteiro_mapa.passo_atual(recap(f"That was step {dito}.")[0], PASSOS), numero, dito)

    def test_o_ultimo_passo_de_um_mapa_de_sete_passa(self):
        self.assertEqual(regras_na_padaria(7, self.ULTIMO), [])

    def test_o_fim_falso_no_passo_sete_de_um_mapa_de_dez_reprova(self):
        self.assertEqual(regras_na_padaria(10, self.ULTIMO), [("posicao-no-mapa", "c1-p1")])
        self.assertEqual(regras_na_padaria(10, "Step ten is done, and that was the last step."), [])

    def test_o_penultimo_de_um_mapa_de_sete_diz_que_falta_um(self):
        self.assertEqual(regras_na_padaria(7, "Step six is done. Just the last step now."), [])
        self.assertEqual(regras_na_padaria(7, "Step five is done. Just the last step now."), [("posicao-no-mapa", "c1-p1")])

    def test_mutante_so_ate_o_seis_a_frase_certa_do_passo_sete_reprova(self):
        so_ate_seis = re.compile(r"\bstep (?P<n>one|two|three|four|five|six|[1-6])\b", re.IGNORECASE)
        with mock.patch.object(roteiro_mapa, "PASSO_DITO", so_ate_seis):
            self.assertEqual(regras_na_padaria(7, self.ULTIMO), [("posicao-no-mapa", "c1-p1")])

    def test_mutante_o_proximo_passo_do_passo_sete_de_um_mapa_de_dez(self):
        errado = regras_na_padaria(10, "Step seven is done. The next step is counting it.")
        self.assertEqual(errado, [("proximo-passo-errado", "c1-p1")])
        self.assertEqual(regras_na_padaria(10, "Step seven is done. The next step is to wrap it."), [])


class OutroTema(unittest.TestCase):
    def test_o_proximo_passo_errado_na_padaria_reprova_e_o_certo_passa(self):
        passos = roteiro_mapa.ler_passos(PASTA + "padaria-mapa.json")
        errado = roteiro_mapa.conferir(corpo("Step two is done. The next step is baking it."), passos)
        self.assertEqual([(a.regra, a.onde) for a in errado], [("proximo-passo-errado", "c1-p1")])
        self.assertIn("'Proof it'", errado[0].detalhe)
        self.assertIn("baking it", errado[0].detalhe)
        for certo in ("proofing it", "to proof it"):
            self.assertEqual(roteiro_mapa.conferir(corpo(f"Step two is done. The next step is {certo}."), passos), [], certo)

    def test_mutante_sem_comparar_o_passo_a_padaria_errada_passa(self):
        passos = roteiro_mapa.ler_passos(PASTA + "padaria-mapa.json")
        with mock.patch.object(roteiro_mapa, "radicais", return_value=set()):
            self.assertEqual(roteiro_mapa.conferir(corpo("Step two is done. The next step is baking it."), passos), [])

    def test_a_padaria_antiga_reprova_nas_duas_frases_do_mapa_e_a_final_passa(self):
        passos = roteiro_mapa.ler_passos(PASTA + "padaria-mapa.json")
        antiga = roteiro_mapa.conferir(roteiro_cenas.ler(PASTA + "padaria-antes.json"), passos)
        self.assertEqual([(a.regra, a.onde) for a in antiga], [("posicao-no-mapa", "c5-p2"), ("fecho-sem-o-proximo", "c5-p4")])
        self.assertIn("não diz banneton", antiga[1].detalhe)
        self.assertEqual(roteiro_mapa.conferir(roteiro_cenas.ler(PASTA + "padaria-final.json"), passos), [])


class FechoQueNomeiaOProximo(unittest.TestCase):
    def test_mutante_fecho_so_com_seam_reprova_e_diz_adapter(self):
        achados = roteiro_mapa.conferir(recap("Step two is done.", "So next we add a seam here."), PASSOS)
        self.assertEqual([(a.regra, a.onde) for a in achados], [("fecho-sem-o-proximo", "c1-p2")])
        self.assertIn("não diz adapter", achados[0].detalhe)

    def test_fecho_com_os_dois_termos_passa_no_singular_ou_no_plural(self):
        self.assertEqual(regras_de(recap("Step two is done.", FECHO)), [])
        self.assertEqual(regras_de(recap("Step two is done.", "So next, two seams and two adapters.")), [])

    def test_fecho_sem_nenhum_termo_diz_os_dois(self):
        achados = roteiro_mapa.conferir(recap("Step two is done.", "So next, we make it testable."), PASSOS)
        self.assertIn("não diz seam, adapter", achados[0].detalhe)

    def test_cena_que_nao_anuncia_nada_nao_e_cobrada(self):
        self.assertEqual(regras_de(recap("Step two is done.", "That is all for today.")), [])

    def test_mutante_sem_os_termos_do_mapa_o_fecho_incompleto_passa(self):
        sem = [{**p, "termos": []} for p in PASSOS]
        self.assertEqual([a.regra for a in roteiro_mapa.conferir(recap("Step two is done.", "So next, a seam."), sem)], [])

    def test_a_cena_12_antiga_reprova_nas_tres_frases_e_a_final_passa(self):
        antiga = roteiro_mapa.conferir(roteiro_cenas.ler(PASTA + "cena-12-antes.json"), DA_PADARIA)
        self.assertEqual([(a.regra, a.onde) for a in antiga], [("posicao-no-mapa", "c12-p2-f3"), ("fecho-sem-o-proximo", "c12-p3-f2")])
        self.assertEqual(roteiro_mapa.conferir(roteiro_cenas.ler(PASTA + "cena-12-final.json"), DA_PADARIA), [])

    def test_mutante_sem_o_anuncio_do_fecho_a_cena_antiga_passa(self):
        with mock.patch.object(roteiro_mapa, "ANUNCIO", re.compile(r"zzz")):
            antiga = roteiro_mapa.conferir(roteiro_cenas.ler(PASTA + "cena-12-antes.json"), DA_PADARIA)
            self.assertEqual([a.regra for a in antiga], ["posicao-no-mapa"])


if __name__ == "__main__":
    unittest.main()
