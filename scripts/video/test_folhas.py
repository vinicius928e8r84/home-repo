import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

from scripts.video import cli, folhas, folhas_imagem, registro

FRASES = ["Everybody talks about software factories.", "The prompt is not the factory."]
PALAVRAS = [
    {"inicio": 1.0 + i * 0.3, "fim": 1.25 + i * 0.3, "palavra": p, "certeza": 0.9}
    for i, p in enumerate(["everybody", "talks", "about", "software", "factories"])
] + [
    {"inicio": 5.0 + i * 0.3, "fim": 5.25 + i * 0.3, "palavra": p, "certeza": 0.8}
    for i, p in enumerate(["the", "prompt", "is", "not", "the", "factory"])
]
CANDIDATAS = {
    "arquivo_final_referenciado": "a.mp4",
    "cenas": [
        {"id": 1, "cena": 1, "titulo": "A", "frase": FRASES[0], "tentativas": [{"letra": "A", "inicio": 0.9, "fim": 2.6}]},
        {"id": 2, "cena": 1, "titulo": "B", "frase": FRASES[1], "tentativas": [{"letra": "A", "inicio": 4.9, "fim": 6.9}, {"letra": "B", "inicio": 20.0, "fim": 21.0}]},
    ],
}
TEM_FFMPEG = shutil.which("ffmpeg") is not None and os.path.isfile(folhas_imagem.FONTE)


def rodar(*argv):
    saida, erro = io.StringIO(), io.StringIO()
    with mock.patch("os.nice"), redirect_stdout(saida), redirect_stderr(erro):
        codigo = cli.main(list(argv))
    return codigo, saida.getvalue(), erro.getvalue()


class Avaliar(unittest.TestCase):
    def test_cada_tentativa_recebe_so_as_palavras_do_seu_intervalo(self):
        avaliadas = folhas.avaliar(CANDIDATAS, PALAVRAS)
        a, b = avaliadas[1]["tentativas"]
        self.assertEqual(a["medidas"]["palavras"], 6)
        self.assertTrue(a["completa"])
        self.assertEqual(a["cobertura_pct"], 100)
        self.assertEqual(b["medidas"]["palavras"], None)
        self.assertFalse(b["completa"])

    def test_prosodia_e_nula_com_o_motivo_do_ticket_18(self):
        medidas = folhas.avaliar(CANDIDATAS, PALAVRAS)[0]["tentativas"][0]["medidas"]
        self.assertIsNone(medidas["prosodia"])
        self.assertIn("ticket 18", medidas["erro"]["prosodia"])

    def test_tentativa_sem_palavra_tem_motivo_e_prosodia_nula(self):
        medidas = folhas.avaliar(CANDIDATAS, PALAVRAS)[1]["tentativas"][1]["medidas"]
        self.assertIn("nenhuma palavra", medidas["erro"]["palavras"])
        self.assertIn("ticket 18", medidas["erro"]["prosodia"])

    def test_rotulo_traz_as_medidas_e_o_aviso_de_prosodia(self):
        rotulo = folhas.rotulo_da_tentativa(folhas.avaliar(CANDIDATAS, PALAVRAS)[1]["tentativas"][0])
        self.assertIn("frase completa, 100 pct", rotulo)
        self.assertIn("6 palavras", rotulo)
        self.assertIn("prosódia: sem medida (ticket 18)", rotulo)
        self.assertEqual(len(rotulo.splitlines()), 2)

    def test_rotulo_de_tentativa_vazia_diz_sem_medida(self):
        rotulo = folhas.rotulo_da_tentativa(folhas.avaliar(CANDIDATAS, PALAVRAS)[1]["tentativas"][1])
        self.assertIn("sem medida palavras", rotulo)
        self.assertIn("frase incompleta", rotulo)

    def test_nome_do_arquivo_vem_de_qualquer_dos_dois_formatos(self):
        self.assertEqual(folhas.nome_do_arquivo(CANDIDATAS), "a.mp4")
        self.assertEqual(folhas.nome_do_arquivo({"arquivo": "b.mp4"}), "b.mp4")
        self.assertIsNone(folhas.nome_do_arquivo({}))

    def test_registro_ganha_uma_linha_candidata_por_tentativa(self):
        avaliadas = folhas.avaliar(CANDIDATAS, PALAVRAS)
        with tempfile.TemporaryDirectory() as pasta:
            parte = os.path.join(pasta, "serie", "parte-1")
            self.assertEqual(folhas.registrar(parte, avaliadas, "a.mp4"), [])
            with open(os.path.join(parte, registro.ARQUIVO), encoding="utf-8") as arquivo:
                linhas = [json.loads(linha) for linha in arquivo]
        self.assertEqual(len(linhas), 3)
        self.assertEqual({(l["etapa"], l["tipo"], l["quem"]) for l in linhas}, {("takes", "candidata", "folhas")})
        self.assertEqual([l["letra"] for l in linhas], ["A", "A", "B"])

    def test_registro_sem_nome_do_arquivo_e_reprovado_com_o_conserto(self):
        avaliadas = folhas.avaliar(CANDIDATAS, PALAVRAS)
        with tempfile.TemporaryDirectory() as pasta:
            erros = folhas.registrar(os.path.join(pasta, "serie", "parte-1"), avaliadas, None)
        self.assertTrue(any("arquivo" in e for e in erros))


class Imagem(unittest.TestCase):
    def test_erro_do_ffmpeg_vira_mensagem_de_uma_linha(self):
        falha = mock.Mock(returncode=1, stderr="x\nNo such file\n")
        with mock.patch("subprocess.run", return_value=falha), self.assertRaisesRegex(folhas_imagem.ErroDeFolha, "No such file"):
            folhas_imagem.rodar_ffmpeg(["-i", "nada"])

    def test_ffmpeg_roda_com_nice_19_e_duas_threads(self):
        with mock.patch("subprocess.run", return_value=mock.Mock(returncode=0)) as rodou:
            folhas_imagem.rodar_ffmpeg(["-i", "x"])
        comando = rodou.call_args[0][0]
        self.assertEqual(comando[:3], ["nice", "-n", "19"])
        self.assertEqual(comando[comando.index("-threads") + 1], "2")

    @unittest.skipUnless(TEM_FFMPEG, "precisa de ffmpeg e da fonte DejaVu")
    def test_folha_real_com_duas_linhas(self):
        with tempfile.TemporaryDirectory() as pasta:
            video = os.path.join(pasta, "v.mp4")
            subprocess.run(
                ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=8", video],
                check=True,
            )
            destino = os.path.join(pasta, "novo", "c01-f01.jpg")
            folhas_imagem.gerar_folha(video, [("A\numa", (0.0, 3.0)), ("B\noutra", (4.0, 7.5))], destino)
            self.assertGreater(os.path.getsize(destino), 1000)
            with open(destino, "rb") as arquivo:
                self.assertEqual(arquivo.read(2), b"\xff\xd8")


@unittest.skipUnless(TEM_FFMPEG, "precisa de ffmpeg e da fonte DejaVu")
class Comando(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.video = os.path.join(self.tmp.name, "v.mp4")
        subprocess.run(
            ["ffmpeg", "-nostdin", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=10:duration=25", self.video],
            check=True,
        )
        self.candidatas = self.gravar("c.json", CANDIDATAS)
        self.palavras = self.gravar("p.json", [{"s": p["inicio"], "e": p["fim"], "w": p["palavra"], "p": p["certeza"]} for p in PALAVRAS])

    def gravar(self, nome, dados):
        caminho = os.path.join(self.tmp.name, nome)
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo)
        return caminho

    def test_gera_uma_folha_por_frase_e_o_folhas_json(self):
        pasta = os.path.join(self.tmp.name, "folhas")
        codigo, saida, _ = rodar("folhas", self.candidatas, self.palavras, "--video", self.video, "--pasta", pasta)
        self.assertEqual(codigo, 0)
        self.assertIn("2 folhas, 3 tentativas em 2 frases", saida)
        self.assertEqual(sorted(os.listdir(pasta)), ["c01-f01.jpg", "c02-f01.jpg", "folhas.json"])
        with open(os.path.join(pasta, "folhas.json"), encoding="utf-8") as arquivo:
            corpo = json.load(arquivo)
        self.assertEqual(corpo["tentativas"], 3)
        self.assertIsNone(corpo["folhas"][0]["tentativas"][0]["medidas"]["prosodia"])

    def test_arquivo_que_falta_sai_com_2(self):
        codigo, _, erro = rodar("folhas", self.candidatas, self.palavras, "--video", "/nao/existe.mp4", "--pasta", self.tmp.name)
        self.assertEqual(codigo, 2)
        self.assertIn("não existe", erro)

    def test_com_parte_grava_no_registro(self):
        parte = os.path.join(self.tmp.name, "serie", "parte-1")
        codigo, _, _ = rodar("folhas", self.candidatas, self.palavras, "--video", self.video, "--pasta", os.path.join(self.tmp.name, "f"), "--parte", parte)
        self.assertEqual(codigo, 0)
        with open(os.path.join(parte, registro.ARQUIVO), encoding="utf-8") as arquivo:
            self.assertEqual(len(arquivo.readlines()), 3)


class ComandoCandidatas(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def gravar(self, nome, dados):
        caminho = os.path.join(self.tmp.name, nome)
        with open(caminho, "w", encoding="utf-8") as arquivo:
            json.dump(dados, arquivo)
        return caminho

    def entradas(self, palavras):
        roteiro = self.gravar("r.json", {"cenas": {"1": {"nome": "A", "falas": [{"titulo": "t", "texto": t} for t in FRASES]}}})
        return roteiro, self.gravar("p.json", palavras)

    def test_frase_sem_tentativa_sai_com_0_e_aparece_no_resumo_e_no_arquivo(self):
        roteiro, palavras = self.entradas([{"s": p["inicio"], "e": p["fim"], "w": p["palavra"], "p": 0.9} for p in PALAVRAS[:5]])
        saida = os.path.join(self.tmp.name, "dados", "candidatas.json")
        codigo, texto, _ = rodar("candidatas", roteiro, palavras, "--saida", saida, "--sem-inventario")
        self.assertEqual(codigo, 0)
        self.assertIn("2 frases, 1 tentativas", texto)
        self.assertIn("sem tentativa achada no texto (1): 2", texto)
        with open(saida, encoding="utf-8") as arquivo:
            self.assertEqual(json.load(arquivo)["frases_sem_tentativa"], [2])

    def test_entrada_que_nao_existe_sai_com_2(self):
        codigo, _, erro = rodar("candidatas", "/nao/existe.json", "/nao/existe2.json")
        self.assertEqual(codigo, 2)
        self.assertIn("não existe", erro)

    def test_roteiro_invalido_sai_com_2(self):
        roteiro = self.gravar("r.json", {"outra": 1})
        palavras = self.gravar("p.json", [])
        codigo, _, erro = rodar("candidatas", roteiro, palavras, "--sem-inventario")
        self.assertEqual(codigo, 2)
        self.assertIn("o roteiro precisa ser", erro)


if __name__ == "__main__":
    unittest.main()
