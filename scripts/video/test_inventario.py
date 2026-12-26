import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video import inventario

SAIDAS_DO_FFPROBE = Path(__file__).parent / "dados_de_teste" / "inventario"
SONDAS = {
    "sf-v3 a.mp4": (100.0, 1920, 1080),
    "sf-v3 b.mp4": (20.25, 1920, 1080),
    "sf-v3 pequeno.mp4": (10.0, 1280, 720),
    "ISO-camera a.mkv": (99.9, 1280, 720),
}


def sonda(duracao, largura, altura):
    return {"duracao_s": duracao, "largura": largura, "altura": altura, "erro": None}


def sonda_falsa(caminho):
    achada = SONDAS.get(os.path.basename(caminho))
    return sonda(*achada) if achada else {"duracao_s": None, "largura": None, "altura": None, "erro": "Invalid data found"}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.pasta = os.path.join(self.tmp.name, "gravacao")
        self.escrever("s1/sf-v3 a.mp4", b"aaa")
        self.escrever("s1/ISO-camera a.mkv", b"bbbb")
        self.escrever("s2/sf-v3 b.mp4", b"cc")
        self.escrever("s2/notas.txt", b"nao e video")
        patch = mock.patch.object(inventario, "sondar", sonda_falsa)
        patch.start()
        self.addCleanup(patch.stop)

    def escrever(self, relativo, conteudo, raiz=None):
        caminho = os.path.join(raiz or self.pasta, relativo)
        os.makedirs(os.path.dirname(caminho), exist_ok=True)
        with open(caminho, "wb") as arquivo:
            arquivo.write(conteudo)


class SoOsOriginais(Base):
    def test_lista_so_os_sf_v3_mp4_e_conta_o_resto_como_ignorado(self):
        resultado = inventario.inventariar(self.pasta)
        self.assertEqual([s["sessao"] for s in resultado["sessoes"]], ["s1", "s2"])
        self.assertEqual(resultado["totais"]["arquivos"], 2)
        self.assertEqual(sorted(resultado["ignorados"]), [os.path.join("s1", "ISO-camera a.mkv"), os.path.join("s2", "notas.txt")])
        self.assertEqual(resultado["totais"]["ignorados"], 2)

    def test_o_iso_nao_entra_nem_na_duracao_nem_no_sha256(self):
        resultado = inventario.inventariar(self.pasta)
        self.assertEqual([s["duracao_s"] for s in resultado["sessoes"]], [100.0, 20.25])
        nomes = [a["arquivo"] for s in resultado["sessoes"] for a in s["arquivos"]]
        self.assertEqual(nomes, [os.path.join("s1", "sf-v3 a.mp4"), os.path.join("s2", "sf-v3 b.mp4")])

    def test_so_o_mp4_com_prefixo_sf_v3_e_original(self):
        casos = {"sf-v3 2026-12-12 22-35-17.mp4": True, "SF-V3 x.MP4": True, "sf-v3 x.mkv": False, "ISO-tela1 x.mp4": False, "outro.mp4": False}
        self.assertEqual({n: inventario.e_original(n) for n in casos}, casos)


class Resolucao(Base):
    def test_cada_original_guarda_a_resolucao(self):
        resultado = inventario.inventariar(self.pasta)
        self.assertEqual([a["resolucao"] for s in resultado["sessoes"] for a in s["arquivos"]], ["1920x1080", "1920x1080"])

    def test_original_que_nao_e_1920x1080_e_recusado_com_o_motivo(self):
        self.escrever("s3/sf-v3 pequeno.mp4", b"x")
        resultado = inventario.inventariar(self.pasta)
        self.assertEqual(len(resultado["sessoes"]), 2)
        recusado = resultado["recusados"][0]
        self.assertEqual(recusado["arquivo"], os.path.join("s3", "sf-v3 pequeno.mp4"))
        self.assertEqual(recusado["recusado"], "o original precisa ter 1920x1080 e este tem 1280x720")
        self.assertEqual(resultado["totais"]["recusados"], 1)
        self.assertNotIn("sha256", recusado)

    def test_recusado_sai_no_resumo_e_a_pasta_tem_problema(self):
        self.escrever("s3/sf-v3 pequeno.mp4", b"x")
        resultado = inventario.inventariar(self.pasta)
        self.assertIn("recusado: " + os.path.join("s3", "sf-v3 pequeno.mp4") + ": o original precisa ter 1920x1080", inventario.resumo(resultado))
        self.assertTrue(inventario.tem_problema(resultado))

    def test_pasta_so_com_originais_bons_nao_tem_problema(self):
        self.assertFalse(inventario.tem_problema(inventario.inventariar(self.pasta)))

    def test_4k_1088_e_vertical_tambem_sao_recusados(self):
        casos = {"sf-v3 4k.mp4": (3840, 2160), "sf-v3 1088.mp4": (1920, 1088), "sf-v3 vertical.mp4": (1080, 1920)}
        for nome in casos:
            self.escrever(f"s3/{nome}", b"x")
        with mock.patch.dict(SONDAS, {nome: (10.0, *tamanho) for nome, tamanho in casos.items()}):
            resultado = inventario.inventariar(self.pasta)
        self.assertEqual({r["arquivo"]: r["resolucao"] for r in resultado["recusados"]},
                         {os.path.join("s3", nome): f"{largura}x{altura}" for nome, (largura, altura) in casos.items()})
        self.assertEqual([s["sessao"] for s in resultado["sessoes"]], ["s1", "s2"])
        self.assertTrue(inventario.tem_problema(resultado))


class DuracaoESha(Base):
    def test_sessao_soma_nos_totais(self):
        resultado = inventario.inventariar(self.pasta)
        self.assertEqual(resultado["totais"]["duracao_s"], 120.25)
        self.assertEqual(resultado["totais"]["duracao_min"], 2.0)

    def test_sha256_e_bytes_de_cada_arquivo(self):
        a = inventario.inventariar(self.pasta)["sessoes"][0]["arquivos"][0]
        self.assertEqual(a["sha256"], "9834876dcfb05cb167a5c24953eba58c4ac89b1adf57f28f2f9d09af107ee8f0")
        self.assertEqual(a["bytes"], 3)
        self.assertEqual(a["onde"], os.path.join(os.path.abspath(self.pasta), "s1", "sf-v3 a.mp4"))

    def test_arquivo_sem_duracao_sai_com_o_motivo_e_aparece_nos_totais(self):
        self.escrever("s3/sf-v3 quebrado.mp4", b"x")
        resultado = inventario.inventariar(self.pasta)
        quebrado = resultado["sessoes"][2]["arquivos"][0]
        self.assertIsNone(quebrado["duracao_s"])
        self.assertEqual(quebrado["erro"], "Invalid data found")
        self.assertEqual(resultado["totais"]["sem_duracao"], [os.path.join("s3", "sf-v3 quebrado.mp4")])
        self.assertTrue(inventario.tem_problema(resultado))

    def test_escrever_grava_json_legivel(self):
        saida = os.path.join(self.tmp.name, "parte", "originais.json")
        inventario.escrever(inventario.inventariar(self.pasta), saida)
        with open(saida, encoding="utf-8") as arquivo:
            self.assertEqual(json.load(arquivo)["totais"]["sessoes"], 2)

    def test_resumo_diz_sessoes_e_minutos_com_virgula(self):
        resumo = inventario.resumo(inventario.inventariar(self.pasta))
        self.assertEqual(resumo.splitlines()[0], "2 sessões, 2 arquivos, 2,0 min (2 min 0 s)")

    def test_minutos_cortam_no_decimo_em_vez_de_arredondar(self):
        totais = inventario.totais([{"sessao": "x", "duracao_s": 2781.0, "arquivos": []}])
        self.assertEqual(totais["duracao_min"], 46.3)


class SaidaRealDoFfprobe(unittest.TestCase):
    def sondar(self, gravacao, codigo):
        saida = (SAIDAS_DO_FFPROBE / f"{gravacao}.json").read_text(encoding="utf-8")
        erros = SAIDAS_DO_FFPROBE / f"{gravacao}.stderr.txt"
        resposta = subprocess.CompletedProcess([], codigo, saida, erros.read_text(encoding="utf-8") if erros.exists() else "")
        with mock.patch.object(inventario.subprocess, "run", return_value=resposta):
            return inventario.sondar("video.mp4")

    def test_video_vertical_da_duracao_largura_e_altura(self):
        self.assertEqual(self.sondar("ffprobe-vertical", 0), {"duracao_s": 1.235, "largura": 1080, "altura": 1920, "erro": None})

    def test_arquivo_quebrado_da_a_ultima_linha_do_erro(self):
        self.assertEqual(self.sondar("ffprobe-quebrado", 1), {"duracao_s": None, "largura": None, "altura": None,
                                                              "erro": "sf-v3 quebrado.mp4: Invalid data found when processing input"})


class Copia(Base):
    def setUp(self):
        super().setUp()
        self.copia = os.path.join(self.tmp.name, "copia")
        self.escrever("s1/sf-v3 a.mp4", b"aaa", self.copia)
        self.escrever("s2/sf-v3 b.mp4", b"cc", self.copia)

    def copias(self, resultado):
        return {a["arquivo"]: a["copia"] for s in resultado["sessoes"] for a in s["arquivos"]}

    def test_sem_copia_o_campo_fica_nulo_e_nao_ha_problema(self):
        resultado = inventario.inventariar(self.pasta)
        self.assertIsNone(resultado["sessoes"][0]["arquivos"][0]["copia"])
        self.assertEqual(resultado["totais"]["copias_conferidas"], 0)

    def test_copia_igual_confirma_e_nao_e_problema(self):
        resultado = inventario.inventariar(self.pasta, self.copia)
        self.assertEqual((resultado["totais"]["copias_confirmadas"], resultado["totais"]["copias_conferidas"]), (2, 2))
        self.assertFalse(inventario.tem_problema(resultado))

    def test_copia_com_outro_sha256_e_problema(self):
        self.escrever("s1/sf-v3 a.mp4", b"aaX", self.copia)
        resultado = inventario.inventariar(self.pasta, self.copia)
        self.assertEqual(self.copias(resultado)[os.path.join("s1", "sf-v3 a.mp4")]["motivo"], "o sha256 da cópia é outro")
        self.assertTrue(inventario.tem_problema(resultado))
        self.assertIn("cópia não confirmada: " + os.path.join("s1", "sf-v3 a.mp4") + ": o sha256 da cópia é outro", inventario.resumo(resultado))

    def test_copia_de_outro_tamanho_e_problema(self):
        self.escrever("s2/sf-v3 b.mp4", b"ccc", self.copia)
        resultado = inventario.inventariar(self.pasta, self.copia)
        self.assertEqual(self.copias(resultado)[os.path.join("s2", "sf-v3 b.mp4")]["motivo"], "o tamanho da cópia é outro")
        self.assertTrue(inventario.tem_problema(resultado))

    def test_copia_de_outra_duracao_e_problema(self):
        igual = inventario.sondar

        def outra_duracao(caminho):
            achada = igual(caminho)
            return {**achada, "duracao_s": 1.0} if caminho.startswith(self.copia) else achada

        with mock.patch.object(inventario, "sondar", outra_duracao):
            resultado = inventario.inventariar(self.pasta, self.copia)
        self.assertEqual(self.copias(resultado)[os.path.join("s1", "sf-v3 a.mp4")]["motivo"], "a duração da cópia é outra")
        self.assertTrue(inventario.tem_problema(resultado))

    def test_arquivo_que_falta_na_copia_e_problema(self):
        os.remove(os.path.join(self.copia, "s2", "sf-v3 b.mp4"))
        resultado = inventario.inventariar(self.pasta, self.copia)
        self.assertEqual(self.copias(resultado)[os.path.join("s2", "sf-v3 b.mp4")]["motivo"], "o arquivo não existe na cópia")
        self.assertTrue(inventario.tem_problema(resultado))


if __name__ == "__main__":
    unittest.main()
