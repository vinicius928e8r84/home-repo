import io
import itertools
import json
import os
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import medicao
    from scripts.video.conferir.base import ErroDeConferencia, Relatorio

ORCAMENTOS = {"padrao": {"cpu_s": 10, "pico_mb": 500}, "total": {"cpu_s": 100}, "checagens": {"lenta.conferir_lenta": {"cpu_s": 60, "motivo": "decodifica o vídeo inteiro"}}}


def medida(nome, cpu_s=1.0, pico_mb=100, segundos=1.0):
    return {"check": nome, "segundos": segundos, "cpu_s": cpu_s, "pico_mb": pico_mb}


def contexto():
    return SimpleNamespace(rel=medicao.RelatorioMedido())


@exige_numpy
class OrcamentoEscrito(unittest.TestCase):
    def test_o_arquivo_do_repositorio_carrega_e_todo_valor_acima_do_padrao_tem_motivo(self):
        dados = medicao.carregar()
        self.assertGreater(dados["total"]["cpu_s"], 0)
        for nome, lim in dados["checagens"].items():
            if lim.get("cpu_s", 0) > dados["padrao"]["cpu_s"] or lim.get("pico_mb", 0) > dados["padrao"]["pico_mb"]:
                self.assertTrue(lim["motivo"].strip(), nome)

    def test_orcamento_acima_do_padrao_sem_motivo_derruba_a_conferencia(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo = Path(pasta) / "o.json"
            arquivo.write_text(json.dumps({**ORCAMENTOS, "checagens": {"x.y": {"cpu_s": 99}}}), encoding="utf-8")
            with self.assertRaisesRegex(ErroDeConferencia, "sem motivo escrito em x.y"):
                medicao.carregar(arquivo)
            arquivo.write_text(json.dumps({**ORCAMENTOS, "checagens": {"x.y": {"cpu_s": 99, "motivo": "  "}}}), encoding="utf-8")
            with self.assertRaises(ErroDeConferencia):
                medicao.carregar(arquivo)
            arquivo.write_text(json.dumps(ORCAMENTOS), encoding="utf-8")
            self.assertEqual(medicao.carregar(arquivo), ORCAMENTOS)


@exige_numpy
class Medida(unittest.TestCase):
    def test_a_checagem_registra_nome_tempo_cpu_e_pico(self):
        c = contexto()
        leituras = itertools.chain([50.0], itertools.repeat(80.0))

        def lenta(c, x):
            sum(range(20_000_000))
            return x + 1

        with mock.patch.object(medicao, "arvore_mb", lambda pid: next(leituras)):
            self.assertEqual(medicao.checar(c, lenta, c, 1), 2)
        (m,) = c.rel.medicoes
        self.assertEqual(m["check"], "test_medicao.lenta")
        self.assertGreater(m["cpu_s"], 0)
        self.assertGreater(m["segundos"], 0)
        self.assertEqual(m["pico_mb"], 30)

    def test_o_pico_e_o_aumento_da_propria_checagem_e_nao_a_memoria_que_sobrou_das_anteriores(self):
        c = contexto()

        def leve(c):
            time.sleep(0.12)

        def pesada(c):
            time.sleep(0.2)

        with mock.patch.object(medicao, "arvore_mb", lambda pid: 388.0):
            medicao.checar(c, leve, c)
            medicao.checar(c, leve, c)
        self.assertEqual([m["pico_mb"] for m in c.rel.medicoes], [0, 0])
        leituras = itertools.chain([388.0], itertools.repeat(450.0))
        with mock.patch.object(medicao, "arvore_mb", lambda pid: next(leituras)):
            medicao.checar(c, pesada, c)
        self.assertEqual(c.rel.medicoes[-1]["pico_mb"], 62)

    def test_a_amostra_da_imagem_fora_do_paralelo_tambem_e_medida(self):
        from scripts.video.conferir import principal

        with mock.patch.object(principal, "amostra_da_imagem", return_value={}), tempfile.NamedTemporaryFile(suffix=".mp4") as video:
            rel = principal.conferir(video.name, principal.Opcoes(fase="amostra"))
        self.assertEqual(["amostra da imagem"], [m["check"] for m in rel.medicoes])

    def test_a_amostra_da_imagem_tem_orcamento_proprio_com_motivo(self):
        dados = medicao.carregar()
        proprio = dados["checagens"]["amostra da imagem"]
        self.assertTrue(proprio["motivo"].strip())
        self.assertGreater(proprio["cpu_s"], 164)
        self.assertEqual(medicao.estouros([medida("amostra da imagem", 164, 100)], dados), [])

    def test_a_cpu_da_tabela_fecha_com_o_do_processo_inclusive_o_que_ficou_fora_das_checagens(self):
        rel = medicao.RelatorioMedido()
        rel.medicoes = [medida("a.b", 40), medida("amostra da imagem", 20)]
        saidas = []
        with mock.patch.object(medicao, "carregar", return_value=ORCAMENTOS), mock.patch.object(medicao, "cpu_s", return_value=110.0):
            medicao.encerrar(rel, lambda texto, fluxo: saidas.append(texto), None, medicao.Processo(False, "", 10.0))
        tabela = "\n".join(saidas)
        self.assertIn("fora das checagens (processo principal)", tabela)
        self.assertIn("100.0 s de CPU", next(l for l in tabela.splitlines() if l.startswith("total:")))

    def test_a_cpu_do_pai_soma_o_dos_filhos_e_o_resto_fica_na_linha_dele(self):
        rel = medicao.RelatorioMedido()
        rel.medicoes = [medida("a.b", 40), medida("fora das checagens (som, imagem)", 5)]
        with mock.patch.object(medicao, "cpu_s", return_value=52.0):
            (fora,) = medicao.sobra_do_processo(rel.medicoes, "", 0.0)
        self.assertEqual((fora["check"], fora["cpu_s"]), ("fora das checagens (processo principal)", 7.0))

    def test_o_pico_enxerga_a_memoria_de_um_processo_filho(self):
        c = contexto()

        def filho(c):
            import subprocess
            subprocess.run(["python3", "-c", "b = bytearray(150 * 1024 * 1024); b[::4096] = b'x' * len(b[::4096]); import time; time.sleep(1.5)"], check=True)

        medicao.checar(c, filho, c)
        self.assertGreaterEqual(c.rel.medicoes[0]["pico_mb"], 150)

    @exige_numpy
    def test_o_pico_enxerga_a_memoria_do_proprio_processo(self):
        import time
        import numpy as np

        c = contexto()

        def aloca(c):
            x = np.ones(30_000_000)
            time.sleep(1)
            return x.sum()

        medicao.checar(c, aloca, c)
        self.assertGreaterEqual(c.rel.medicoes[0]["pico_mb"], 200)

    def test_sem_relatorio_medido_so_chama(self):
        c = SimpleNamespace(rel=Relatorio())
        self.assertEqual(medicao.checar(c, lambda c: 7, c), 7)

    def test_a_checagem_que_falha_ainda_aparece_na_tabela(self):
        c = contexto()

        def quebra(c):
            raise ErroDeConferencia("ruim")

        with self.assertRaises(ErroDeConferencia):
            medicao.checar(c, quebra, c)
        self.assertEqual(len(c.rel.medicoes), 1)

    def test_falta_de_memoria_diz_em_qual_checagem(self):
        c = contexto()

        def estoura(c):
            raise MemoryError()

        with self.assertRaisesRegex(ErroDeConferencia, "sem memória em test_medicao.estoura"):
            medicao.checar(c, estoura, c)
        self.assertEqual(len(c.rel.medicoes), 1)


@exige_numpy
class Estouro(unittest.TestCase):
    def test_dentro_do_orcamento_nao_acha_nada(self):
        self.assertEqual(medicao.estouros([medida("a.b", 10, 500), medida("lenta.conferir_lenta", 60)], ORCAMENTOS), [])

    def test_cpu_acima_do_orcamento_reprova_e_diz_qual(self):
        (achado,) = medicao.estouros([medida("a.b", 10.1)], ORCAMENTOS)
        self.assertIn("a.b: 10.1 s de CPU, orçamento de 10 s", achado)

    def test_memoria_acima_do_orcamento_reprova_e_diz_qual(self):
        (achado,) = medicao.estouros([medida("a.b", 1, 501)], ORCAMENTOS)
        self.assertIn("a.b: pico de 501 MB, orçamento de 500 MB", achado)

    def test_o_orcamento_escrito_com_motivo_vale_so_para_aquela_checagem(self):
        self.assertEqual(len(medicao.estouros([medida("lenta.conferir_lenta", 61)], ORCAMENTOS)), 1)
        self.assertEqual(medicao.estouros([medida("lenta.conferir_lenta", 60, 500)], ORCAMENTOS), [])
        self.assertEqual(len(medicao.estouros([medida("outra.coisa", 60)], ORCAMENTOS)), 1)

    def test_mutante_orcamento_por_segundo_de_video_cresce_com_o_video(self):
        orcamentos = {**ORCAMENTOS, "total": {"cpu_s": 9999}, "checagens": {"longa.x": {"cpu_s": 60, "cpu_por_s": 0.5, "motivo": "m"}}}
        for video_s, cpu, quantos in ((None, 61, 1), (10, 60, 0), (10, 61, 1), (400, 200, 0), (400, 201, 1)):
            with self.subTest(video_s=video_s, cpu=cpu):
                m = medida("longa.x", cpu) if video_s is None else {**medida("longa.x", cpu), "video_s": video_s}
                self.assertEqual(len(medicao.estouros([m], orcamentos)), quantos)

    def test_o_total_tambem_tem_orcamento(self):
        medidas = [medida(f"a.c{i}", 10) for i in range(11)]
        (achado,) = medicao.estouros(medidas, ORCAMENTOS)
        self.assertIn("total da conferência: 110 s de CPU, orçamento de 100 s", achado)


@exige_numpy
class Encerrar(unittest.TestCase):
    def rodar(self, medicoes, destino=None):
        rel = medicao.RelatorioMedido()
        rel.medicoes = medicoes
        saidas = []
        with mock.patch.object(medicao, "carregar", return_value=ORCAMENTOS), mock.patch.object(medicao, "cpu_s", return_value=0.0):
            codigo = medicao.encerrar(rel, lambda texto, fluxo: saidas.append(texto), destino)
        return codigo, "\n".join(saidas)

    def test_tabela_com_cada_checagem_e_o_total_no_fim(self):
        codigo, texto = self.rodar([medida("a.b", 2, 120, 3), medida("c.d", 5, 300, 6)])
        self.assertEqual(codigo, 0)
        linhas = texto.splitlines()
        self.assertIn("c.d", linhas[1])
        self.assertIn("a.b", linhas[2])
        self.assertIn("total: 9.0 s de relógio, 7.0 s de CPU, orçamento da conferência 100 s", linhas[-1])

    def test_estouro_sai_com_3_e_manda_o_conserto(self):
        codigo, texto = self.rodar([medida("a.b", 99)])
        self.assertEqual(codigo, 3)
        self.assertIn("ORÇAMENTO ESTOURADO — a.b: 99 s de CPU", texto)
        self.assertIn("orcamentos.json", texto)

    def test_grava_as_medidas_no_arquivo_pedido(self):
        with tempfile.TemporaryDirectory() as pasta:
            destino = os.path.join(pasta, "m.json")
            self.rodar([medida("a.b")], destino)
            self.assertEqual(json.loads(Path(destino).read_text(encoding="utf-8")), [medida("a.b")])

    def test_sem_medicoes_nao_imprime_nem_estoura(self):
        self.assertEqual(self.rodar([]), (0, ""))
        self.assertEqual(medicao.encerrar(Relatorio(), lambda *_: self.fail("imprimiu")), 0)


@exige_numpy
class CodigoDeSaida(unittest.TestCase):
    def rodar(self, medicoes, falha=False):
        from scripts.video import cli
        from scripts.video.conferir import principal

        rel = medicao.RelatorioMedido()
        rel.medicoes = medicoes
        if falha:
            rel.trava("regras", "x", ["problema"], "")
        erro = io.StringIO()
        with tempfile.NamedTemporaryFile(suffix=".mp4") as video, mock.patch.object(principal, "conferir", return_value=rel), mock.patch.object(medicao, "carregar", return_value=ORCAMENTOS), mock.patch.object(medicao, "cpu_s", return_value=0.0), mock.patch.dict(os.environ, {medicao.VARIAVEL: os.devnull}), \
                mock.patch("os.nice"), redirect_stdout(io.StringIO()), redirect_stderr(erro):
            codigo = cli.main(["conferir", video.name, "--sem-cache", "--paralelo", "1"])
        return codigo, erro.getvalue()

    def test_dentro_do_orcamento_o_codigo_segue_o_relatorio(self):
        self.assertEqual(self.rodar([medida("a.b")])[0], 0)
        self.assertEqual(self.rodar([medida("a.b")], falha=True)[0], 1)

    def test_estourar_o_orcamento_sai_com_3_mesmo_com_o_relatorio_limpo(self):
        codigo, erro = self.rodar([medida("a.b", 99)])
        self.assertEqual(codigo, 3)
        self.assertIn("ORÇAMENTO ESTOURADO", erro)


@exige_numpy
class SemMemoria(unittest.TestCase):
    def test_a_mensagem_diz_a_checagem_que_estava_rodando(self):
        with tempfile.TemporaryDirectory() as pasta:
            marca = os.path.join(pasta, "em-curso")
            with mock.patch.dict(os.environ, {medicao.VARIAVEL: marca}):
                c = contexto()

                def morre(c):
                    self.assertEqual(medicao.em_curso_de(marca), "test_medicao.morre")

                medicao.checar(c, morre, c)
                self.assertEqual(medicao.em_curso_de(marca), "")
                medicao.marcar("passadas.conferir_passadas")
            texto = medicao.sem_memoria("regras", 137, marca, "2G")
        self.assertIn("(out of memory) em passadas.conferir_passadas", texto)
        self.assertIn("137", texto)
        self.assertIn("2G", texto)

    def test_sem_marca_diz_que_foi_fora_das_checagens(self):
        self.assertIn("fora das checagens medidas", medicao.sem_memoria("som", -9, "/nao/existe", "2G"))

    def test_o_pai_junta_as_medidas_dos_filhos_e_o_filho_nao_julga_orcamento(self):
        from scripts.video.conferir import paralelo

        with tempfile.TemporaryDirectory() as pasta:
            a, b = os.path.join(pasta, "a.json"), os.path.join(pasta, "b.json")
            Path(a).write_text(json.dumps([medida("x.a")]), encoding="utf-8")
            Path(b).write_text(json.dumps([medida("y.b", 999)]), encoding="utf-8")
            feitos = {"a": SimpleNamespace(medidas=a), "b": SimpleNamespace(medidas=b), "c": SimpleNamespace(medidas="/nao/existe")}
            juntas = paralelo.medidas_dos_jobs(feitos)
        self.assertEqual([m["check"] for m in juntas], ["x.a", "y.b"])
        rel = medicao.RelatorioMedido()
        rel.medicoes = juntas
        with mock.patch.object(medicao, "carregar", return_value=ORCAMENTOS):
            self.assertEqual(medicao.encerrar(rel, lambda *_: None, None, medicao.Processo(True)), 0)
            self.assertEqual(medicao.encerrar(rel, lambda *_: None), 3)


@exige_numpy
class PaiJuntaDeVerdade(unittest.TestCase):
    def test_as_medidas_dos_filhos_chegam_ao_relatorio_antes_de_apagar_a_pasta(self):
        from scripts.video.conferir import paralelo, paralelo_plano
        from scripts.video.conferir.principal import Opcoes
        from scripts.video.conferir.test_paralelo import Falso

        args = SimpleNamespace(video="v.mp4", parte=None, raiz=".", comando_montar=None, prosodia=None, soltas=None, aprovado=None, legendas=None, ouvido="o.json", trechos="t", threads=2, pedacos=None, tempos=None)

        def criar(job, prefixo, app, pasta):
            h = Falso(job, [], {})
            h.saida = os.path.join(pasta, f"{job.nome}.json")
            h.medidas = os.path.join(pasta, f"{job.nome}.medidas.json")
            h.resumo = lambda: {"job": job.nome, "grupos": list(job.so), "fase": job.fase, "segundos": 1.0, "pico_rss_mb": 1, "pico_cgroup_mb": 1}
            Path(h.saida).write_text(json.dumps({"itens": []}), encoding="utf-8")
            Path(h.medidas).write_text(json.dumps([medida(f"{job.nome}.checagem")]), encoding="utf-8")
            return h

        from scripts.video.conferir.principal import GRUPOS

        rel = paralelo.conferir("v.mp4", Opcoes(cache=""), args, paralelo.Sessao(GRUPOS, 3, None, criar, lambda _: None))
        nomes = {m["check"] for m in rel.medicoes}
        self.assertIn("fundo.checagem", nomes)
        self.assertEqual(len(nomes), len(paralelo_plano.planejar(GRUPOS)))
