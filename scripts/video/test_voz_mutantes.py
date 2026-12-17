import unittest

from scripts.video import voz

PERGUNTA = "So look at this, do you see it?"
TERMO = {"word": "callers", "respell": "KAW-lerz", "saida_segura": "the files that use it"}


def entrada(frase, **mudancas):
    primeira = frase.split()[0].strip(",.?").lower()
    return {"frase": frase, "forte": [primeira], "blocos": [frase], "entonacao": "desce", "intencao": "conversacional", **mudancas}


def ponto(*frases, termos=()):
    return {"modelo": list(frases), "ponte": None, "en": {"say": list(termos)}}


def regras_do(pontos, prosodia=None, tela="Mapa, quadro 1"):
    frases = [frase for p in pontos for frase in p["modelo"]]
    prosodia = prosodia if prosodia is not None else [entrada(frase) for frase in frases]
    mapa = [{"cena": 1, "titulo": "Hook", "tela": tela, "pontos": list(pontos)}]
    return {achado.regra for achado in voz.conferir(mapa, prosodia=prosodia).achados if not achado.regra.startswith("perfil-")}


def detalhes_de(regra, frase):
    mapa = [{"cena": 1, "titulo": "Hook", "tela": "Mapa, quadro 1", "pontos": [ponto(PERGUNTA), ponto(frase)]}]
    return {achado.detalhe for achado in voz.conferir(mapa, prosodia=[entrada(PERGUNTA), entrada(frase)]).achados if achado.regra == regra}


def com_a_base(*frases, termos=()):
    return regras_do([ponto(PERGUNTA), ponto(*frases, termos=termos)])


LIMPA = "And then you open the repo, so you see every file."


class MutantesDoRoteiro(unittest.TestCase):
    def test_a_base_limpa_passa(self):
        self.assertEqual(com_a_base(LIMPA, termos=[TERMO]), set())

    def test_mutante_frase_sem_pausa_acima_do_p90_reprova(self):
        catorze = "So you open the repo of the new feature with me right now okay"
        self.assertEqual(len(catorze.split()), 14)
        self.assertEqual(com_a_base(catorze + "."), set())
        self.assertEqual(com_a_base(catorze + " now."), {"folego"})
        com_pausas = "So you open the repo, and look at the files, then you pick one, because one is enough, and you read it, right now, with me, today."
        self.assertEqual(len(com_pausas.split()), 27)
        self.assertEqual(com_a_base(com_pausas), set())

    def test_mutante_cena_sem_pergunta_sem_you_ou_com_cara_de_apresentacao_reprova(self):
        self.assertEqual(regras_do([ponto("So look at this, do you see it.")]), {"conversa"})
        self.assertEqual(regras_do([ponto("So look at this, do we see it?")]), {"conversa"})
        self.assertEqual(com_a_base("So in this video you see the repo."), {"apresentacao"})
        self.assertEqual(com_a_base(LIMPA), set())

    def test_mutante_forma_cheia_e_cara_de_apresentacao_reprovam(self):
        self.assertEqual(com_a_base("So you do not need a magic prompt."), {"contracao"})
        self.assertEqual(com_a_base("So in this video you see the repo."), {"apresentacao"})
        self.assertEqual(com_a_base("So you don't need a magic prompt."), set())

    def test_mutante_frase_cortada_sem_conectivo_reprova(self):
        self.assertTrue({"conectivo", "telegrafica"} <= com_a_base("Open the repo.", "Read every file."))
        self.assertEqual(com_a_base("Open the repo, and read every file."), set())
        self.assertEqual(com_a_base("So open it.", "And read it."), {"lista-falada"})
        self.assertEqual(com_a_base("So open it.", "And then you read every file in the repo."), set())

    def test_mutante_palavra_que_ele_nunca_diria_reprova(self):
        self.assertEqual(com_a_base("So you leverage the repo."), {"nunca-diria"})
        self.assertEqual(com_a_base("So you build the agent fleet."), {"termo-fixo"})
        self.assertEqual(com_a_base("So you build the fleet."), {"termo-fixo"})
        self.assertEqual(com_a_base("So you build the swarm."), {"termo-fixo"})
        self.assertEqual(detalhes_de("termo-fixo", "So you build the swarm."), {"'swarm' em vez de 'software factory', o termo que ele escolheu: So you build the swarm."})
        self.assertEqual(com_a_base("So you build the software factory."), set())

    def test_mutante_prosodia_incompleta_reprova(self):
        frase = "So you build the software factory."
        base = [ponto(PERGUNTA), ponto(frase)]
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), entrada(frase)]), set())
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), entrada(frase, forte=[])]), {"prosodia"})
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), entrada(frase, entonacao="plana")]), {"prosodia"})
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), entrada(frase, intencao="")]), {"prosodia"})
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), entrada(frase, intencao="furiosa")]), {"prosodia"})
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), entrada(frase, blocos=["So you build"])]), {"prosodia"})
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), entrada(frase, blocos=[])]), {"prosodia"})
        self.assertEqual(regras_do(base, [entrada(PERGUNTA)]), {"prosodia"})

    def test_mutante_termo_sem_dica_de_pronuncia_reprova(self):
        self.assertEqual(com_a_base(LIMPA, termos=[{**TERMO, "respell": ""}]), {"termo"})
        self.assertEqual(com_a_base(LIMPA, termos=[{**TERMO, "saida_segura": ""}]), {"termo"})

    def test_mutante_frase_sem_tela_reprova(self):
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela="Mapa, quadro 1"), set())
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela=""), {"tela"})


if __name__ == "__main__":
    unittest.main()
