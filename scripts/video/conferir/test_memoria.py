import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video.conferir import cache, memoria
    from scripts.video.conferir.base import Relatorio

CHAMADAS = []


def checagem(c, extra=None):
    CHAMADAS.append(extra)
    c.rel.trava("regras", "uma checagem", ["achou algo", "e mais"] if extra else [], "tudo certo")
    c.rel.aviso("regras", "outra", ["cuidado"], "")


@exige_numpy
class ResultadoGuardado(unittest.TestCase):
    def setUp(self):
        CHAMADAS.clear()
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        raiz = Path(self.pasta.name)
        self.video = raiz / "v.mp4"
        self.video.write_bytes(b"video")
        self.lista = raiz / "parte.json"
        self.lista.write_text("{}", encoding="utf-8")
        self.trab = raiz / "trab"
        self.fonte = raiz / "fonte"
        for d in (self.trab, self.fonte):
            d.mkdir()
            (d / "dado.bin").write_bytes(b"dado")
        self.original = raiz / "original.mp4"
        self.original.write_bytes(b"original")
        self.cache = str(raiz / "cache")
        self.op = SimpleNamespace(so=("regras",), cache=self.cache, threads=2, legendas=None)
        self.parte = SimpleNamespace(arq=self.lista, trab=self.trab, trechos=[{"i": 0}], cfg={"a": 1}, pd=SimpleNamespace(x=1), fontes={"f": SimpleNamespace(video=self.original, pasta=self.fonte)})

    def conferir(self, *args, op=None, rel=None):
        c = SimpleNamespace(video=self.video, op=op or self.op, parte=self.parte, rel=rel or Relatorio())
        memoria.guardar(checagem)(c, *args)
        return c.rel.itens

    def tocar(self, caminho, conteudo):
        caminho.write_bytes(conteudo)
        os.utime(caminho, ns=(1, 1))

    def test_a_segunda_vez_devolve_os_mesmos_itens_sem_rodar_a_checagem(self):
        primeira = self.conferir()
        segunda = self.conferir()
        self.assertEqual(CHAMADAS, [None])
        self.assertEqual(primeira, segunda)
        self.assertEqual([i["nome"] for i in segunda], ["uma checagem", "outra"])

    def test_os_itens_de_antes_ficam_e_os_novos_entram_na_ordem(self):
        rel = Relatorio()
        rel.sem_medida("fala", "antes", "x")
        self.conferir(rel=rel)
        rel2 = Relatorio()
        rel2.sem_medida("fala", "antes", "x")
        self.conferir(rel=rel2)
        self.assertEqual(rel.itens, rel2.itens)
        self.assertEqual([i["nome"] for i in rel2.itens], ["antes", "uma checagem", "outra"])
        self.assertEqual(CHAMADAS, [None])

    def test_sem_pasta_de_cache_roda_sempre_e_nao_guarda(self):
        op = SimpleNamespace(**{**vars(self.op), "cache": ""})
        self.conferir(op=op)
        self.conferir(op=op)
        self.assertEqual(len(CHAMADAS), 2)
        self.assertFalse(os.path.exists(self.cache))

    def test_mutante_video_trocado(self):
        self.conferir()
        self.video.write_bytes(b"video diferente")
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_lista_de_cortes_editada(self):
        self.conferir()
        self.lista.write_text('{"a": 2}', encoding="utf-8")
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_trecho_da_lista_mudou(self):
        self.conferir()
        self.parte.trechos = [{"i": 0, "fim": 9}]
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_padrao_do_montar_mudou(self):
        self.conferir()
        self.parte.pd = SimpleNamespace(x=2)
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_arquivo_da_pasta_de_trabalho_mudou(self):
        self.conferir()
        self.tocar(self.trab / "dado.bin", b"dado novo")
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_arquivo_novo_na_pasta_de_trabalho(self):
        self.conferir()
        (self.trab / "novo.bin").write_bytes(b"x")
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_arquivo_da_fonte_mudou(self):
        self.conferir()
        self.tocar(self.fonte / "dado.bin", b"outro dado")
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_original_trocado(self):
        self.conferir()
        self.tocar(self.original, b"original trocado")
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_argumento_diferente_inclusive_um_pixel_da_amostra(self):
        import numpy as np

        quadros = np.zeros((2, 3, 3), np.uint8)
        self.conferir({"quadros": quadros})
        quadros[1, 1, 1] = 1
        self.conferir({"quadros": quadros})
        self.conferir({"quadros": quadros})
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_outra_opcao_do_conferir(self):
        self.conferir()
        self.conferir(op=SimpleNamespace(**{**vars(self.op), "so": ("regras", "estilo")}))
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_arquivo_de_opcao_editado(self):
        legendas = Path(self.pasta.name) / "l.ass"
        legendas.write_text("um", encoding="utf-8")
        op = SimpleNamespace(**{**vars(self.op), "legendas": str(legendas)})
        self.conferir(op=op)
        legendas.write_text("dois", encoding="utf-8")
        self.conferir(op=op)
        self.assertEqual(len(CHAMADAS), 2)

    def test_threads_nao_entram_na_chave(self):
        self.conferir()
        self.conferir(op=SimpleNamespace(**{**vars(self.op), "threads": 1}))
        self.assertEqual(len(CHAMADAS), 1)

    def test_mutante_codigo_da_checagem_mudou(self):
        self.conferir()
        with mock.patch.object(cache, "assinatura_do_codigo", return_value="outro-codigo"):
            self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_versao_do_ffmpeg_mudou(self):
        self.conferir()
        with mock.patch.object(cache, "versao_do_ffmpeg", return_value="ffmpeg version 99"):
            self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_mutante_versao_de_biblioteca_mudou(self):
        self.conferir()
        with mock.patch.object(cache, "versao_do_pacote", return_value="99.0"):
            self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_resultado_com_reprovacao_volta_igual(self):
        primeira = self.conferir("falha")
        segunda = self.conferir("falha")
        self.assertEqual(CHAMADAS, ["falha"])
        self.assertEqual(primeira, segunda)
        self.assertEqual(segunda[0]["estado"], "falha")
        self.assertEqual(segunda[0]["detalhes"], ["achou algo", "e mais"])

    def test_o_nome_e_o_modulo_da_checagem_continuam_os_mesmos(self):
        guardada = memoria.guardar(checagem)
        self.assertEqual((guardada.__name__, guardada.__module__), (checagem.__name__, checagem.__module__))

    def test_mutante_video_trocado_com_o_mesmo_tamanho_e_a_mesma_data(self):
        original = os.urandom(20 * 1024 * 1024)
        self.tocar(self.video, original)
        self.conferir()
        self.tocar(self.video, bytes(len(original)))
        self.assertEqual(os.stat(self.video).st_size, len(original))
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_o_mesmo_video_nao_mede_de_novo_e_o_hash_e_de_tudo_o_arquivo(self):
        self.tocar(self.video, os.urandom(3 * cache.BLOCO + 5))
        self.conferir()
        self.conferir()
        self.assertEqual(len(CHAMADAS), 1)
        dados = Path(self.video).read_bytes()
        cauda = dados[:-1] + bytes([dados[-1] ^ 1])
        self.tocar(self.video, cauda)
        self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def regras(self, texto):
        pasta = Path(self.pasta.name) / "docs" / "video" / "regras"
        pasta.mkdir(parents=True, exist_ok=True)
        (pasta / "fala.json").write_text(texto, encoding="utf-8")

    def test_mutante_regra_marcada_como_nao_experimental(self):
        self.regras('{"regras": [{"travas": [{"id": "bloco-trocado-na-pausa", "experimental": true}]}]}')
        with mock.patch.object(cache, "RAIZ_DAS_REGRAS", self.pasta.name):
            self.conferir()
            self.regras('{"regras": [{"travas": [{"id": "bloco-trocado-na-pausa"}]}]}')
            self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_a_regra_igual_nao_mede_de_novo_e_o_registro_do_repositorio_entra(self):
        self.regras("{}")
        with mock.patch.object(cache, "RAIZ_DAS_REGRAS", self.pasta.name):
            self.conferir()
            self.conferir()
        self.assertEqual(len(CHAMADAS), 1)
        self.assertIn("fala.json", [a.name for a in cache.arquivos_das_regras()])

    def test_mutante_versao_do_pillow_mudou(self):
        self.assertIn("pillow", cache.PACOTES)
        self.conferir()
        antes = cache.versao_do_pacote

        def outra(nome):
            return "99.0" if nome.lower() == "pillow" else antes(nome)

        with mock.patch.object(cache, "versao_do_pacote", outra):
            self.conferir()
        self.assertEqual(len(CHAMADAS), 2)

    def test_toda_biblioteca_de_fora_que_as_checagens_guardadas_importam_entra_na_chave(self):
        from scripts.video.conferir import bordas, imagem, passada_parte, sincronia, ultima_palavra

        arquivos = cache.arquivos_do_codigo(bordas, ultima_palavra, sincronia, passada_parte, imagem)
        pacotes = {v.split("=")[0] for v in cache.versoes_das_ferramentas(arquivos)}
        self.assertLessEqual({"pillow", "numpy", "scipy", "opencv-python-headless", "praat-parselmouth"}, pacotes)

    def test_mutante_biblioteca_de_fora_nova_numa_checagem_entra_na_chave_sem_ser_citada(self):
        modulo = Path(self.pasta.name) / "checagem_nova.py"
        modulo.write_text("import zzz_lib\nfrom zzz_outra.sub import x\n", encoding="utf-8")
        with mock.patch.object(cache, "donos_dos_modulos", return_value={"zzz_lib": ["zzz-dist"], "zzz_outra": ["zzz-outra-dist"]}):
            nomes = {v.split("=")[0] for v in cache.versoes_das_ferramentas([modulo])}
            antes = cache.assinatura_do_codigo(modulo)
            with mock.patch.object(cache, "versao_do_pacote", lambda p: "2.0" if p == "zzz-dist" else "1.0"):
                depois = cache.assinatura_do_codigo(modulo)
        self.assertLessEqual({"zzz-dist", "zzz-outra-dist"}, nomes)
        self.assertNotEqual(antes, depois)
