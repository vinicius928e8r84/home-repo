import copy
import json
import re
import unittest

from scripts.video import voz_perfil, voz_perfil_dados
from scripts.video.roteiro_cenas import Cena, Ponto

PERFIL = voz_perfil_dados.PERFIL
FRASE = PERFIL["fala"]["frase"]
LONGA = FRASE["p90"] + 1


def frase(palavras, pergunta=False):
    return " ".join(["So"] + ["word"] * (palavras - 1)) + ("?" if pergunta else ".")


def cena(numero, *frases, nome="Cena"):
    return Cena(numero, nome, False, tuple(Ponto(f"c{numero}-p{n}", (f,)) for n, f in enumerate(frases, 1)))


def dez(longas=0, perguntas=1, tamanho=8):
    frases = [frase(LONGA) for _ in range(longas)] + [frase(tamanho, pergunta=n < perguntas) for n in range(10 - longas)]
    return [cena(1, *frases[:5]), cena(2, *frases[5:])]


def regras(cenas, perfil=None):
    return {a.regra for a in voz_perfil.conferir_parte(cenas, perfil)}


class PerfilDaParte(unittest.TestCase):
    def test_mutante_perfil_da_parte_reprova(self):
        self.assertEqual(regras(dez(perguntas=0)), {"perfil-pergunta"})
        self.assertEqual(regras(dez(tamanho=FRASE["p25"])), set())
        self.caso_parte_limpa_passa_e_cada_numero_do_perfil_reprova()
        self.caso_trocar_perguntas_por_afirmacoes_reprova_e_diz_a_parte()
        self.caso_esticar_as_frases_ate_a_mediana_passar_do_teto_reprova()
        self.caso_limites_exatos_das_frases_longas_e_das_perguntas()
        self.caso_os_limites_vem_do_arquivo_e_nao_do_codigo()
        self.caso_cena_sem_palavra_de_apoio_diz_a_cena_e_as_palavras()
        self.caso_a_pergunta_conta_com_aspas_e_parenteses_no_fim()
        self.caso_a_mediana_nao_e_a_media_e_os_limites_do_perfil_valem()
        self.caso_a_palavra_de_apoio_vale_em_qualquer_ponto_da_cena()

    def caso_a_mediana_nao_e_a_media_e_os_limites_do_perfil_valem(self):
        frases = [frase(100)] + [frase(5, pergunta=n == 0) for n in range(9)]
        self.assertEqual(regras([cena(1, *frases[:5]), cena(2, *frases[5:])]), set())
        outro = copy.deepcopy(PERFIL)
        outro["fala"]["frase"]["p25"] = 6
        self.assertEqual(regras(dez(tamanho=5), outro), {"perfil-mediana"})
        self.assertEqual(regras(dez(tamanho=5)), set())
        outro = copy.deepcopy(PERFIL)
        outro["parte"]["longa_parte_max"] = 0.5
        self.assertEqual(regras(dez(longas=3)), {"perfil-longas"})
        self.assertEqual(regras(dez(longas=3), outro), set())

    def caso_a_palavra_de_apoio_vale_em_qualquer_ponto_da_cena(self):
        self.assertEqual(voz_perfil.medidas([cena(1, "Look at the file.", "So we go.")])["sem_apoio"], [])
        self.assertEqual(voz_perfil.medidas([cena(1, "Look at the file.", "We go.")])["sem_apoio"], [1])
        self.assertFalse(voz_perfil.e_pergunta("Why? Because it works."))

    def caso_parte_limpa_passa_e_cada_numero_do_perfil_reprova(self):
        self.assertEqual(regras(dez()), set())
        self.assertEqual(regras(dez(perguntas=0)), {"perfil-pergunta"})
        self.assertEqual(regras(dez(tamanho=FRASE["p75"] + 1)), {"perfil-mediana"})
        self.assertEqual(regras(dez(tamanho=FRASE["p25"] - 1)), {"perfil-mediana"})
        self.assertEqual(regras(dez(longas=3)), {"perfil-longas"})
        sem_apoio = [cena(1, "Look at the file here?", "Open the file."), *dez()[1:]]
        achados = voz_perfil.conferir_parte(sem_apoio)
        self.assertEqual([(a.onde, a.regra) for a in achados], [("c1", "perfil-apoio")])

    def caso_trocar_perguntas_por_afirmacoes_reprova_e_diz_a_parte(self):
        com_perguntas = dez(perguntas=3)
        self.assertEqual(regras(com_perguntas), set())
        afirmacoes = [Cena(c.numero, c.nome, c.fecho, tuple(Ponto(p.onde, tuple(f.replace("?", ".") for f in p.frases)) for p in c.pontos)) for c in com_perguntas]
        achado = voz_perfil.conferir_parte(afirmacoes)[0]
        self.assertEqual((achado.onde, achado.regra), ("parte", "perfil-pergunta"))
        self.assertIn("0% das frases em pergunta, abaixo dos 10%", achado.detalhe)

    def caso_esticar_as_frases_ate_a_mediana_passar_do_teto_reprova(self):
        teto = FRASE["p75"]
        self.assertEqual(regras(dez(tamanho=teto)), set())
        achado = voz_perfil.conferir_parte(dez(tamanho=teto + 1))[0]
        self.assertEqual(achado.regra, "perfil-mediana")
        self.assertIn(f"mediana de {teto + 1} palavras", achado.detalhe)
        self.assertIn(f"de {FRASE['p25']} a {teto}", achado.detalhe)

    def caso_limites_exatos_das_frases_longas_e_das_perguntas(self):
        self.assertEqual(regras(dez(longas=2)), set())
        self.assertEqual(regras(dez(longas=3)), {"perfil-longas"})
        self.assertEqual(voz_perfil.medidas(dez(longas=2))["longas"], 0.2)
        self.assertEqual(voz_perfil.medidas([cena(1, frase(FRASE["p90"]))])["longas"], 0.0)
        self.assertEqual(voz_perfil.medidas([cena(1, frase(LONGA))])["longas"], 1.0)
        self.assertEqual(regras(dez(perguntas=1)), set())
        self.assertEqual(voz_perfil.medidas(dez(perguntas=1))["perguntas"], 0.1)

    def caso_os_limites_vem_do_arquivo_e_nao_do_codigo(self):
        outro = copy.deepcopy(PERFIL)
        outro["parte"]["pergunta_min"] = 0.5
        self.assertEqual(regras(dez(), outro), {"perfil-pergunta"})
        outro = copy.deepcopy(PERFIL)
        outro["fala"]["frase"]["p75"] = 20
        self.assertEqual(regras(dez(tamanho=14)), {"perfil-mediana"})
        self.assertEqual(regras(dez(tamanho=14), outro), set())
        outro = copy.deepcopy(PERFIL)
        outro["parte"]["apoio"] = ["zzz"]
        self.assertEqual(regras(dez(), outro), {"perfil-apoio"})
        outro = copy.deepcopy(PERFIL)
        outro["fala"]["frase"]["p90"] = 7
        self.assertEqual(regras(dez(), outro), {"perfil-longas"})

    def caso_cena_sem_palavra_de_apoio_diz_a_cena_e_as_palavras(self):
        sem_apoio = [cena(3, "Look at the file?"), *dez()[1:]]
        achado = next(a for a in voz_perfil.conferir_parte(sem_apoio) if a.regra == "perfil-apoio")
        self.assertEqual(achado.onde, "c3")
        self.assertIn("so, just, okay, now, right", achado.detalhe)
        self.assertEqual(voz_perfil.medidas([cena(1, "Look at it, okay?")])["sem_apoio"], [])
        self.assertEqual(voz_perfil.medidas([cena(1, "It's just that.")])["sem_apoio"], [])
        self.assertEqual(voz_perfil.medidas([cena(1, "The sorting is rightly done.")])["sem_apoio"], [1])

    def test_parte_sem_frase_nao_acusa(self):
        self.assertEqual(voz_perfil.conferir_parte([]), [])
        self.assertEqual(voz_perfil.medidas([])["frases"], 0)

    def caso_a_pergunta_conta_com_aspas_e_parenteses_no_fim(self):
        self.assertTrue(voz_perfil.e_pergunta('He said "why?"'))
        self.assertTrue(voz_perfil.e_pergunta("Is it ok (really?)"))
        self.assertFalse(voz_perfil.e_pergunta("It is ok."))


class TermoDoDonoFixo(unittest.TestCase):
    def achados(self, texto):
        return voz_perfil.trocas("c1-p1", texto)

    def test_mutante_termo_fixo_reprova(self):
        self.assertEqual([a.regra for a in self.achados("So you build the swarm.")], ["termo-fixo"])
        self.assertEqual(self.achados("So the superfleet and the swarmed fleets win."), [])
        self.caso_termo_fixo_reprova_e_diz_a_forma_certa()
        self.caso_a_forma_nao_casa_pedaco_de_outra_palavra_nem_ignora_maiusculas()
        self.caso_a_lista_vem_do_arquivo()

    def caso_termo_fixo_reprova_e_diz_a_forma_certa(self):
        for forma in ("agent fleet", "fleet", "swarm"):
            achado = self.achados(f"So you build the {forma}.")
            self.assertEqual([(a.onde, a.regra) for a in achado], [("c1-p1", "termo-fixo")])
            self.assertIn(f"'{forma}' em vez de 'software factory'", achado[0].detalhe)
        achado = self.achados("So we use the same words again.")[0]
        self.assertIn("'the same words' em vez de 'the same language'", achado.detalhe)
        self.assertEqual(self.achados("So you build the software factory, with the same language."), [])

    def caso_a_forma_nao_casa_pedaco_de_outra_palavra_nem_ignora_maiusculas(self):
        self.assertEqual(self.achados("So the fleeting swarms fleets."), [])
        self.assertEqual(self.achados("So the Swarm wins.")[0].regra, "termo-fixo")
        self.assertEqual(len(self.achados("So the Agent Fleet wins.")), 1)

    def caso_a_lista_vem_do_arquivo(self):
        perfil = {"trocas": [{"nao": "gadget", "sim": "widget"}, {"nao": ["a b", "c"], "sim": "d"}]}
        achados = voz_perfil.trocas("x", "A gadget, a b and c.", perfil)
        self.assertEqual([a.detalhe.split(",")[0] for a in achados], ["'gadget' em vez de 'widget'", "'a b' em vez de 'd'"])
        self.assertEqual(voz_perfil.trocas("x", "nothing here", perfil), [])


class OPerfilGuardadoSoTemNumeros(unittest.TestCase):
    def test_o_arquivo_tem_so_numeros_palavras_soltas_e_trocas(self):
        with open(voz_perfil_dados.CAMINHO, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        self.assertEqual(set(dados), {"estado", "parte", "trocas", "fala", "vocabulario"})
        self.assertTrue(all(re.fullmatch(r"[a-z0-9']+", palavra) for palavra in dados["vocabulario"]))
        self.assertTrue(all(set(t) == {"nao", "sim"} for t in dados["trocas"]))
        self.assertLessEqual({"frases", "palavras", "frase", "sem_pausa", "pergunta", "com_you", "contracao", "apoio_por_mil"}, set(dados["fala"]))
        self.assertEqual(voz_perfil.formas_da_lista("a"), ["a"])

    def test_o_p90_da_fala_sem_pausa_e_o_folego_do_voz(self):
        from scripts.video import voz_regras
        self.assertEqual(voz_regras.FOLEGO_MAXIMO, PERFIL["fala"]["sem_pausa"]["p90"])

    def test_vocabulario_fora_lista_so_o_que_ele_nao_disse(self):
        perfil = {"vocabulario": ["so", "the"]}
        self.assertEqual(voz_perfil.vocabulario_fora([cena(1, "So the xylophone is 12.")], perfil), ["is", "xylophone"])
        self.assertEqual(voz_perfil.vocabulario_fora([cena(1, "So the so.")], perfil), [])


class OsLimitesDoPerfilComecamExperimentais(unittest.TestCase):
    def roteiro(self):
        return {"cenas": {"1": {"nome": "Cena", "falas": [{"texto": "So you test it just now."}]}}}

    def test_perfil_experimental_aparece_sem_mudar_a_saida_e_bloqueia_quando_desligado(self):
        from unittest import mock

        from scripts.video import regras, voz
        with mock.patch.object(regras, "experimental", return_value=True):
            resultado = voz.conferir_roteiro(self.roteiro())
        self.assertEqual([a.regra for a in resultado.experimentais if a.regra.startswith("perfil-")], ["perfil-pergunta"])
        self.assertFalse([a for a in resultado.achados if a.regra.startswith("perfil-")])
        self.assertIn("experimental: reprovaria", "\n".join(voz.relatorio(resultado)))
        with mock.patch.object(regras, "experimental", return_value=False):
            resultado = voz.conferir_roteiro(self.roteiro())
        self.assertEqual(resultado.experimentais, ())
        self.assertEqual([a.regra for a in resultado.achados if a.regra.startswith("perfil-")], ["perfil-pergunta"])
        self.assertIn("faixa", [a.regra for a in resultado.achados])

    def test_a_trava_do_perfil_esta_marcada_experimental_no_registro(self):
        from scripts.video import regras
        self.assertTrue(regras.experimental("perfil-de-voz"))
        self.assertFalse(regras.experimental("termo-explicado-antes"))
        self.assertFalse(regras.experimental("um-video-so"))


if __name__ == "__main__":
    unittest.main()
