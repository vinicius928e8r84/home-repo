import unittest
from unittest import mock

from scripts.video import voz, voz_novas

PERGUNTA = "So look at this, do you see it?"
TERMO = {"word": "callers", "respell": "KAW-lerz", "saida_segura": "the files that use it"}


def entrada(frase, **mudancas):
    primeira = frase.split()[0].strip(",.?").lower()
    ligacoes = [list(par) for par in voz_novas.ligacoes_possiveis(frase)[:1]]
    return {"frase": frase, "forte": [primeira], "blocos": [frase], "entonacao": "desce", "intencao": "conversacional", "ligacoes": ligacoes, **mudancas}


def ponto(*frases, termos=()):
    return {"modelo": list(frases), "ponte": None, "en": {"say": list(termos)}}


def resultado_do(pontos, prosodia=None, tela="Map, frame 1", **opcoes):
    frases = [frase for p in pontos for frase in p["modelo"]]
    prosodia = prosodia if prosodia is not None else [entrada(frase) for frase in frases]
    mapa = [{"cena": 1, "titulo": opcoes.get("titulo", "Hook"), "tela": tela, "pontos": list(pontos)}]
    return voz.conferir(mapa, prosodia=prosodia, completa=opcoes.get("completa", False))


def regras_do(pontos, prosodia=None, tela="Map, frame 1", completa=True):
    resultado = resultado_do(pontos, prosodia, tela, completa=completa)
    return {achado.regra for achado in resultado.achados if not achado.regra.startswith("perfil-")}


def experimentais_do(pontos, prosodia=None, tela="Map, frame 1", titulo="Hook"):
    resultado = resultado_do(pontos, prosodia, tela, titulo=titulo)
    return {achado.regra for achado in resultado.experimentais if not achado.regra.startswith("perfil-")} - {"faixa"}


def sem_as_marcas(entrada_):
    return {k: v for k, v in entrada_.items() if k not in ("forte", "blocos", "entonacao", "intencao")}


def detalhes_de(regra, frase):
    mapa = [{"cena": 1, "titulo": "Hook", "tela": "Map, frame 1", "pontos": [ponto(PERGUNTA), ponto(frase)]}]
    return {achado.detalhe for achado in voz.conferir(mapa, prosodia=[entrada(PERGUNTA), entrada(frase)], completa=True).achados if achado.regra == regra}


def com_a_base(*frases, termos=()):
    return regras_do([ponto(PERGUNTA), ponto(*frases, termos=termos)], [entrada(PERGUNTA), *[entrada(f) for f in frases]])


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
        self.assertEqual(regras_do(base, [entrada(PERGUNTA)], completa=False), set())
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), sem_as_marcas(entrada(frase))], completa=False), set())
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), entrada(frase, forte=["zebra"])], completa=False), {"prosodia"})
        self.assertEqual(regras_do(base, [entrada(PERGUNTA), entrada(frase, ligacoes=[["so", "zebra"]])], completa=False), {"prosodia"})

    def test_mutante_termo_sem_dica_de_pronuncia_reprova(self):
        self.assertEqual(com_a_base(LIMPA, termos=[{**TERMO, "respell": ""}]), {"termo"})
        self.assertEqual(com_a_base(LIMPA, termos=[{**TERMO, "saida_segura": ""}]), {"termo"})

    def test_mutante_frase_sem_tela_reprova(self):
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela="Map, frame 1"), set())
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela=""), {"tela"})

    def test_mutante_frase_com_ligacao_sem_marca_reprova(self):
        sem = [entrada(PERGUNTA, ligacoes=[])]
        self.assertEqual(regras_do([ponto(PERGUNTA)], sem, completa=False), {"ligacao"})
        self.assertEqual(regras_do([ponto(PERGUNTA)], [], completa=False), {"ligacao"})
        self.assertEqual(regras_do([ponto(PERGUNTA)], [entrada(PERGUNTA)], completa=False), set())
        self.assertNotIn("ligacao", {a.regra for a in resultado_do([ponto(PERGUNTA)], sem).experimentais})
        sem_ligacao = "So you do see it, do you?"
        self.assertEqual(voz_novas.ligacoes_possiveis(sem_ligacao), [])
        self.assertEqual(regras_do([ponto(sem_ligacao)], [entrada(sem_ligacao)], completa=False), set())
        self.assertEqual(voz_novas.ligacoes_possiveis("Look at this"), [("look", "at")])
        self.assertEqual(voz_novas.ligacoes_possiveis("So you look, and see the file"), [])
        self.assertEqual(voz_novas.ligacoes_possiveis("So you look. And see the file"), [])
        self.assertEqual(voz_novas.ligacoes_possiveis("Click the file, open it"), [("open", "it")])

    def test_a_trava_das_ligacoes_nao_e_mais_experimental_no_registro(self):
        self.assertFalse(voz.registro.experimental("ligacoes-marcadas"))

    def test_mutante_ponto_que_nao_cabe_na_faixa_reprova(self):
        tres = [PERGUNTA, "And then you open the repo, so you see every file in the folder.", "So you read the files one by one, and you pick the best one."]
        self.assertEqual(voz_novas.linhas_da_faixa(tres), 4)
        self.assertNotIn("faixa", [a.regra for a in resultado_do([ponto(*tres)]).experimentais])
        longo = [*tres, "And then you open the repo, so you see every file in the folder.", "So you read the files one by one, and you pick the best one.", "And then you open the repo, so you see every file in the folder."]
        self.assertEqual(voz_novas.linhas_da_faixa(longo), 9)
        self.assertEqual([a.regra for a in resultado_do([ponto(*longo)]).experimentais if a.regra == "faixa"], ["faixa"])
        curto = [entrada(PERGUNTA)]
        self.assertEqual(voz_novas.linhas_da_faixa([PERGUNTA]), 1)
        self.assertEqual([a.regra for a in resultado_do([ponto(PERGUNTA)], curto).experimentais if a.regra == "faixa"], ["faixa"])
        achados = voz_novas.faixa("c1-p1", [PERGUNTA])
        self.assertEqual([a.regra for a in achados], ["faixa"])
        self.assertIn("abaixo de 3", achados[0].detalhe)
        seis = ["word " * 11] * 6
        self.assertEqual(voz_novas.linhas_da_faixa(seis), 6)
        self.assertEqual(voz_novas.faixa("c1-p1", seis), [])
        self.assertEqual(len(voz_novas.faixa("c1-p1", seis + ["word"])), 1)
        self.assertEqual(len(voz_novas.faixa("c1-p1", ["word " * 11] * 2)), 1)
        self.assertEqual(voz_novas.faixa("c1-p1", ["word " * 11] * 3), [])
        self.assertNotIn("faixa", regras_do([ponto(*longo)], completa=False))
        with mock.patch.object(voz.registro, "experimental", return_value=False):
            self.assertIn("faixa", regras_do([ponto(*longo)], completa=False))

    def test_mutante_texto_em_portugues_reprova(self):
        em_ingles = regras_do([ponto(PERGUNTA)], tela="Map, frame 1")
        self.assertEqual(em_ingles, set())
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela="Mapa, quadro 1"), {"ingles"})
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela="Quadro do mapa"), {"ingles"})
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela="Tela não aberta"), {"ingles"})
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela="Camera"), set())
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela="Terminal"), set())
        self.assertEqual(regras_do([ponto(PERGUNTA)], tela="Map, frame 1" if True else ""), set())
        self.assertEqual(resultado_do([ponto(PERGUNTA)], titulo="Abertura da cena").achados[0].regra, "ingles")
        self.assertEqual(com_a_base("So you open the repo, but você não vê nada."), {"ingles"})
        self.assertEqual(com_a_base("So you open the repo, and you see the café menu."), {"ingles"})
        self.assertTrue(voz_novas.e_portugues("Isso não é uma tela"))
        self.assertFalse(voz_novas.e_portugues(""))
        self.assertTrue(voz_novas.e_portugues(" ".join(["word"] * 19 + ["que"])))
        self.assertFalse(voz_novas.e_portugues(" ".join(["word"] * 20 + ["que"])))
        self.assertEqual(voz_novas.ingles("c1", "a tela", None), [])
        self.assertEqual(voz_novas.ingles("c1", "a tela", ""), [])
        com_tela_do_ponto = {**ponto(PERGUNTA), "tela": "Tela em português"}
        self.assertEqual(regras_do([com_tela_do_ponto]), {"ingles"})

    def test_mutante_forma_cheia_que_ele_diria_reduzida_reprova(self):
        for cheia, curta in (("you want to see it", "wanna"), ("you are going to see it", "gonna"), ("you got to see it", "gotta"), ("let me show you", "lemme"),
                             ("you give me the file", "gimme"), ("I don't know why", "dunno"), ("it is kind of fast", "kinda"), ("it is sort of fast", "sorta"),
                             ("you run out of ideas", "outta"), ("you have a lot of files", "lotta"), ("you have lots of files", "lotta")):
            achados = voz_novas.reducoes("c1-p1", f"So {cheia}.")
            self.assertEqual([a.regra for a in achados], ["reducao"], cheia)
            self.assertIn(f"'{curta}'", achados[0].detalhe, cheia)
            self.assertEqual(experimentais_do([ponto(PERGUNTA), ponto(f"So {cheia}.")], [entrada(PERGUNTA), entrada(f"So {cheia}.")]) & {"reducao"}, {"reducao"}, cheia)
        for passa in ("So you wanna see it.", "So you want the file.", "So you want to the file.", "So you are going to the repo.", "So you are going to a repo.", "It is a kind of file.",
                      "It is a sort of file.", "You run out of memory.", "You have got to the end.", "So you use `want to` here.", "So you run /codebase-design now.",
                      "So you say \"let me\" now.", "So you don't know it.", "So you gimme the file.", "So you lemme in.", "So you see the pilot of the plane.", "So you want tomorrow off."):
            self.assertEqual(voz_novas.reducoes("c1-p1", passa), [], passa)
        self.assertEqual(regras_do([ponto(PERGUNTA), ponto("So you want to see it.")]) & {"reducao"}, set())
        with mock.patch.object(voz.registro, "experimental", return_value=False):
            self.assertIn("reducao", regras_do([ponto(PERGUNTA), ponto("So you want to see it.")]))


if __name__ == "__main__":
    unittest.main()
