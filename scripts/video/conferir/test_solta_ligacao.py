import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video import cli
    from scripts.video.conferir import principal, solta_parte
    from scripts.video.conferir.base import FALHA, Relatorio

POTEIRO = {"fonte": "grav_1", "texto": "Potato, Lauren Tan, obviously.", "de": 1730.7, "ate": 1736.0, "decisao": "fica", "quem": "dono", "motivo": "a pergunta é dele"}
FALA = "Potato Lauren Tan obviously and more"
TRECHOS = [
    {"fonte": "grav_1", "inicio": 1730.5, "fim": 1736.5},
    {"fonte": "grav_1", "inicio": 2000.0, "fim": 2005.0},
    {"fonte": "grav_2", "inicio": 1730.5, "fim": 1736.5},
    {"fonte": "grav_1", "inicio": 1736.0, "fim": 1740.0},
    {"fonte": "grav_1", "inicio": 1725.0, "fim": 1730.7},
]
NO_VIDEO = [{"k": k, "t0": 10.0 + 40 * k, "t1": 16.0 + 40 * k} for k in range(len(TRECHOS))]


def ouvidas(texto, inicio):
    return [{"inicio": inicio + i * 0.5, "palavra": p} for i, p in enumerate(texto.split())]


def ouvido_de(*falas):
    return {"palavras": [p for texto, inicio in falas for p in ouvidas(texto, inicio)]}


def conferencia(so=("soltas",), parte=True, arquivo="d.json"):
    P = SimpleNamespace(trechos=TRECHOS, cfg={}, rel=str) if parte else None
    return SimpleNamespace(rel=Relatorio(), op=SimpleNamespace(soltas=arquivo), parte=P, quer=lambda g: g in so, lembrar=lambda _, f: f())


def estados(c):
    return [i["estado"] for i in c.rel.itens]


@exige_numpy
class Ligacao(unittest.TestCase):
    def no_video(self, c, decisoes, ouvido, experimental=False):
        with mock.patch.object(solta_parte, "trechos_no_video", return_value=NO_VIDEO), mock.patch.object(solta_parte.solta, "ler_decisoes", return_value=decisoes), \
                mock.patch.object(solta_parte, "experimental", return_value=experimental):
            solta_parte.conferir_soltas_no_video(c, ouvido)
        return estados(c)

    def test_a_janela_do_video_so_vale_onde_a_gravacao_da_fala_foi_posta(self):
        c = conferencia()
        com_janela = ouvidas("a b c", 9.5) + ouvidas("d", 16.9) + ouvidas("e", 17.5) + ouvidas("f", 52.0) + ouvidas("g", 92.0) + ouvidas("h", 132.0) + ouvidas("i", 172.0) + ouvidas("j", 0.0)
        with mock.patch.object(solta_parte, "trechos_no_video", return_value=NO_VIDEO):
            achadas = solta_parte.janela_no_video(c, POTEIRO, {"palavras": com_janela})
            self.assertEqual(["a", "b", "c", "d"], [p["palavra"] for p in achadas])
            self.assertEqual([], solta_parte.janela_no_video(c, {**POTEIRO, "de": 5000.0, "ate": 5001.0}, {"palavras": com_janela}))

    def test_fala_que_fica_so_conta_se_e_ouvida_dentro_da_janela_dela(self):
        self.assertEqual(["ok"], self.no_video(conferencia(), [POTEIRO], ouvido_de((FALA, 11.0))))
        fora = self.no_video(conferencia(), [POTEIRO], ouvido_de((FALA, 52.0), ("nothing else", 11.0)))
        self.assertEqual(["falha"], fora)
        self.assertEqual(["falha"], self.no_video(conferencia(), [POTEIRO], ouvido_de()))
        self.assertEqual(["experimental"], self.no_video(conferencia(), [POTEIRO], ouvido_de(), experimental=True))
        self.assertEqual(["ok"], self.no_video(conferencia(), [{**POTEIRO, "decisao": "sai"}], ouvido_de()))

    def test_decisao_defeituosa_nao_quebra_a_conferencia_no_video(self):
        sem_de = {k: v for k, v in POTEIRO.items() if k != "de"}
        c = conferencia()
        self.assertEqual(["ok"], self.no_video(c, [sem_de, {**POTEIRO, "de": "1730.7"}], ouvido_de((FALA, 11.0))))
        self.assertIn("0 falas", c.rel.itens[0]["texto"])
        c = conferencia(arquivo=None)
        self.assertEqual([], self.no_video(c, [POTEIRO], ouvido_de()))

    def test_etapa_do_video_so_roda_com_o_grupo_pedido_e_a_lista_de_cortes(self):
        with mock.patch.object(solta_parte, "conferir_soltas_no_video") as conferir:
            solta_parte.etapa_do_video(conferencia(), "ouvido")
            conferir.assert_called_once()
            self.assertEqual("ouvido", conferir.call_args.args[1])
            solta_parte.etapa_do_video(conferencia(so=("fala",)), "ouvido")
            solta_parte.etapa_do_video(conferencia(parte=False), "ouvido")
            conferir.assert_called_once()

    def test_etapa_do_corte_diz_quando_nao_ha_lista_e_confere_quando_ha(self):
        with mock.patch.object(solta_parte, "conferir_soltas") as conferir:
            solta_parte.etapa_do_corte(conferencia())
            conferir.assert_called_once()
            solta_parte.etapa_do_corte(conferencia(so=("fala",)))
            conferir.assert_called_once()
            sem_lista = conferencia(parte=False)
            solta_parte.etapa_do_corte(sem_lista)
            conferir.assert_called_once()
            self.assertEqual(["sem medida"], estados(sem_lista))
            fora = conferencia(so=("fala",), parte=False)
            solta_parte.etapa_do_corte(fora)
            self.assertEqual([], estados(fora))

    def test_arquivo_das_decisoes_vem_da_linha_de_comando_ou_da_lista_de_cortes(self):
        c = conferencia(arquivo="de-fora.json")
        c.parte.cfg = {"soltas": "da-lista.json"}
        self.assertEqual("de-fora.json", solta_parte.arquivo_das_decisoes(c))
        c.op.soltas = None
        self.assertEqual("da-lista.json", solta_parte.arquivo_das_decisoes(c))
        c.parte.cfg = {}
        self.assertIsNone(solta_parte.arquivo_das_decisoes(c))

    def test_cobertura_minima_da_lista_de_cortes_vale_so_para_a_parte(self):
        P = SimpleNamespace(cfg={}, pd=SimpleNamespace(regras=SimpleNamespace(cobertura_minima=0.6)))
        self.assertEqual(0.6, solta_parte.cobertura_minima(P))
        P.cfg = {"cobertura_minima": "0.9"}
        self.assertEqual(0.9, solta_parte.cobertura_minima(P))


@exige_numpy
class LigacaoNoConferir(unittest.TestCase):
    def test_a_fala_no_video_e_chamada_pela_etapa_da_fala(self):
        c = SimpleNamespace(rel=Relatorio(), parte=None, video="v.mp4", quer=lambda g: g == "soltas", op=SimpleNamespace(experimentais=True))
        op = SimpleNamespace(prosodia=(), threads=1, ouvido=None, legendas=None, trechos_saida=None)
        with mock.patch.object(principal.ouvir, "ouvido", return_value="ouvido"), mock.patch.object(principal.ouvir, "medidas_do_ouvido", return_value={}), \
                mock.patch.object(principal.solta_parte, "etapa_do_video") as etapa:
            principal.etapa_da_fala(c, op)
        etapa.assert_called_once_with(c, "ouvido")

    def test_a_etapa_do_corte_chama_o_grupo_e_so_a_etapa_da_fala_corre_com_a_lista(self):
        c = SimpleNamespace(rel=Relatorio(), parte=None, video="v.mp4", quer=lambda g: g == "soltas", op=SimpleNamespace(experimentais=True))
        principal.etapa_do_corte(c)
        self.assertEqual(["sem medida"], estados(c))
        for parte, so, chamada in ((object(), ("soltas",), 1), (None, ("soltas",), 0), (object(), ("compressao",), 0)):
            op = SimpleNamespace(so=so)
            with mock.patch.object(principal, "Conferencia", return_value=SimpleNamespace(parte=parte, quer=lambda g, so=so: g in so, rel="r")), \
                    mock.patch.object(principal, "etapa_do_arquivo"), mock.patch.object(principal, "etapa_do_corte"), mock.patch.object(principal, "etapa_da_fala") as fala:
                self.assertEqual("r", principal.conferir("v.mp4", op))
            self.assertEqual(chamada, fala.call_count, (parte, so))

    def test_relatorio_mostra_o_grupo_e_o_experimental_nao_muda_o_codigo_de_saida(self):
        rel = Relatorio()
        rel.trava_experimental("soltas", "toda fala fora do roteiro tem decisão", ["falta decisão"], "ok")
        texto = principal.texto_do_relatorio(rel, "v.mp4")
        self.assertIn("## soltas", texto)
        self.assertIn("**experimental: reprovaria** — toda fala fora do roteiro", texto)
        self.assertIn("1 de travas experimentais reprovariam", texto)
        self.assertNotIn("experimentais", principal.texto_do_relatorio(Relatorio(), "v.mp4"))
        self.assertEqual((0, 1), (self.saida(rel), self.saida(self.com(FALHA))))

    def com(self, estado):
        rel = Relatorio()
        rel.anotar("soltas", "x", (estado, "t", ()))
        return rel

    def saida(self, rel):
        with tempfile.TemporaryDirectory() as pasta:
            arquivos = [os.path.join(pasta, n) for n in ("v.mp4", "d.json")]
            for arquivo in arquivos:
                open(arquivo, "w", encoding="utf-8").close()
            with mock.patch("os.nice"), mock.patch.dict(os.environ, {"CONFERIR_EM_CURSO": os.devnull}), mock.patch.object(principal, "conferir", return_value=rel) as conferir, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
                codigo = cli.main(["conferir", arquivos[0], "--so", "soltas", "--soltas", arquivos[1]])
                self.assertEqual(arquivos[1], conferir.call_args.args[1].soltas)
                self.assertEqual(("soltas",), conferir.call_args.args[1].so)
                self.assertEqual(2, cli.main(["conferir", arquivos[0], "--soltas", os.path.join(pasta, "nada.json")]))
            return codigo
