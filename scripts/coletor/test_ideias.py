import contextlib
import json
import multiprocessing
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from scripts.coletor import guarda, ideias

VEZES = 150


def ideia(numero="2026-01-02-geral-1", **campos):
    return {
        "id": numero,
        "criada_em": "2026-01-02T05:20:00+00:00",
        "assunto": "teste que falha antes",
        "resumo": "o que muda quando o teste vem primeiro",
        "fonte": ["https://github.com/exemplo/projeto/pull/1"],
        "formato_sugerido": "post",
        "privacidade": "perguntar",
        "estado": "nova",
    } | campos


def por_ideias(pasta, comeco):
    for vez in range(VEZES):
        ideias.acrescentar(pasta, [ideia(f"n-{vez}")])
    comeco.wait()


def por_estados(pasta, comeco):
    for vez in range(VEZES):
        ideias.mudar_estado(pasta, f"v-{vez}", "rascunho")
    comeco.wait()


class Ideias(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona"
        self.arquivo = self.pasta / "ideias.jsonl"

    def estados(self):
        return {item["id"]: item["estado"] for item in ideias.ler(self.pasta)}

    def test_sem_arquivo_nao_ha_ideia(self):
        self.assertEqual(ideias.ler(self.pasta), [])

    def test_ideia_repetida_nao_entra_nem_volta_a_ser_nova(self):
        self.assertEqual(ideias.acrescentar(self.pasta, [ideia("a"), ideia("a"), ideia("b")]), 2)
        ideias.mudar_estado(self.pasta, "a", "descartada")
        self.assertEqual(ideias.acrescentar(self.pasta, [ideia("a")]), 0)
        self.assertEqual(ideias.acrescentar(self.pasta, [ideia("a"), ideia("c")]), 1)
        self.assertEqual(self.estados(), {"a": "descartada", "b": "nova", "c": "nova"})

    def test_mudar_estado_so_mexe_no_estado(self):
        ideias.acrescentar(self.pasta, [ideia("a"), ideia("b")])
        self.assertEqual(ideias.mudar_estado(self.pasta, "a", "rascunho"), ideia("a", estado="rascunho"))
        self.assertEqual(ideias.ler(self.pasta), [ideia("a", estado="rascunho"), ideia("b")])

    def test_caminho_do_estado(self):
        for antes, depois, pode in (
            ("nova", "rascunho", True),
            ("nova", "descartada", True),
            ("nova", "usada", False),
            ("rascunho", "usada", True),
            ("rascunho", "descartada", True),
            ("rascunho", "nova", True),
            ("rascunho", "rascunho", True),
            ("usada", "rascunho", False),
            ("usada", "nova", False),
            ("descartada", "rascunho", False),
            ("nova", "publicada", False),
        ):
            with self.subTest(antes=antes, depois=depois):
                self.arquivo.unlink(missing_ok=True)
                guarda.trocar(self.arquivo, json.dumps(ideia("a", estado=antes)) + "\n")
                with contextlib.nullcontext() if pode else self.assertRaises(ValueError):
                    ideias.mudar_estado(self.pasta, "a", depois)
                self.assertEqual(self.estados(), {"a": depois if pode else antes})

    def test_ideia_que_nao_existe_da_erro(self):
        with self.assertRaisesRegex(ValueError, "não há ideia x"):
            ideias.mudar_estado(self.pasta, "x", "rascunho")

    def test_campo_errado_nao_entra_e_nada_e_gravado(self):
        for campos in (
            {"assunto": " "},
            {"resumo": None},
            {"fonte": []},
            {"fonte": "um link"},
            {"fonte": [1]},
            {"formato_sugerido": "resposta"},
            {"privacidade": "talvez"},
            {"estado": "usada"},
            {"criada_em": "ontem"},
            {"criada_em": "2026-01-02T05:20:00"},
            {"extra": "x"},
        ):
            with self.subTest(campos=campos), self.assertRaises(ValueError):
                ideias.acrescentar(self.pasta, [ideia("a"), ideia("b", **campos)])
            self.assertFalse(self.arquivo.exists())

    def test_linha_ilegivel_para_a_escrita_e_fica_no_arquivo(self):
        ideias.acrescentar(self.pasta, [ideia("a")])
        for estrago in ('{"id": "b", "assu\n', "7\n", json.dumps(ideia("c", estado="?")) + "\n", json.dumps(ideia("a")) + "\n"):
            inteiro = json.dumps(ideia("a")) + "\n" + estrago
            guarda.trocar(self.arquivo, inteiro)
            with self.subTest(estrago=estrago):
                with self.assertRaisesRegex(ValueError, "linha 2"):
                    ideias.acrescentar(self.pasta, [ideia("d")])
                with self.assertRaisesRegex(ValueError, "linha 2"):
                    ideias.mudar_estado(self.pasta, "a", "rascunho")
                self.assertEqual(self.arquivo.read_text(encoding="utf-8"), inteiro)

    def test_arquivo_so_do_dono(self):
        ideias.acrescentar(self.pasta, [ideia("a")])
        self.assertEqual(self.arquivo.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.pasta.stat().st_mode & 0o777, 0o700)

    def test_nao_espera_o_coletor(self):
        with guarda.tranca(self.pasta):
            processo = multiprocessing.get_context("fork").Process(target=ideias.acrescentar, args=(self.pasta, [ideia("a")]))
            processo.start()
            processo.join(10)
            parado = processo.is_alive()
            processo.kill()
        self.assertFalse(parado)
        self.assertEqual(self.estados(), {"a": "nova"})

    def test_dois_programas_ao_mesmo_tempo_nao_perdem_nada(self):
        ideias.acrescentar(self.pasta, [ideia(f"v-{vez}") for vez in range(VEZES)])
        contexto = multiprocessing.get_context("fork")
        fim = contexto.Barrier(3, timeout=60)
        processos = [contexto.Process(target=alvo, args=(self.pasta, fim)) for alvo in (por_ideias, por_estados)]
        for processo in processos:
            processo.start()
        fim.wait()
        for processo in processos:
            processo.join()
        esperado = {f"v-{vez}": "rascunho" for vez in range(VEZES)} | {f"n-{vez}": "nova" for vez in range(VEZES)}
        self.assertEqual(self.estados(), esperado)

    def test_queda_no_meio_deixa_o_arquivo_antigo(self):
        ideias.acrescentar(self.pasta, [ideia("a")])
        with mock.patch.object(guarda.os, "replace", side_effect=OSError), self.assertRaises(OSError):
            ideias.mudar_estado(self.pasta, "a", "rascunho")
        self.assertEqual(self.estados(), {"a": "nova"})
