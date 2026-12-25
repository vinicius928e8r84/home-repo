import contextlib
import functools
import io
import json
import subprocess
import tempfile
import unittest
from datetime import UTC, date, datetime
from pathlib import Path
from unittest import mock

from scripts.coletor import __main__ as principal
from scripts.coletor import guarda, x_conta, x_leitura

SEGREDO = "sk-" + "aB3" * 12


def fala(identidade, texto):
    base = {"id": identidade, "fonte": "ia", "data": "2026-01-02T12:00:00Z", "worker": False, "primeira": False}
    return {**base, "texto": texto}


PADRAO = {
    "ia": [fala("1", f"a chave é {SEGREDO}"), fala("2", "minha mãe ligou")],
    "lavish": [],
    "github": RuntimeError("fora do ar"),
}


class Rodar(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona"
        self.conta = Path(temporaria.name) / "conta.json"
        troca = mock.patch.object(x_conta, "ARQUIVO", self.conta)
        troca.start()
        self.addCleanup(troca.stop)

    def rodar(self, *opcoes, **fontes):
        fontes = {**PADRAO, **fontes}

        def partes(fonte, _caminho, _desde):
            if isinstance(fontes[fonte], Exception):
                raise fontes[fonte]
            return [iter(fontes[fonte])]

        with mock.patch.object(principal, "_partes", partes), contextlib.redirect_stdout(io.StringIO()) as saida:
            codigo = principal.main(["--pasta", str(self.pasta), *opcoes])
        return codigo, saida.getvalue()

    def test_rodar_de_novo_nao_repete_e_a_falha_de_uma_fonte_aparece(self):
        self.rodar()
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 1)
        self.assertIn("ia: 0 novos, 2 no total", saida)
        self.assertIn("github: falhou (RuntimeError", saida)

    def test_segredo_nao_chega_ao_disco_e_intimo_fica_separado(self):
        self.rodar()
        arquivos = [arquivo for arquivo in self.pasta.rglob("*") if arquivo.is_file()]
        self.assertFalse([arquivo for arquivo in arquivos if SEGREDO in arquivo.read_text(encoding="utf-8")])
        self.assertNotIn("mãe", (self.pasta / "filtrado/2026-01-02.jsonl").read_text(encoding="utf-8"))
        self.assertIn("mãe", (self.pasta / "autoconhecimento/2026-01-02.md").read_text(encoding="utf-8"))

    def test_x_sem_login_nao_e_falha_e_com_login_vai_para_o_dia_e_o_catalogo(self):
        saida = self.rodar()[1]
        self.assertIn("x: ainda sem login", saida)
        self.assertIn("whatsapp: ainda sem exportação", saida)
        self.conta.write_text("{}", encoding="utf-8")
        (self.pasta / "terceiros.txt").write_text("Fulana", encoding="utf-8")
        item = {"id": "1", "conversation_id": "1", "created_at": "2026-01-03T12:00:00Z", "text": "gostei @alguem, Fulana"}
        medida = {"impression_count": 5, "like_count": 1, "reply_count": 0, "repost_count": 0}

        def chamar(url, *_):
            return {"data": [{**item, "public_metrics": medida}], "meta": {"result_count": 1}} if "/tweets?" in url else {"meta": {"result_count": 0}}

        leitor = functools.partial(x_leitura.Leitor, chamar=chamar)
        with mock.patch.object(x_conta, "abrir", lambda _: ("42", {})), mock.patch.object(x_leitura, "Leitor", leitor):
            self.assertIn("x: 1 novos, 1 no total", self.rodar()[1])
        pagina = (self.pasta / "dia/2026-01-03.md").read_text(encoding="utf-8")
        self.assertIn("## Postou no X", pagina)
        self.assertIn("gostei [pessoa], [pessoa]", pagina)
        ficha = json.loads((self.pasta / "catalogo.jsonl").read_text(encoding="utf-8"))
        self.assertEqual((ficha["metricas"]["visualizacoes"], ficha["texto"]), (5, "gostei [pessoa], [pessoa]"))

    def test_liberar_o_x_solta_a_trava_e_diz_quanto_ja_gastou(self):
        caderno = x_leitura.Caderno(self.pasta)
        mes = x_leitura.ciclo_de(datetime.now(UTC))
        caderno.gastar(mes, x_leitura.TETO_DO_CICLO)
        caderno.parar()
        self.assertIn(f"este ciclo já teve {x_leitura.TETO_DO_CICLO}", self.rodar("--liberar-x")[1])
        solto = x_leitura.Caderno(self.pasta)
        self.assertEqual((solto.dados["parado"], solto.restam(mes)), (False, x_leitura.TETO_DA_RODADA))

    def test_a_mesma_falha_em_varias_partes_aparece_uma_vez(self):
        def quebra():
            yield 1, 0
            raise RuntimeError("fora do ar")

        with mock.patch.object(principal, "_tarefas", lambda *_: [quebra, quebra]):
            with contextlib.redirect_stdout(io.StringIO()) as saida:
                self.assertFalse(principal._coletar_fonte("x", self.pasta / "bruto/x.jsonl", None))
        self.assertEqual(saida.getvalue().count("fora do ar"), 1)
        self.assertIn("x: 2 novos", saida.getvalue())

    def test_so_o_dono_le(self):
        self.rodar()
        for caminho in [self.pasta, *self.pasta.rglob("*")]:
            self.assertEqual(caminho.stat().st_mode & 0o077, 0, caminho.name)

    def test_demora_ou_erro_inesperado_numa_fonte_nao_para_as_outras(self):
        for erro in (subprocess.TimeoutExpired("gh", 120), AttributeError(), TypeError()):
            with self.subTest(erro=erro):
                codigo, saida = self.rodar(github=erro)
                self.assertEqual(codigo, 1)
                self.assertIn(f"github: falhou ({type(erro).__name__}", saida)
                self.assertIn("1 dias montados", saida)

    def test_mensagem_do_proprio_coletor_aparece(self):
        self.assertIn("github: falhou (RuntimeError: fora do ar)", self.rodar()[1])

    def test_registro_ilegivel_aparece_e_os_outros_entram(self):
        _, saida = self.rodar(ia=[None, fala("1", "um"), None])
        self.assertIn("ia: 1 novos, 1 no total, 2 ilegíveis", saida)

    def test_uma_parte_que_falha_no_meio_nao_perde_a_outra(self):
        def quebra():
            yield fala("1", "um")
            raise ValueError

        with mock.patch.object(principal, "_partes", lambda *_: [quebra(), iter([fala("2", "dois")])]):
            with contextlib.redirect_stdout(io.StringIO()) as saida:
                falhas = principal.coletar(self.pasta)
        self.assertIn("ia", falhas)
        self.assertEqual([item["id"] for item in guarda.ler(self.pasta / "bruto/ia.jsonl")], ["2"])
        self.assertIn("ia: falhou (ValueError)", saida.getvalue())

    def test_dia_que_deixou_de_existir_sai_das_tres_pastas(self):
        noite = {**fala("1", "boa noite"), "data": "2026-01-02T01:00:00Z"}
        self.rodar(ia=[noite])
        (self.pasta / "dia/notas.md").write_text("minha", encoding="utf-8")
        (self.pasta / "fuso.txt").write_text("Etc/GMT+3", encoding="utf-8")
        self.rodar(ia=[])
        nomes = {pasta: sorted(item.name for item in (self.pasta / pasta).iterdir()) for pasta in principal.MONTADAS}
        self.assertEqual(
            nomes,
            {"filtrado": ["2026-01-01.jsonl"], "dia": ["2026-01-01.md", "notas.md"], "autoconhecimento": ["2026-01-01.md"]},
        )

    def test_limpar_aplica_a_regra_nova_ao_que_ja_estava_guardado(self):
        caminho = self.pasta / "bruto/ia.jsonl"
        guarda.acrescentar(caminho, [fala("1", f"a chave é {SEGREDO}"), fala("2", "um")])
        _, saida = self.rodar("--limpar", ia=[])
        self.assertIn("ia: 1 limpos", saida)
        self.assertEqual([item["texto"] for item in guarda.ler(caminho)], ["a chave é [segredo]", "um"])


class Desde(unittest.TestCase):
    def test_volta_dois_dias_antes_do_ultimo_e_avisa_do_buraco(self):
        with tempfile.TemporaryDirectory() as nome:
            caminho = Path(nome) / "bruto/github.jsonl"
            guarda.acrescentar(caminho, [fala("1", "um")])
            self.assertEqual(principal._desde(caminho, None), date(2025, 12, 31))
            with contextlib.redirect_stdout(io.StringIO()) as saida:
                self.assertEqual(principal._desde(caminho, date(2026, 2, 1)), date(2026, 2, 1))
            self.assertIn("sem coleta entre 2025-12-31 e 2026-02-01", saida.getvalue())
