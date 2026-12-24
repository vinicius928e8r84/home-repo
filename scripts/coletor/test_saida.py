import contextlib
import io
import json
import tempfile
import unittest
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from unittest import mock

from scripts.coletor import __main__ as principal
from scripts.coletor import guarda, x, x_conta
from scripts.coletor.x_falso import NUMEROS, post

AGORA = datetime.now(UTC).replace(hour=12, minute=0, second=0, microsecond=0) - timedelta(days=1)


def fala(identidade, texto, fonte="ia", quando=AGORA, **resto):
    base = {"id": identidade, "fonte": fonte, "data": f"{quando:%Y-%m-%dT%H:%M:%SZ}", "texto": texto}
    return {**base, "worker": False, "primeira": False, **resto}


def do_github(identidade, texto, publico):
    return fala(identidade, texto, "github", tipo="pr_mesclada", repo="estudio", publico=publico, link="https://exemplo.invalid/1")


class Base(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona"
        self.fontes = {"ia": [fala("a", "gravei o vídeo novo")], "lavish": [], "github": [do_github("g", "Legenda nova", True)]}
        for alvo, nome, valor in (
            (x_conta, "ARQUIVO", self.pasta / "sem.json"),
            (principal, "FONTES", ("ia", "lavish", "github")),
            (principal, "_partes", self.partes),
        ):
            troca = mock.patch.object(alvo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def partes(self, fonte, _caminho, _desde):
        if isinstance(self.fontes[fonte], Exception):
            raise self.fontes[fonte]
        return [iter(self.fontes[fonte])]

    def ligar(self):
        guarda.pasta_privada(self.pasta)
        (self.pasta / "rotina-ligada").touch()

    def rodar(self, *opcoes):
        self.avisos = []
        with mock.patch.object(principal.subprocess, "run", lambda comando, **_: self.avisos.append(comando)):
            with contextlib.redirect_stdout(io.StringIO()) as saida:
                codigo = principal.main(["--pasta", str(self.pasta), *opcoes])
        return codigo, saida.getvalue()

    def hoje(self):
        return json.loads((self.pasta / f"saida/{date.today()}.json").read_text(encoding="utf-8"))

    def textos(self):
        return sorted(item["texto"] for item in self.hoje()["itens"])


class Rotina(Base):
    def test_desligada_por_padrao_nao_le_nem_grava_nada(self):
        with mock.patch.object(principal, "coletar") as coletar:
            codigo, saida = self.rodar("--rotina")
        self.assertEqual(codigo, 0)
        self.assertIn("vem desligada", saida)
        coletar.assert_not_called()
        self.assertEqual([item.name for item in self.pasta.iterdir()], [".tranca"])

    def test_ligada_junta_as_fontes_uma_vez_por_dia(self):
        self.ligar()
        self.assertEqual(self.rodar("--rotina")[0], 0)
        self.assertEqual(self.textos(), ["Legenda nova", "gravei o vídeo novo"])
        with mock.patch.object(principal, "coletar") as coletar:
            self.assertIn("já rodou", self.rodar("--rotina")[1])
        coletar.assert_not_called()
        self.assertEqual(self.avisos, [])

    def test_fonte_que_falha_nao_derruba_as_outras_e_avisa(self):
        self.ligar()
        self.fontes["github"] = RuntimeError("fora do ar")
        self.assertEqual(self.rodar("--rotina")[0], 1)
        self.assertEqual((self.textos(), self.hoje()["falhas"]), (["gravei o vídeo novo"], ["github"]))
        self.assertEqual(self.avisos[0][1:4], [str(principal.CREW), "tell", "chief"])
        self.assertIn("falhou em github", self.avisos[0][4])
        self.assertNotIn("vídeo", self.avisos[0][4])

    def test_rodada_a_mao_nao_grava_a_saida(self):
        self.rodar()
        self.assertFalse((self.pasta / "saida").exists())


class Apagado(Base):
    def setUp(self):
        super().setUp()
        self.ligar()
        com_o_x = mock.patch.object(principal, "FONTES", (*principal.FONTES, "x"))
        com_o_x.start()
        self.addCleanup(com_o_x.stop)
        item = {**post(1, AGORA, "post que sumiu"), "public_metrics": NUMEROS}
        guarda.acrescentar(self.pasta / "bruto/x.jsonl", [x.registro(item)])
        guarda.acrescentar(self.pasta / "bruto/x-medicoes.jsonl", [x.medicao(item, "24h", AGORA + timedelta(days=1))])
        self.rodar("--rotina")
        (self.pasta / f"saida/{date.today()}.json").rename(self.pasta / "saida/2026-01-01.json")

    def guardado(self):
        arquivos = (arquivo for arquivo in self.pasta.rglob("*") if arquivo.is_file())
        return "".join(arquivo.read_text(encoding="utf-8") for arquivo in arquivos)

    def test_o_comando_tira_o_post_de_todo_lugar_sem_coletar(self):
        self.assertIn("post que sumiu", (self.pasta / "catalogo.jsonl").read_text(encoding="utf-8"))
        with mock.patch.object(principal, "coletar") as coletar:
            codigo, saida = self.rodar("--remover-post", "https://x.com/dona/status/1?s=20")
        self.assertEqual((codigo, "removido" in saida), (0, True))
        coletar.assert_not_called()
        self.assertNotIn("post que sumiu", self.guardado())
        self.assertIn("gravei o vídeo novo", self.guardado())

    def test_o_que_o_x_apagou_sai_do_bruto_na_rodada(self):
        guarda.acrescentar(self.pasta / "bruto/x-apagados.jsonl", [fala("x:1", "", "x")])
        self.rodar()
        self.assertNotIn("post que sumiu", self.guardado())

    def test_o_que_nao_e_post_e_recusado(self):
        for torto in ("abc", "https://exemplo.invalid/status/1", "x:mencao:1"):
            with self.subTest(torto=torto), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                self.rodar("--remover-post", torto)
        self.assertIn("post que sumiu", self.guardado())


class Saida(Base):
    def setUp(self):
        super().setUp()
        self.ligar()

    def amanha(self):
        (self.pasta / f"saida/{date.today()}.json").rename(self.pasta / "saida/2026-01-01.json")

    def test_cada_item_sai_uma_vez_e_o_velho_nao_entra(self):
        self.rodar("--rotina")
        self.amanha()
        self.fontes["ia"] += [fala("b", "outra ideia"), fala("v", "ideia antiga", quando=AGORA - timedelta(days=30))]
        self.rodar("--rotina")
        self.assertEqual(self.textos(), ["outra ideia"])

    def test_queda_antes_de_gravar_nao_perde_o_item(self):
        with mock.patch.object(principal.saida, "_gravar", side_effect=OSError), self.assertRaises(OSError):
            self.rodar("--rotina")
        self.rodar("--rotina")
        self.assertEqual(self.textos(), ["Legenda nova", "gravei o vídeo novo"])

    def test_publico_vem_sempre_e_na_duvida_e_false(self):
        self.fontes["github"] += [do_github("p", "Fundo novo", False)]
        self.rodar("--rotina")
        publicos = {item["texto"]: item["publico"] for item in self.hoje()["itens"]}
        self.assertEqual(publicos, {"Legenda nova": True, "gravei o vídeo novo": False, "Fundo novo": False})

    def test_so_o_dono_le(self):
        self.rodar("--rotina")
        self.assertEqual((self.pasta / "saida").stat().st_mode & 0o777, 0o700)
        self.assertEqual((self.pasta / f"saida/{date.today()}.json").stat().st_mode & 0o777, 0o600)

    def test_na_duvida_fica_fora_e_so_a_conta_aparece(self):
        retidos = (
            "o cliente pediu outra versão",
            "cobrei R$ 500 pelo vídeo",
            "o plano custa caro",
            "há uma vulnerabilidade aberta no minerador",
            "a chave vazou no log",
            r"salvei em C:\Users\Fulano\videos",
            "o Fulano travou de novo",
            "falei com a Padaria Azul",
            "minha mãe ligou",
            "a senha é [segredo]",
        )
        guarda.pasta_privada(self.pasta)
        (self.pasta / "fora-da-saida.txt").write_text("Padaria Azul\n", encoding="utf-8")
        self.fontes["ia"] = [fala("ok", "a página ficou pronta, pegar o roteiro")]
        self.fontes["ia"] += [fala(str(numero), texto) for numero, texto in enumerate(retidos)]
        self.fontes["github"] = [do_github("g", "Corrige falha de segurança", True)]
        saida = self.rodar("--rotina")[1]
        self.assertEqual(self.textos(), ["a página ficou pronta, pegar o roteiro"])
        self.assertEqual(self.hoje()["fora"], len(retidos))
        self.assertNotIn("cliente", saida + json.dumps(self.hoje(), ensure_ascii=False))

    def test_o_que_deixa_de_ser_aberto_sai_tambem_dos_dias_passados(self):
        self.rodar("--rotina")
        self.amanha()
        (self.pasta / "fora-da-saida.txt").write_text("vídeo", encoding="utf-8")
        self.rodar()
        antigo = json.loads((self.pasta / "saida/2026-01-01.json").read_text(encoding="utf-8"))
        self.assertEqual([item["id"] for item in antigo["itens"]], ["g"])
