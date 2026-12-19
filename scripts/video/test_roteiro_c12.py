import contextlib
import copy
import io
import json
import os
import tempfile
import unittest

from scripts.video import roteiro_cenas, roteiro_trava, voz, voz_perfil, voz_perfil_dados

PASTA = "scripts/video/dados_de_teste/roteiro/"
ANTES, FINAL, TERMOS = (PASTA + n for n in ("cena-12-antes.json", "cena-12-final.json", "cena-12-termos.json"))
TROCA_DA_ANTIGA = ["talks ~to ~the *d^a[t]abase, ↗", "~to ~the *n^e{t}work, ↗", "~to ~the *clock, ↗ /"]
TROCA_DA_FINAL = ["~a *d^a[t]abase migr^ation, ↗"]


def ler(caminho):
    with open(caminho, encoding="utf-8") as arquivo:
        return json.load(arquivo)


def com_o_exemplo(caminho, linhas, novo):
    dados = copy.deepcopy(ler(caminho))
    frase = next(f for p in dados["pontos"] for f in p["frases"] if f["id"] == "c12-p3-f1")
    inicio = frase["linhas"].index(linhas[0])
    frase["linhas"][inicio:inicio + len(linhas)] = [novo]
    return dados


def exemplos_de(dados):
    return [(a.onde, a.regra) for a in voz_perfil.exemplos_recusados(roteiro_cenas.das_cenas(dados))]


def cenas_de(*textos):
    return roteiro_cenas.do_roteiro({"cenas": {"1": {"nome": "Cena", "falas": [{"titulo": "t", "texto": " ".join(textos)}]}}})


def rodar(caminho, *extra):
    saida = io.StringIO()
    with contextlib.redirect_stdout(saida):
        codigo = roteiro_trava.main([caminho, "--termos", TERMOS, *extra])
    return codigo, saida.getvalue()


def regras_da_saida(texto):
    return [(m.group(1), m.group(2)) for m in (__import__("re").match(r"  (\S+): \[(\S+)\]", l) for l in texto.splitlines()) if m]


class ExemploRecusado(unittest.TestCase):
    def test_o_arquivo_do_dono_guarda_o_motivo_e_os_exemplos_aceitos(self):
        proibido = voz_perfil_dados.PERFIL["termos_proibidos"][0]
        self.assertIn("an AI model", proibido["nao"])
        self.assertIn("LLM call", proibido["nao"])
        self.assertEqual(proibido["sim"], ["a database migration", "an email going out", "a credit card charge"])
        self.assertGreater(len(proibido["motivo"]), 40)

    def test_mutante_modelo_de_ia_como_exemplo_do_que_nao_se_roda_num_teste_reprova(self):
        antiga = com_o_exemplo(ANTES, TROCA_DA_ANTIGA, "talks ~to an *AI model, /")
        self.assertEqual(exemplos_de(antiga), [("c12-p3-f1", "exemplo-recusado")])
        final = com_o_exemplo(FINAL, TROCA_DA_FINAL, "~an *AI model, ↗")
        self.assertEqual(exemplos_de(final), [("c12-p3-f1", "exemplo-recusado")])
        self.assertEqual(exemplos_de(ler(FINAL)), [])
        self.assertEqual(exemplos_de(ler(ANTES)), [])

    def test_a_acusacao_diz_o_motivo_e_os_exemplos_do_dono(self):
        achado = voz_perfil.exemplos_recusados(cenas_de("It touches things you can't run in a test, like an LLM call."))[0]
        self.assertIn("LLM call'", achado.detalhe)
        self.assertIn("o dono recusou", achado.detalhe)
        self.assertIn("a credit card charge", achado.detalhe)

    def test_o_exemplo_na_frase_seguinte_conta_e_longe_do_contexto_nao(self):
        junto = cenas_de("Some code can't run in a test. For example, an AI model.")
        self.assertEqual([a.regra for a in voz_perfil.exemplos_recusados(junto)], ["exemplo-recusado"])
        self.assertEqual(voz_perfil.exemplos_recusados(cenas_de("An AI model writes the code. Some code can't run in a test.")), [])
        self.assertEqual(voz_perfil.exemplos_recusados(cenas_de("An AI model writes it.")), [])
        self.assertEqual(voz_perfil.exemplos_recusados(cenas_de("It can't run in a test: a credit card charge.")), [])

    def test_mutante_sem_a_lista_o_exemplo_recusado_passa(self):
        perfil = {**voz_perfil_dados.PERFIL, "termos_proibidos": []}
        cenas = cenas_de("It can't run in a test, like an AI model.")
        self.assertEqual(len(voz_perfil.exemplos_recusados(cenas)), 1)
        self.assertEqual(voz_perfil.exemplos_recusados(cenas, perfil), [])

    def test_o_voz_tambem_acusa(self):
        mapa = [{"cena": 1, "titulo": "Hook", "tela": "Map", "pontos": [{"modelo": ["It can't run in a test, like an AI model."], "ponte": None}]}]
        self.assertIn("exemplo-recusado", {a.regra for a in voz.conferir(mapa).achados})


class ACena12DoDono(unittest.TestCase):
    def test_a_antiga_reprova_em_1_2_e_4_nas_frases_certas(self):
        codigo, texto = rodar(ANTES)
        self.assertEqual(codigo, 1)
        self.assertEqual(regras_da_saida(texto), [("c12-p1-f4", "quem-faz"), ("c12-p2-f1", "quem-faz"), ("c12-p2-f3", "posicao-no-mapa"), ("c12-p3-f2", "fecho-sem-o-proximo")])

    def test_a_antiga_com_um_modelo_de_ia_reprova_tambem_na_3(self):
        dados = com_o_exemplo(ANTES, TROCA_DA_ANTIGA, "talks ~to an *AI model, /")
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "cena.json")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump(dados, arquivo)
            achadas = regras_da_saida(rodar(caminho)[1])
        self.assertIn(("c12-p3-f1", "exemplo-recusado"), achadas)
        self.assertEqual(len(achadas), 5)

    def test_a_final_passa_em_todas(self):
        self.assertEqual(rodar(FINAL), (0, "10 frases; 4 termos no glossário; ACUSAÇÕES: 0\n"))

    def test_o_passo_pode_vir_do_argumento_e_o_mapa_do_outro_arquivo(self):
        self.assertEqual(rodar(FINAL, "--passo", "2")[0], 0)
        codigo, texto = rodar(FINAL, "--passo", "5")
        self.assertEqual(codigo, 1)
        self.assertEqual({r for _o, r in regras_da_saida(texto)}, {"proximo-passo-errado"})

    def test_sem_glossario_ao_lado_o_comando_roda_com_zero_termos(self):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "cena.json")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                json.dump(ler(FINAL), arquivo)
            saida = io.StringIO()
            with contextlib.redirect_stdout(saida):
                roteiro_trava.main([caminho])
            self.assertIn("0 termos no glossário", saida.getvalue())


if __name__ == "__main__":
    unittest.main()
