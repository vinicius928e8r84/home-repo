import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.video.montar.exige_numpy import exige_numpy


@exige_numpy
class CacheDasMedidas(unittest.TestCase):
    def setUp(self):
        from scripts.video.conferir import cache

        self.cache = cache
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.video = os.path.join(self.pasta.name, "v.mp4")
        with open(self.video, "wb") as f:
            f.write(b"abc")
        self.dir = os.path.join(self.pasta.name, "c")
        self.chamadas = 0

    def quem(self):
        return self.cache.identidade_do_arquivo(self.video)

    def fazer(self):
        self.chamadas += 1
        return {"a": [1, 2], "b": "x"}

    def test_a_segunda_vez_vem_do_cache(self):
        for _ in range(2):
            self.assertEqual(self.cache.lembrar_json(self.dir, self.quem(), ("t", 1), self.fazer), {"a": [1, 2], "b": "x"})
        self.assertEqual(self.chamadas, 1)

    def test_dado_diferente_ou_video_mudado_mede_de_novo(self):
        self.cache.lembrar_json(self.dir, self.quem(), ("t", 1), self.fazer)
        self.cache.lembrar_json(self.dir, self.quem(), ("t", 2), self.fazer)
        with open(self.video, "ab") as f:
            f.write(b"d")
        self.cache.lembrar_json(self.dir, self.quem(), ("t", 1), self.fazer)
        self.assertEqual(self.chamadas, 3)

    def test_sem_pasta_nao_guarda_nada(self):
        self.cache.lembrar_json("", self.quem(), ("t",), self.fazer)
        self.cache.lembrar_json("", self.quem(), ("t",), self.fazer)
        self.assertEqual(self.chamadas, 2)
        self.assertFalse(os.path.exists(self.dir))

    def test_amostra_volta_igual_do_cache(self):
        import numpy as np

        def amostra():
            self.chamadas += 1
            return {"taxa": 6, "classes": ["a", "camera"], "mudou": np.array([0.0, 0.5]), "quadros": np.zeros((1, 2, 2), np.uint8)}

        primeira = self.cache.lembrar_amostra(self.dir, self.quem(), ("i",), amostra)
        segunda = self.cache.lembrar_amostra(self.dir, self.quem(), ("i",), amostra)
        self.assertEqual(self.chamadas, 1)
        self.assertEqual(segunda["classes"], primeira["classes"])
        self.assertEqual(segunda["taxa"], 6)
        self.assertTrue((segunda["mudou"] == primeira["mudou"]).all())

    def test_arquivo_ilegivel_cai_na_identidade_do_arquivo(self):
        self.assertEqual(self.cache.identidade_do_audio(self.video), [*self.quem(), self.cache.resumo_dos_bytes(self.video)])

    @unittest.skipUnless(shutil.which("ffmpeg"), "precisa de ffmpeg")
    def test_so_o_audio_conta_para_a_chave_da_transcricao(self):
        azul = os.path.join(self.pasta.name, "a.mp4")
        base = ["ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y"]
        subprocess.run(base + ["-f", "lavfi", "-i", "color=c=blue:s=64x64:d=1:r=10", "-f", "lavfi", "-i", "sine=frequency=440:d=1", "-shortest", "-c:a", "aac", azul], check=True)
        outro = os.path.join(self.pasta.name, "b.mp4")
        subprocess.run(base + ["-i", azul, "-vf", "negate", "-c:a", "copy", outro], check=True)
        self.assertNotEqual(self.cache.identidade_do_arquivo(azul)[1:], self.cache.identidade_do_arquivo(outro)[1:])
        self.assertEqual(self.cache.identidade_do_audio(azul), self.cache.identidade_do_audio(outro))
        self.assertEqual(self.cache.identidade_do_audio(azul)[0], "audio")


PASTA = Path(__file__).resolve().parent
VIDEO = PASTA.parent


def mudando(cache, arquivo):
    alvo = Path(arquivo).resolve()
    real = cache.ler
    return mock.patch.object(cache, "ler", side_effect=lambda c: real(c) + (b"#" if Path(c).resolve() == alvo else b""))


@exige_numpy
class ChavesDeCada(unittest.TestCase):
    def setUp(self):
        import numpy as np

        from scripts.video.conferir import cache, ouvir, principal

        self.np, self.cache, self.ouvir, self.principal = np, cache, ouvir, principal
        self.pasta = tempfile.TemporaryDirectory()
        self.addCleanup(self.pasta.cleanup)
        self.video = os.path.join(self.pasta.name, "v.mp4")
        with open(self.video, "wb") as f:
            f.write(b"abc")
        self.dir = os.path.join(self.pasta.name, "c")
        self.medidas = 0

    def contar_json(self, *args, **kw):
        self.medidas += 1
        return {"a": [1]}

    def contar(self, *args, **kw):
        self.medidas += 1
        return {"taxa": 6, "classes": ["a"], "mudou": self.np.zeros(1), "quadros": self.np.zeros((1, 2, 2), self.np.uint8)}

    def ouvir_com(self, mapa=None, atraso=0.0):
        mapa = mapa or ({"frase": "a"},)
        op = SimpleNamespace(cache=self.dir, ouvido=None, threads=1)
        with mock.patch.object(self.ouvir, "sondar", return_value={}), mock.patch.object(self.ouvir, "atraso_do_som", return_value=atraso), \
                mock.patch.object(self.ouvir, "ouvir_o_video", side_effect=self.contar_json):
            self.ouvir.ouvido_guardado(self.video, mapa, op)

    def varrer_com(self, janelas=((0, 1),)):
        c = SimpleNamespace(video=self.video, parte=object(), quer=lambda g: g == "fundo", lembrar=lambda _, fazer: fazer(), op=SimpleNamespace(cache=self.dir))
        with mock.patch.object(self.principal.varredura, "janelas_de_mapa", return_value=janelas), mock.patch.object(self.principal, "varrer_o_mapa", side_effect=self.contar_json), \
                mock.patch.object(self.principal.fundo, "conferir_fundo"):
            self.principal.etapa_do_mapa(c)

    def imagem_com(self, provas=("a",)):
        c = SimpleNamespace(video=self.video, parte=object(), op=SimpleNamespace(cache=self.dir))
        with mock.patch.object(self.principal.imagem, "provas_da_parte", return_value=provas), mock.patch.object(self.principal.imagem, "amostrar", side_effect=self.contar):
            self.principal.amostra_da_imagem(c)

    def exige_medir_de_novo(self, rodar, alterar=None, **como):
        rodar()
        rodar()
        self.assertEqual(self.medidas, 1)
        if alterar is None:
            rodar(**como)
        else:
            with alterar:
                rodar()
        self.assertEqual(self.medidas, 2)

    def test_mutante_a_fala_mede_de_novo_se_mudar_o_atraso_ou_o_mapa(self):
        self.exige_medir_de_novo(self.ouvir_com, atraso=0.2)

    def test_mutante_a_fala_mede_de_novo_com_outro_mapa_de_prosodia(self):
        self.exige_medir_de_novo(self.ouvir_com, mapa=({"frase": "b"},))

    def test_mutante_a_fala_mede_de_novo_se_mudar_cada_arquivo_de_que_depende(self):
        for arquivo in (PASTA / "ouvir.py", PASTA / "base.py", PASTA / "limites.json", VIDEO / "transcricao.py", VIDEO / "prosodia.py", VIDEO / "medir.py", VIDEO / "audio.py", VIDEO / "fala.py"):
            with self.subTest(arquivo=arquivo.name):
                self.pasta_nova()
                self.exige_medir_de_novo(self.ouvir_com, mudando(self.cache, arquivo))

    def test_mutante_a_varredura_mede_de_novo_se_mudar_as_janelas(self):
        self.exige_medir_de_novo(self.varrer_com, janelas=((0, 2),))

    def test_mutante_a_varredura_mede_de_novo_se_mudar_cada_arquivo_de_que_depende(self):
        for arquivo in (PASTA / "cursor.py", PASTA / "cursor-modelo.json", PASTA / "base.py", PASTA / "limites.json", PASTA / "fundo.py", PASTA / "fantasma.py", PASTA / "morfologia.py", PASTA / "cinza.py", PASTA / "varredura.py", PASTA / "varredura_cena.py", PASTA / "por_cena.py"):
            with self.subTest(arquivo=arquivo.name):
                self.pasta_nova()
                self.exige_medir_de_novo(self.varrer_com, mudando(self.cache, arquivo))

    def test_mutante_a_amostra_de_imagem_mede_de_novo_se_mudarem_as_provas(self):
        self.exige_medir_de_novo(self.imagem_com, provas=("b",))

    def test_mutante_a_amostra_de_imagem_mede_de_novo_se_mudar_cada_arquivo_de_que_depende(self):
        for arquivo in (PASTA / "imagem.py", PASTA / "base.py", PASTA / "limites.json"):
            with self.subTest(arquivo=arquivo.name):
                self.pasta_nova()
                self.exige_medir_de_novo(self.imagem_com, mudando(self.cache, arquivo))

    def pasta_nova(self):
        self.medidas = 0
        self.dir = tempfile.mkdtemp(dir=self.pasta.name)

    def test_mutante_a_chave_depende_do_arquivo_e_dos_dados(self):
        base = self.cache.chave(["a", 1, 2], ("x", 1))
        self.assertNotEqual(base, self.cache.chave(["a", 1, 3], ("x", 1)))
        self.assertNotEqual(base, self.cache.chave(["a", 1, 2], ("x", 2)))
        self.assertNotEqual(base, self.cache.chave(["b", 1, 2], ("x", 1)))

    def test_mutante_a_identidade_do_arquivo_muda_com_o_tamanho_e_com_a_data(self):
        antes = self.cache.identidade_do_arquivo(self.video)
        os.utime(self.video, ns=(1, antes[2] + 1))
        depois = self.cache.identidade_do_arquivo(self.video)
        self.assertEqual(antes[:2], depois[:2])
        self.assertNotEqual(antes, depois)
        with open(self.video, "ab") as f:
            f.write(b"d")
        self.assertNotEqual(depois[1], self.cache.identidade_do_arquivo(self.video)[1])


@exige_numpy
class DependenciasDoCodigo(unittest.TestCase):
    def test_um_modulo_novo_que_o_modulo_importa_entra_na_assinatura_sem_ser_citado(self):
        from scripts.video.conferir import cache

        with tempfile.TemporaryDirectory() as pasta, mock.patch.object(cache, "RAIZ", Path(pasta).resolve()):
            pacote = Path(pasta).resolve() / "scripts" / "m"
            pacote.mkdir(parents=True)
            (pacote / "__init__.py").write_text("")
            (pacote / "a.py").write_text("from scripts.m import b\n")
            (pacote / "b.py").write_text("import scripts.m.c\nDADOS = 'dados.json'\n")
            (pacote / "c.py").write_text("X = 1\n")
            (pacote / "dados.json").write_text("[1]")
            antes = cache.assinatura_do_codigo(pacote / "a.py")
            self.assertEqual(antes, cache.assinatura_do_codigo(pacote / "a.py"))
            for alvo in ("a.py", "b.py", "c.py", "dados.json"):
                with mudando(cache, pacote / alvo):
                    self.assertNotEqual(antes, cache.assinatura_do_codigo(pacote / "a.py"), alvo)


if __name__ == "__main__":
    unittest.main()


@exige_numpy
class VersoesNaAssinatura(unittest.TestCase):
    def test_mutante_trocar_a_versao_do_whisper_ou_do_ffmpeg_muda_a_assinatura(self):
        from scripts.video.conferir import cache

        modulo = Path(cache.__file__)
        antes = cache.assinatura_do_codigo(modulo)
        with mock.patch.object(cache, "versao_do_pacote", lambda nome: "9.9" if nome == "faster-whisper" else "1"):
            self.assertNotEqual(antes, cache.assinatura_do_codigo(modulo))
        with mock.patch.object(cache, "versao_do_ffmpeg", lambda: "ffmpeg version 99"):
            self.assertNotEqual(antes, cache.assinatura_do_codigo(modulo))


class PlanoDaParteNaEtapaMedida(unittest.TestCase):
    def test_janelas_e_assinatura_sao_calculadas_dentro_da_etapa_medida(self):
        from scripts.video.conferir import principal

        passos = []
        c = SimpleNamespace(video="v.mp4", parte=object(), quer=lambda g: g == "fundo", lembrar=lambda _, fazer: fazer(), op=SimpleNamespace(cache=""), rel=None)

        def etapa(_c, nome, fazer):
            passos.append("entrou")
            try:
                return fazer()
            finally:
                passos.append("saiu")

        def janelas(_p):
            passos.append("janelas")
            return [(0, 1)]

        with mock.patch.object(principal.medicao, "etapa", side_effect=etapa), mock.patch.object(principal.varredura, "janelas_de_mapa", side_effect=janelas), \
                mock.patch.object(principal.cache, "assinatura_do_codigo", side_effect=lambda *_: passos.append("assinatura") or "x"), mock.patch.object(principal, "varrer_o_mapa", return_value={}), \
                mock.patch.object(principal.cache, "identidade_do_video", return_value=["v"]), mock.patch.object(principal.fundo, "conferir_fundo"):
            principal.etapa_do_mapa(c)
        self.assertEqual(passos[:4], ["entrou", "janelas", "assinatura", "saiu"])
