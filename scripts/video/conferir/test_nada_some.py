import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video import aprovado, regras
    from scripts.video.conferir import congelar, nada_some, principal, uso
    from scripts.video.conferir.base import Relatorio

FALAS = [
    {"n": 1, "texto": "Everybody talks about sourdough starters.", "de": 1.0, "ate": 3.0},
    {"n": 2, "texto": "The flour is not the starter, the jar is.", "de": 4.0, "ate": 7.0},
    {"n": 3, "texto": "Thank you.", "de": 8.0, "ate": 9.0},
]
SOLTAS = [{"id": "what-on-earth", "cena": 2, "texto": "So what on earth is a Sourdough Starter?", "original": {"de": 759.3, "ate": 761.2}, "no_corte_3": "00:08.00"}]
OUVIDA = {"what-on-earth": {"texto": "sew what on hearth his a sourdough starter", "de": 8.0, "ate": 10.0}}

VIDEO = "everybody talks about sourdough starters. the flour is not the starter the jar is. so what on earth is a sourdough starter. thank you"


def palavras(texto, passo=0.4):
    return [{"palavra": w, "inicio": i * passo, "fim": i * passo + 0.3} for i, w in enumerate(texto.split())]


def lido(falas=FALAS, soltas=SOLTAS, remocoes=(), ouvidas=None):
    return aprovado.Aprovado("x.json", {}, list(soltas), [], [], [{"alvo": a} for a in remocoes], list(falas), ouvidas=ouvidas or {})


def conferir(texto, experimental=False, **dados):
    c = SimpleNamespace(rel=Relatorio())
    with mock.patch.object(nada_some, "experimental", return_value=experimental):
        nada_some.conferir_nada_some(c, {"palavras": palavras(texto)}, lido(**dados))
    return c.rel.itens


def estados(itens):
    return [i["estado"] for i in itens]


@exige_numpy
class Trava(unittest.TestCase):
    def test_video_com_todas_as_falas_passa(self):
        self.assertEqual(estados(conferir(VIDEO)), ["ok", "ok", "ok"])

    def test_fala_com_metade_dos_trios_ainda_passa(self):
        itens = conferir("everybody talks about sourdough tools. the flour is not the starter the jar is. so what on earth is a sourdough starter. thank you")
        self.assertEqual(estados(itens), ["ok", "ok", "ok"])

    def test_fala_de_duas_palavras_pede_a_sequencia_inteira(self):
        self.assertEqual(estados(conferir(VIDEO.replace("thank you", "you thank"))), ["ok", "falha", "ok"])

    def test_trios_espalhados_longe_um_do_outro_nao_contam(self):
        meio = " ".join(["blah"] * 60)
        espalhada = f"the flour is not {meio} the starter the jar is."
        texto = VIDEO.replace("the flour is not the starter the jar is.", espalhada)
        self.assertEqual(estados(conferir(texto)), ["ok", "falha", "ok"])

    def test_sem_falas_congeladas_a_trava_da_edicao_nao_mede(self):
        c = SimpleNamespace(rel=Relatorio())
        nada_some.conferir_nada_some(c, {"palavras": palavras(VIDEO)}, lido(falas=[]))
        self.assertEqual(estados(c.rel.itens), ["ok", "sem medida", "ok"])

    def test_problema_do_leitor_reprova(self):
        ap = lido()
        ap.problemas.append("soltas/what-on-earth: sem fonte")
        c = SimpleNamespace(rel=Relatorio())
        nada_some.conferir_nada_some(c, {"palavras": palavras(VIDEO)}, ap)
        self.assertEqual(estados(c.rel.itens)[0], "falha")


def gravar(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo)


def aprovado_numa_pasta(pasta, soltas=()):
    video = os.path.join(pasta, "corte.mp4")
    with open(video, "w", encoding="utf-8") as arquivo:
        arquivo.write("video")
    with open(os.path.join(pasta, "resposta.md"), "w", encoding="utf-8") as arquivo:
        arquivo.write("ok")
    dados = {"edicao_aprovada": {"arquivo": video, "sha256": aprovado.sha256_do_arquivo(video), "falas": "falas-aprovadas.json", "fonte": {"arquivo": "resposta.md"}}, "soltas": list(soltas)}
    caminho = os.path.join(pasta, "aprovado.json")
    gravar(caminho, dados)
    return caminho


def registro_de_teste(raiz, travas, outro):
    os.makedirs(os.path.join(raiz, regras.REGISTRO))
    gravar(os.path.join(raiz, regras.REGISTRO, "a.json"), {"regras": [{"travas": travas}]})
    gravar(os.path.join(raiz, regras.OUTRO_REGISTRO), outro)


@exige_numpy
class Mutantes(unittest.TestCase):
    sem_a_fala = VIDEO.replace("the flour is not the starter the jar is.", "")
    sem_a_solta = VIDEO.replace("so what on earth is a sourdough starter.", "")
    ouvido_no_video = VIDEO.replace("so what on earth is a sourdough starter.", OUVIDA["what-on-earth"]["texto"])

    def test_mutante_nada_some_os_defeitos_da_fala_e_do_segundo_alvo_reprovam_e_a_remocao_passa(self):
        with self.subTest("trecho tirado do vídeo"):
            itens = conferir(self.sem_a_fala)
            self.assertEqual(estados(itens), ["ok", "falha", "ok"])
            self.assertEqual(len(itens[1]["detalhes"]), 1)
            self.assertIn("fala 2 (00:04.00 no corte aprovado)", itens[1]["detalhes"][0])
            self.assertIn("The flour is not the starter, the jar is.", itens[1]["detalhes"][0])
        self.fala_e_remocao()
        self.solta_fora_de_ordem_e_trios_espalhados()
        self.segundo_alvo()
        self.congelamento()
        self.experimental_no_relatorio()
        self.experimental_no_registro()
        self.experimental_e_o_codigo_de_saida()
        with self.subTest("entrada sem fonte"):
            ap = lido()
            ap.problemas.append("soltas/what-on-earth: sem fonte: diga o arquivo com a resposta do dono e a data")
            c = SimpleNamespace(rel=Relatorio())
            with mock.patch.object(nada_some, "experimental", return_value=True):
                nada_some.conferir_nada_some(c, {"palavras": palavras(VIDEO)}, ap)
            self.assertEqual(estados(c.rel.itens)[0], "falha")
            self.assertIn("sem fonte", c.rel.itens[0]["detalhes"][0])

    def fala_e_remocao(self):
        with self.subTest("fala em remocoes"):
            self.assertEqual(estados(conferir(self.sem_a_fala, remocoes=["falas/2"])), ["ok", "ok", "ok"])
            self.assertEqual(estados(conferir(self.sem_a_fala, remocoes=["falas/3"]))[1], "falha")
            self.assertEqual(estados(conferir(self.sem_a_solta))[2], "falha")
            self.assertEqual(estados(conferir(self.sem_a_solta, remocoes=["soltas/what-on-earth"]))[2], "ok")

    def solta_fora_de_ordem_e_trios_espalhados(self):
        with self.subTest("solta em outra ordem"):
            itens = conferir(VIDEO.replace("so what on earth is a sourdough starter", "starter sourdough a is earth on what so"))
            self.assertEqual(estados(itens), ["ok", "ok", "falha"])
            self.assertIn("solta what-on-earth (cena 2, 12:39.30 no original)", itens[2]["detalhes"][0])
        with self.subTest("trios espalhados pelo vídeo"):
            espalhada = "the flour is not " + " ".join(["blah"] * 60) + " the starter the jar is."
            itens = conferir(VIDEO.replace("the flour is not the starter the jar is.", espalhada))
            self.assertEqual(estados(itens), ["ok", "falha", "ok"])

    def segundo_alvo(self):
        with self.subTest("segundo alvo: o que o Whisper ouviu no corte aprovado passa"):
            self.assertEqual(estados(conferir(self.ouvido_no_video))[2], "falha")
            self.assertEqual(estados(conferir(self.ouvido_no_video, ouvidas=OUVIDA)), ["ok", "ok", "ok"])
        with self.subTest("segundo alvo: o texto do dono continua valendo"):
            self.assertEqual(estados(conferir(VIDEO, ouvidas=OUVIDA)), ["ok", "ok", "ok"])
        with self.subTest("segundo alvo vazio, de outra solta ou sem tempo não resgata solta que sumiu"):
            for ouvidas in ({"what-on-earth": {"texto": ""}}, {"outra-solta": OUVIDA["what-on-earth"]}, {"what-on-earth": {"de": 8.0}}):
                self.assertEqual(estados(conferir(self.sem_a_solta, ouvidas=ouvidas))[2], "falha")
            self.assertEqual(estados(conferir(self.sem_a_solta, ouvidas=OUVIDA))[2], "falha")
            self.assertEqual(estados(conferir(self.ouvido_no_video, ouvidas={"outra-solta": OUVIDA["what-on-earth"]}))[2], "falha")
        with self.subTest("o segundo alvo só vale para solta, nunca para fala"):
            falas = [dict(f, id="what-on-earth") for f in FALAS]
            so_ouvida = self.sem_a_fala.replace("so what on earth is a sourdough starter.", OUVIDA["what-on-earth"]["texto"])
            self.assertEqual(estados(conferir(so_ouvida, falas=falas, ouvidas=OUVIDA)), ["ok", "falha", "ok"])

    def congelamento(self):
        with self.subTest("congelamento: só as palavras ouvidas no tempo da solta"):
            ditas = palavras(" ".join(f"w{i}" for i in range(30)))
            soltas = [
                {"id": "a", "no_corte_3": "00:04.00", "original": {"de": 10.0, "ate": 12.0}},
                {"id": "sem-tempo", "original": {"de": 10.0, "ate": 12.0}},
                {"id": "sem-palavras", "no_corte_3": "09:00.00", "original": {"de": 10.0, "ate": 12.0}},
            ]
            achadas = congelar.soltas_ouvidas(ditas, soltas)
            self.assertEqual(list(achadas), ["a"])
            self.assertEqual(achadas["a"]["texto"], "w10 w11 w12 w13 w14 w15")
            self.assertEqual(congelar.soltas_ouvidas(ditas, [dict(soltas[0], no_corte_3="00:00.00")])["a"]["texto"], "w0 w1 w2 w3 w4 w5")
        with self.subTest("congelar grava no arquivo as palavras ouvidas de cada solta"):
            solta = {"id": "a", "texto": "hello there", "no_corte_3": "00:01.00", "original": {"de": 5.0, "ate": 6.0}, "fonte": {"arquivo": "resposta.md"}}
            with tempfile.TemporaryDirectory() as pasta:
                caminho = aprovado_numa_pasta(pasta, [solta])
                with mock.patch.object(congelar.ouvir, "ouvido", return_value={"palavras": palavras("hola there my friend. how are you")}):
                    destino = congelar.congelar(caminho, 2)[0]
                with open(destino, encoding="utf-8") as arquivo:
                    self.assertEqual(json.load(arquivo)["soltas"]["a"]["texto"], "my friend. how are")

    def experimental_no_relatorio(self):
        with self.subTest("experimental: reprovaria, sem mudar o código de saída"):
            itens = conferir(self.sem_a_fala, experimental=True)
            self.assertEqual(estados(itens), ["ok", "experimental", "ok"])
            self.assertIn("The flour is not the starter, the jar is.", itens[1]["detalhes"][0])
            self.assertEqual(estados(conferir(self.sem_a_solta, experimental=True))[2], "experimental")
            self.assertEqual(estados(conferir(VIDEO, experimental=True)), ["ok", "ok", "ok"])
            rel = Relatorio()
            rel.itens = itens
            self.assertEqual(rel.falhas(), [])
            texto = principal.texto_do_relatorio(rel, "v.mp4")
            self.assertIn("experimental: reprovaria", texto)
            self.assertIn("1 de travas experimentais reprovariam e não mudam o código de saída.", texto)

    def experimental_no_registro(self):
        with self.subTest("o registro marca a trava como experimental"):
            self.assertTrue(regras.experimental("nada-some"))
            self.assertFalse(regras.experimental("outra-trava"))
            self.assertTrue(nada_some.experimental())
        with self.subTest("a chave experimental do registro decide"):
            with mock.patch.object(regras, "experimental", return_value=False):
                self.assertFalse(nada_some.experimental())
            travas = [{"id": "a", "experimental": True}, {"id": "b", "experimental": False}, {"id": "c"}]
            with tempfile.TemporaryDirectory() as raiz:
                registro_de_teste(raiz, travas, {"regras": []})
                self.assertEqual([True, False, False], [regras.experimental(t, raiz) for t in "abc"])
            with tempfile.TemporaryDirectory() as raiz:
                registro_de_teste(raiz, travas, {})
                self.assertFalse(regras.experimental("a", raiz))

    def experimental_e_o_codigo_de_saida(self):
        with self.subTest("experimental nao muda o codigo de saida"), tempfile.NamedTemporaryFile(suffix=".mp4") as video:
            args = SimpleNamespace(congelar=False, video=video.name, parte=None, prosodia=None, legendas=None, aprovado=None, soltas=None, raiz=".", comando_montar=None, so="aprovado", ouvido=None, trechos=None, threads=2, relatorio=None, saida=None)
            for estado, codigo in (("experimental", 0), ("falha", 1)):
                rel = Relatorio()
                rel.anotar("aprovado", "x", (estado, "t", ["d"]))
                with mock.patch.object(principal, "conferir", return_value=rel):
                    self.assertEqual(uso.comando(args, lambda texto, fluxo: None), codigo)


@exige_numpy
class Congelamento(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = self.tmp.name
        self.video = os.path.join(self.pasta, "corte.mp4")
        with open(self.video, "w", encoding="utf-8") as arquivo:
            arquivo.write("video")
        with open(os.path.join(self.pasta, "resposta.md"), "w", encoding="utf-8") as arquivo:
            arquivo.write("ok")
        dados = {"edicao_aprovada": {"arquivo": self.video, "sha256": aprovado.sha256_do_arquivo(self.video), "falas": "falas-aprovadas.json", "fonte": {"arquivo": "resposta.md"}}}
        self.caminho = os.path.join(self.pasta, "aprovado.json")
        with open(self.caminho, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo)

    def test_frases_fecham_no_ponto_na_pausa_e_no_tamanho(self):
        pal = palavras("one two three. four five") + [{"palavra": "six", "inicio": 10.0, "fim": 10.3}]
        self.assertEqual([[p["palavra"] for p in f] for f in congelar.frases_do_ouvido(pal)], [["one", "two", "three."], ["four", "five"], ["six"]])
        longa = palavras(" ".join(["a"] * 60), passo=0.1)
        self.assertEqual([len(f) for f in congelar.frases_do_ouvido(longa)], [25, 25, 10])

    def test_congela_uma_vez_e_nao_transcreve_de_novo(self):
        feito = {"palavras": palavras("hello there my friend. how are you")}
        with mock.patch.object(congelar.ouvir, "ouvido", return_value=feito) as transcrever:
            destino, quantas, novo = congelar.congelar(self.caminho, 2)
            self.assertEqual((quantas, novo), (2, True))
            destino2, quantas2, novo2 = congelar.congelar(self.caminho, 2)
        self.assertEqual((destino2, quantas2, novo2), (destino, 2, False))
        self.assertEqual(transcrever.call_count, 1)
        with open(destino, encoding="utf-8") as arquivo:
            gravado = json.load(arquivo)
        self.assertEqual(gravado["sha256"], aprovado.sha256_do_arquivo(self.video))
        self.assertEqual(gravado["falas"][0]["texto"], "hello there my friend.")
        self.assertEqual(aprovado.ler(self.caminho).problemas, [])

    def test_congelar_grava_as_palavras_ouvidas_da_solta_e_o_leitor_as_traz(self):
        with open(self.caminho, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        dados["soltas"] = [{"id": "a", "texto": "hello there", "no_corte_3": "00:01.00", "original": {"de": 5.0, "ate": 6.0}, "fonte": {"arquivo": "resposta.md"}}]
        with open(self.caminho, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo)
        feito = {"palavras": palavras("hola there my friend. how are you")}
        with mock.patch.object(congelar.ouvir, "ouvido", return_value=feito):
            congelar.congelar(self.caminho, 2)
        lido_ = aprovado.ler(self.caminho)
        self.assertEqual(lido_.problemas, [])
        self.assertEqual(lido_.ouvidas["a"]["texto"], "my friend. how are")

    def test_congelar_acha_o_video_gravado_com_til(self):
        ap = SimpleNamespace(edicao={"arquivo": "~/corte.mp4", "sha256": aprovado.sha256_do_arquivo(self.video)})
        with mock.patch.dict(os.environ, HOME=self.pasta, USERPROFILE=self.pasta):
            self.assertTrue(os.path.samefile(congelar.video_da_edicao(ap)[0], self.video))

    def test_video_com_sha_diferente_do_aprovado_nao_e_congelado(self):
        with open(self.video, "w", encoding="utf-8") as arquivo:
            arquivo.write("outro")
        with mock.patch.object(congelar.ouvir, "ouvido") as transcrever, self.assertRaises(congelar.ErroDeConferencia):
            congelar.congelar(self.caminho, 2)
        transcrever.assert_not_called()


@exige_numpy
class Ligacao(unittest.TestCase):
    def test_sem_aprovado_a_trava_diz_que_nao_mediu(self):
        c = SimpleNamespace(rel=Relatorio(), quer=lambda grupo: True)
        principal.etapa_do_aprovado(c, SimpleNamespace(aprovado=None), None)
        self.assertEqual(estados(c.rel.itens), ["sem medida"] * 4)

    def test_congelar_pede_o_aprovado_que_exista(self):
        saidas = []
        args = SimpleNamespace(aprovado="/nao/existe.json", threads=2, ouvido=None)
        self.assertEqual(uso.congelar(args, lambda texto, fluxo: saidas.append(texto)), 2)
        self.assertIn("--aprovado", saidas[0])

    def test_congelar_conta_as_falas_e_diz_quando_ja_estavam(self):
        saidas = []
        with tempfile.NamedTemporaryFile() as arquivo:
            args = SimpleNamespace(aprovado=arquivo.name, threads=8, ouvido=None)
            with mock.patch.object(congelar, "congelar", side_effect=[("f.json", 3, True), ("f.json", 3, False)]) as feito:
                self.assertEqual(uso.congelar(args, lambda texto, fluxo: saidas.append(texto)), 0)
                self.assertEqual(uso.congelar(args, lambda texto, fluxo: saidas.append(texto)), 0)
        self.assertEqual(feito.call_args.args[1], 2)
        self.assertIn("3 falas congeladas", saidas[0])
        self.assertIn("não transcrevi de novo", saidas[1])


if __name__ == "__main__":
    unittest.main()
