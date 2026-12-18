import json
import os
import sys
import tempfile
import unittest
from unittest import mock

from scripts.video import palavras_dificeis as pd

CALLERS = {"word": "callers", "respell": "KAW-lerz", "saida_segura": "the files that use it"}


def tentativa(*estados):
    return {"palavras": [{"t": t, "estado": e, "dito": d} for t, e, d in estados]}


def da_frase(frase, *estados):
    return [{"frase": frase, "t": t, "estado": e, "dito": d} for t, e, d in estados]


def ponto(frase, say=()):
    return {"modelo": [frase], "ponte": None, "en": {"say": list(say)}}


def mapa_de(*pontos):
    return [{"cena": 10, "titulo": "Answer", "tela": "Map", "pontos": list(pontos)}]


def lista_de(tentativas=(), dicas=(), gravacoes=()):
    contagem = pd.contar_tentativas(tentativas, pd.nova_contagem())
    for dado in dicas:
        contagem = pd.contar_dicas(dado, contagem)
    for esperado, ouvido in gravacoes:
        contagem = pd.contar_gravacao(esperado, ouvido, contagem)
    return pd.lista(contagem)


def nomes(dificeis):
    return {i["palavra"] for i in dificeis}


class ListaDeDificeis(unittest.TestCase):
    def test_trocada_ou_faltou_em_duas_tentativas_entra(self):
        dificeis = lista_de([tentativa(("seam", "trocada", "sin"), ("end", "clara", "")), tentativa(("seam", "faltou", ""), ("end", "clara", ""))])
        self.assertEqual(nomes(dificeis), {"seam"})
        self.assertEqual(dificeis[0]["ditos"], ["sin"])

    def test_mutante_um_erro_so_nao_entra(self):
        self.assertEqual(lista_de([tentativa(("wait", "trocada", "weight")), tentativa(("wait", "clara", "wait"))]), [])

    def test_mutante_fraca_nao_conta_como_erro(self):
        self.assertEqual(lista_de([tentativa(("wait", "fraca", "")), tentativa(("wait", "fraca", ""))]), [])

    def test_mutante_dois_erros_em_muitas_tentativas_nao_entra(self):
        erradas = [tentativa(("always", "faltou", "")), tentativa(("always", "faltou", ""))]
        self.assertEqual(lista_de(erradas + [tentativa(("always", "clara", ""))] * 20), [])

    def test_dica_repetida_em_dois_pontos_conta_uma_vez(self):
        dica = {"word": "callers", "tip": "Heard as colors 14 of 14 times"}
        self.assertIn("14 vezes", lista_de(dicas=[[dica, dict(dica)]])[0]["motivos"][0])

    def test_frase_inteira_pulada_nao_conta_como_erro_de_palavra(self):
        pulada = da_frase("c9-p2-d3", *[(t, "faltou", "") for t in ("improve", "test", "coverage", "over", "time")])
        clara = da_frase("c9-p2-d3", *[(t, "clara", t) for t in ("improve", "test", "coverage", "over", "time")])
        fim = da_frase("c9-p3-f1", ("By", "clara", "By"))
        tomadas = [{"palavras": pulada + fim}, {"palavras": pulada + fim}, {"palavras": clara + fim}]
        self.assertEqual(lista_de(tomadas), [])

    def test_mutante_palavra_faltando_no_meio_de_frase_dita_ainda_conta(self):
        frase = [("improve", "clara", ""), ("test", "faltou", ""), ("time", "clara", "")]
        tomadas = [{"palavras": da_frase("c9-p2-d3", *frase) + da_frase("c9-p2-d4", ("end", "clara", ""))}] * 2
        self.assertEqual(nomes(lista_de(tomadas)), {"test"})

    def test_sequencia_de_faltou_no_fim_da_tomada_nao_conta(self):
        cauda = [("coverage", "faltou", ""), ("time", "faltou", "")]
        tomadas = [{"palavras": da_frase("a", ("so", "clara", "")) + da_frase("b", ("go", "clara", ""), *cauda)}] * 3
        self.assertEqual(lista_de(tomadas), [])

    def test_troca_por_homofono_nao_conta(self):
        tomadas = [tentativa(("wait", "trocada", "weight"), ("seam", "clara", "seam")) for _ in range(3)]
        self.assertEqual(lista_de(tomadas), [])

    def test_mutante_troca_que_nao_e_homofono_conta(self):
        tomadas = [tentativa(("seam", "trocada", "sin")), tentativa(("seam", "trocada", "scene"))]
        self.assertEqual(nomes(lista_de(tomadas)), {"seam"})

    def test_dados_reais_das_tentativas_do_treino_nao_dao_palavra_dificil(self):
        pasta = "/home/factory/video-dados"
        caminhos = [f"{pasta}/treino-v2/tentativas.jsonl", f"{pasta}/treino-v3/tentativas.jsonl"]
        if not all(os.path.isfile(c) for c in caminhos):
            self.skipTest("dados reais do treino só existem na VPS")
        contagem = pd.contar_tentativas(pd.ler_tentativas(caminhos), pd.nova_contagem())
        self.assertEqual(pd.lista(contagem), [])

    def test_palavra_curta_nao_entra(self):
        self.assertEqual(lista_de([tentativa(("to", "faltou", "")), tentativa(("to", "faltou", ""))]), [])

    def test_callers_ouvido_como_colors_14_de_14_entra(self):
        dados = {"cenas": [{"pontos": [{"dicas": [{"word": "callers", "respell": "KAW-lerz", "tip": "the aw of law. Heard as colors 14 of 14 times on Dec 10"}]}]}]}
        dificeis = lista_de(dicas=[dados])
        self.assertEqual(nomes(dificeis), {"callers"})
        self.assertEqual(dificeis[0]["ditos"], ["colors"])
        self.assertIn("0% de acerto em 14 vezes", dificeis[0]["motivos"][0])

    def test_mutante_acerto_de_60_por_cento_nao_entra(self):
        dados = [{"word": "shallow", "tip": "Heard as child 4 of 10 times"}]
        self.assertEqual(lista_de(dicas=[dados]), [])

    def test_mutante_poucas_vezes_na_gravacao_nao_entra(self):
        self.assertEqual(lista_de(dicas=[[{"word": "seam", "tip": "Heard as sin 2 of 2 times"}]]), [])

    def test_gravacao_alinha_o_esperado_com_o_dito(self):
        esperado = "the callers are the files. the callers call it. the callers use it"
        ouvido = "the colors are the files. the colors call it. the colors use it"
        dificeis = lista_de(gravacoes=[(esperado, ouvido)])
        self.assertEqual(nomes(dificeis), {"callers"})
        self.assertEqual(dificeis[0]["ditos"], ["colors"])

    def test_gravacao_sem_erro_nao_gera_lista(self):
        texto = "the callers are the files and the callers use the callers"
        self.assertEqual(lista_de(gravacoes=[(texto, texto)]), [])

    def test_palavra_que_sumiu_conta_como_erro_sem_dito(self):
        esperado = "so callers call it, and callers use it, and callers stay"
        dificeis = lista_de(gravacoes=[(esperado, "so call it, and use it, and stay")])
        self.assertEqual(nomes(dificeis), {"callers"})
        self.assertEqual(dificeis[0]["ditos"], [])


class MapaConferido(unittest.TestCase):
    DIFICEIS = [{"palavra": "callers", "motivos": ["0% de acerto em 14 vezes na gravação"]}]
    FRASE = "If I delete it, does the complexity come back to the callers?"

    def achados(self, *say):
        return pd.conferir_mapa(mapa_de(ponto(self.FRASE, say)), self.DIFICEIS)

    def test_com_respell_e_saida_segura_passa(self):
        self.assertEqual(self.achados(CALLERS), [])

    def test_mutante_tirar_o_respell_de_callers_reprova(self):
        achados = self.achados({**CALLERS, "respell": ""})
        self.assertEqual([a.regra for a in achados], [pd.REGRA])
        self.assertIn("callers", achados[0].detalhe)
        self.assertEqual(achados[0].onde, "c10-p1")

    def test_mutante_tirar_a_saida_segura_reprova(self):
        self.assertEqual(len(self.achados({**CALLERS, "saida_segura": " "})), 1)

    def test_mutante_sem_item_em_en_say_reprova(self):
        self.assertEqual(len(self.achados()), 1)

    def test_mutante_item_de_outro_ponto_nao_cobre(self):
        mapa = mapa_de(ponto(self.FRASE), ponto("Okay.", [CALLERS]))
        self.assertEqual([a.onde for a in pd.conferir_mapa(mapa, self.DIFICEIS)], ["c10-p1"])

    def test_palavra_da_lista_que_o_ponto_nao_diz_nao_exige_nada(self):
        self.assertEqual(pd.conferir_mapa(mapa_de(ponto("Okay, let's go.")), self.DIFICEIS), [])

    def test_termo_de_duas_palavras_cobre_cada_uma(self):
        achados = pd.conferir_mapa(mapa_de(ponto("The deletion test is easy.", [{"word": "deletion test", "respell": "dih-LEE-shun", "saida_segura": "the delete check"}])), [{"palavra": "deletion", "motivos": ["x"]}])
        self.assertEqual(achados, [])


class Ponta(unittest.TestCase):
    def rodar(self, mapa):
        with tempfile.TemporaryDirectory() as pasta:
            caminho = os.path.join(pasta, "tentativas.jsonl")
            with open(caminho, "w", encoding="utf-8") as arquivo:
                for _ in range(2):
                    arquivo.write(json.dumps(tentativa(("callers", "trocada", "colors"))) + "\n")
            caminho_mapa = os.path.join(pasta, "mapa.json")
            with open(caminho_mapa, "w", encoding="utf-8") as arquivo:
                json.dump(mapa, arquivo)
            saida = os.path.join(pasta, "lista.json")
            with mock.patch("sys.stdout") as tela:
                codigo = pd.main(["--tentativas", caminho, "--mapa", caminho_mapa, "--saida", saida])
            with open(saida, encoding="utf-8") as arquivo:
                return codigo, json.load(arquivo), "".join(c.args[0] for c in tela.write.call_args_list)

    def test_mapa_sem_a_dica_sai_com_1_e_grava_a_lista(self):
        codigo, lista, texto = self.rodar(mapa_de(ponto("The callers use it.")))
        self.assertEqual((codigo, [i["palavra"] for i in lista["palavras"]]), (1, ["callers"]))
        self.assertIn("[palavra-que-erro-tem-dica]", texto)

    def test_mapa_com_a_dica_sai_com_0(self):
        self.assertEqual(self.rodar(mapa_de(ponto("The callers use it.", [CALLERS])))[0], 0)


class WhisperSoQuandoPrecisa(unittest.TestCase):
    def test_importar_nao_carrega_o_whisper(self):
        codigo = "import sys; import scripts.video.palavras_dificeis; print('faster_whisper' in sys.modules)"
        import subprocess

        feito = subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True, check=True)
        self.assertEqual(feito.stdout.strip(), "False")

    def test_audio_vai_ao_whisper_com_teto_de_4g_nice_19_e_2_threads(self):
        with tempfile.TemporaryDirectory() as pasta:
            audio = os.path.join(pasta, "tomada.webm")
            open(audio, "wb").close()
            feito = mock.Mock(returncode=0, stdout="the colors are here\n", stderr="")
            with mock.patch("shutil.which", return_value="/usr/bin/systemd-run"), mock.patch("subprocess.run", return_value=feito) as roda:
                self.assertEqual(rascunho_ler(audio), "the colors are here")
        comando = roda.call_args.args[0]
        self.assertIn("MemoryMax=4G", comando)
        self.assertEqual(comando[comando.index("nice") + 1:comando.index("nice") + 3], ["-n", "19"])
        self.assertEqual(comando[comando.index("--threads") + 1], "2")


def rascunho_ler(caminho):
    return pd.rascunho_notas.ler_texto(caminho)


if __name__ == "__main__":
    unittest.main()
