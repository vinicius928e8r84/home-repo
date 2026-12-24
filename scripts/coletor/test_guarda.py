import contextlib
import fcntl
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.coletor import guarda


def fala(identidade, texto="oi", data="2026-01-02T12:00:00Z"):
    return {"id": identidade, "fonte": "ia", "data": data, "texto": texto}


class Guardar(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona"
        self.caminho = self.pasta / "bruto/ia.jsonl"
        guarda.acrescentar(self.caminho, [fala("1")])

    def sujar(self, dados):
        with open(self.caminho, "ab") as arquivo:
            arquivo.write(dados)

    def ids(self):
        return [item["id"] for item in guarda.ler(self.caminho)]

    def test_corte_em_qualquer_ponto_nao_trava_nem_estraga_a_seguinte(self):
        inteira = json.dumps(fala("2", "amanhã"), ensure_ascii=False).encode()
        for corte in (12, inteira.index("ã".encode()) + 1):
            with self.subTest(corte=corte):
                self.caminho.unlink()
                guarda.acrescentar(self.caminho, [fala("1")])
                self.sujar(inteira[:corte])
                self.assertEqual(self.ids(), ["1"])
                guarda.acrescentar(self.caminho, [fala("2", "amanhã")])
                self.assertEqual(self.ids(), ["1", "2"])

    def test_linha_que_nao_e_registro_e_pulada(self):
        self.sujar(json.dumps(fala("6", "qq")).encode().replace(b"qq", b"\xc3") + b"\n")
        self.sujar(b'7\n{"id": "3"}\n' + json.dumps(fala("4", data="ontem")).encode() + b"\n")
        self.assertEqual(self.ids(), ["1"])

    def test_data_errada_nao_entra(self):
        with self.assertRaises(ValueError):
            guarda.acrescentar(self.caminho, [fala("5", data="ontem")])

    def test_a_segunda_rodada_espera_a_primeira(self):
        with guarda.tranca(self.pasta), open(self.pasta / ".tranca") as outra, self.assertRaises(BlockingIOError):
            fcntl.flock(outra, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def test_troca_interrompida_deixa_o_arquivo_antigo(self):
        caminho = self.pasta / "dia/a.md"
        guarda.trocar(caminho, "antigo")
        with mock.patch.object(os, "replace", side_effect=OSError), contextlib.suppress(OSError):
            guarda.trocar(caminho, "novo")
        self.assertEqual(caminho.read_text(encoding="utf-8"), "antigo")

    def test_pasta_ja_nasce_fechada(self):
        modos = []
        with mock.patch.object(Path, "chmod", lambda pasta, _: modos.append(pasta.stat().st_mode & 0o077)):
            guarda.pasta_privada(self.pasta / "nova")
        self.assertEqual(modos, [0])
