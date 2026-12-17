import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.video.montar.exige_numpy import NO_CI, TEM_NUMPY, exige_numpy

if TEM_NUMPY or NO_CI:
    from scripts.video import lab
    from scripts.video.conferir.base import ErroDeConferencia

SAI = {"id": "p1-01", "fonte": "grav_1", "texto": "Second part <b>& more</b>", "de": 100.0, "ate": 102.5, "cena": 4,
       "decisao": "sai", "quem": "dono", "motivo": "o dono decidiu que fica fora", "nota": "a edição abre com outro take"}
FICA = {**SAI, "id": "p1-02", "decisao": "fica", "texto": "What the hell is a factory"}


class Gravador:
    def __init__(self):
        self.chamadas = []

    def __call__(self, comando, check):
        self.chamadas.append(comando)
        Path(comando[-1]).write_bytes(b"mp3")


def projeto(pasta, decisoes):
    raiz = Path(pasta) / "raiz"
    (raiz / "trabalho" / "fontes" / "grav_1").mkdir(parents=True)
    (raiz / "trabalho" / "fontes" / "grav_1" / "mic48k.wav").write_bytes(b"wav")
    arquivo = Path(pasta) / "d.json"
    arquivo.write_text(json.dumps({"decisoes": decisoes}), encoding="utf-8")
    return arquivo, raiz, Path(pasta) / "lab"


@exige_numpy
class Lab(unittest.TestCase):
    def gerar(self, decisoes):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo, raiz, saida = projeto(pasta, decisoes)
            gravador = Gravador()
            with mock.patch.object(lab.subprocess, "run", gravador):
                destino, total = lab.gerar(arquivo, raiz, saida, "Lab")
            return Path(destino).read_text(encoding="utf-8"), total, gravador.chamadas, sorted(os.listdir(saida / "audio"))

    def test_so_as_falas_que_saem_entram_com_audio_e_motivo(self):
        pagina, total, chamadas, audios = self.gerar([SAI, FICA])
        self.assertEqual(1, total)
        self.assertEqual(["p1-01.mp3"], audios)
        self.assertIn("o dono decidiu que fica fora", pagina)
        self.assertIn("cena 4", pagina)
        self.assertIn("01:40.00", pagina)
        self.assertNotIn("What the hell is a factory", pagina)
        self.assertEqual(1, len(chamadas))

    def test_texto_da_fala_vai_escapado_e_o_contrato_de_voto_esta_na_pagina(self):
        pagina = self.gerar([SAI])[0]
        self.assertNotIn("<b>& more</b>", pagina)
        self.assertIn("&lt;b&gt;&amp; more&lt;/b&gt;", pagina)
        self.assertIn("data-voto-itens=", pagina)
        self.assertIn('data-voto-opcao="volta"', pagina)
        self.assertIn('data-voto-opcao="fora"', pagina)
        self.assertIn("data-voto-resumo", pagina)
        self.assertIn('src="audio/p1-01.mp3"', pagina)

    def test_comando_de_corte_roda_com_nice_19_e_ate_2_threads(self):
        comando = lab.comando_de_corte("/x/mic48k.wav", 100.0, 102.5, "/y/a.mp3")
        self.assertEqual(["nice", "-n", "19", "ffmpeg"], comando[:4])
        self.assertEqual("2", comando[comando.index("-threads") + 1])
        self.assertAlmostEqual(2.5 + 2 * lab.FOLGA_S, float(comando[comando.index("-t") + 1]))

    def test_mutante_fala_que_sai_sem_motivo_nao_entra_no_lab(self):
        for ruim in ({**SAI, "motivo": ""}, {**SAI, "motivo": "ok"}, {k: v for k, v in SAI.items() if k != "quem"}, {**SAI, "decisao": "talvez"}):
            with self.assertRaises(ErroDeConferencia):
                self.gerar([ruim])
        with self.assertRaises(ErroDeConferencia):
            self.gerar([SAI, {**SAI, "decisao": "sai"}])
        with self.assertRaises(ErroDeConferencia):
            self.gerar([FICA])

    def test_gravacao_sem_o_som_e_erro_dito(self):
        with tempfile.TemporaryDirectory() as pasta:
            arquivo, raiz, saida = projeto(pasta, [SAI])
            (raiz / "trabalho" / "fontes" / "grav_1" / "mic48k.wav").unlink()
            with self.assertRaises(ErroDeConferencia), mock.patch.object(lab.subprocess, "run", Gravador()):
                lab.gerar(arquivo, raiz, saida, "Lab")
