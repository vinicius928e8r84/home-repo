import contextlib
import importlib.util
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from scripts.coletor import __main__ as principal
from scripts.coletor import audio, guarda, x_conta

M = "\u200e"
CONVERSA = f"""02/01/2026 10:00 - Dona: bom dia
02/01/2026 10:01 - Dona: {M}um.opus (arquivo anexado)
02/01/2026 13:00 - Bia Souza: {M}dois.opus (arquivo anexado)
02/01/2026 16:00 - Dona: {M}nunca-baixado.opus (arquivo anexado)
"""
FALAS = {b"um": "gravei o roteiro, senha 4 5 6 7", b"dois": "a Bia Souza chegou"}


def converter_nada(som):
    return som


class Motor:
    def __init__(self, falas=FALAS):
        self.falas, self.ouvidos = falas, []

    def transcribe(self, dito, **_):
        self.ouvidos.append(dito)
        if dito not in self.falas:
            raise ValueError
        return [SimpleNamespace(text=f" {self.falas[dito]} ")], None


class Base(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona"
        (self.pasta / "entrada/whatsapp").mkdir(parents=True)
        for nome, texto in (("eu.txt", "Dona"), ("fuso.txt", "UTC"), ("conversas.txt", "Bia = bia")):
            (self.pasta / nome).write_text(texto, encoding="utf-8")
        for alvo, nome, valor in (
            (x_conta, "ARQUIVO", self.pasta / "sem.json"),
            (principal, "FONTES", ("whatsapp",)),
            (audio, "_amostras", converter_nada),
        ):
            troca = mock.patch.object(alvo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)
        self.pacote = self.empacotar("Bia")

    def empacotar(self, nome, conversa=CONVERSA, **audios):
        caminho = self.pasta / "entrada/whatsapp" / f"{nome}.zip"
        with zipfile.ZipFile(caminho, "w") as pacote:
            pacote.writestr("conversa.txt", conversa)
            for membro, som in (audios or {"um": b"um", "dois": b"dois"}).items():
                pacote.writestr(f"{membro}.opus", som)
        return caminho

    def membros(self):
        with zipfile.ZipFile(self.pacote) as pacote:
            return sorted(pacote.namelist())

    def guardados(self):
        return [item["texto"] for item in guarda.ler(self.pasta / "bruto/whatsapp-audio.jsonl")]

    def lido(self, nome):
        return "".join(arquivo.read_text(encoding="utf-8") for arquivo in sorted((self.pasta / nome).glob("*")))

    def rodar(self, *opcoes, motor=None):
        motor = motor or Motor()

        def pelo_pesado(comando, **_):
            if "tell" in comando:
                self.avisos.append(comando[-1])
                return SimpleNamespace(returncode=0)
            self.comandos.append(comando)
            with mock.patch.object(audio.modelo, "carregar", lambda _: motor):
                return SimpleNamespace(returncode=audio.main(comando[-1:]))

        self.comandos, self.avisos = [], []
        with mock.patch.object(principal.subprocess, "run", pelo_pesado):
            with contextlib.redirect_stdout(io.StringIO()) as saida:
                codigo = principal.main(["--pasta", str(self.pasta), *opcoes])
        return codigo, saida.getvalue()


class Transcricao(Base):
    def test_texto_passa_pelos_filtros_e_chega_ao_dia(self):
        self.assertEqual(self.rodar("--audios")[0], 0)
        self.assertEqual(self.guardados(), ["gravei o roteiro, senha [segredo]", "a Bia Souza chegou"])
        self.assertIn("- 10:01 gravei o roteiro, senha [segredo]", self.lido("dia"))
        self.assertIn("a [pessoa] chegou", self.lido("filtrado"))
        self.assertNotIn("4 5 6 7", self.lido("bruto") + self.lido("filtrado") + self.lido("dia"))

    def test_audio_intimo_sai_da_parte_aberta_e_fecha_o_vizinho(self):
        self.rodar("--audios", motor=Motor({**FALAS, b"um": "minha mãe está no hospital"}))
        self.assertNotIn("hospital", self.lido("filtrado") + self.lido("dia"))
        self.assertNotIn("bom dia", self.lido("filtrado"))
        self.assertIn("hospital", self.lido("autoconhecimento"))

    def test_roda_pela_fila_do_pesado_e_nao_repete(self):
        motor = Motor()
        self.rodar("--audios", motor=motor)
        self.assertEqual(self.comandos[0][1:4], [str(principal.CREW), "pesado", "--"])
        self.empacotar("Bia outra vez")
        (self.pasta / "conversas.txt").write_text("Bia = bia\nBia outra vez = bia", encoding="utf-8")
        self.rodar("--audios", motor=motor)
        self.assertEqual((motor.ouvidos, self.comandos), ([b"um", b"dois"], []))

    def test_conversa_fora_da_lista_ou_parada_nao_e_ouvida(self):
        for lista in ("Outra = outra", "Bia = bia | intma"):
            with self.subTest(lista=lista):
                (self.pasta / "conversas.txt").write_text(lista, encoding="utf-8")
                motor = Motor()
                self.rodar("--audios", motor=motor)
                self.assertEqual((motor.ouvidos, self.comandos), ([], []))

    def test_sem_a_opcao_nao_transcreve(self):
        self.rodar()
        self.assertEqual((self.guardados(), self.comandos), ([], []))

    def test_um_audio_ruim_nao_derruba_os_outros(self):
        codigo, saida = self.rodar("--audios", motor=Motor({b"dois": "segue"}))
        self.assertEqual(codigo, 1)
        self.assertEqual(self.guardados(), ["segue"])
        self.assertIn("um áudio não foi lido (ValueError)", saida)

    def test_lote_cheio_devolve_a_vez_e_continua(self):
        falas = {f"{numero}".encode(): f"fala {numero}" for numero in range(5)}
        linhas = "".join(f"03/01/2026 10:0{numero} - Dona: {M}a{numero}.opus (arquivo anexado)\n" for numero in range(5))
        self.empacotar("Bia", linhas, **{f"a{numero}": f"{numero}".encode() for numero in range(5)})
        with mock.patch.object(audio.transcrever, "__defaults__", (2,)):
            self.rodar("--audios", motor=Motor(falas))
        self.assertEqual((len(self.comandos), len(self.guardados())), (3, 5))

    def test_a_mesma_conversa_reexportada_com_segundos_nao_e_ouvida_de_novo(self):
        self.rodar("--audios")
        com_segundos = "".join(
            f"[02/01/2026, {hora}] {autor}: {M}<anexado: {nome}.opus>\n"
            for hora, autor, nome in (("10:00:59", "Dona", "um"), ("12:59:59", "Bia Souza", "dois"))
        )
        self.empacotar("Bia", com_segundos)
        motor = Motor()
        self.rodar("--audios", motor=motor)
        self.assertEqual(motor.ouvidos, [])
        self.assertEqual(len(self.guardados()), 2)


class Apagar(Base):
    def test_so_com_a_opcao(self):
        self.rodar("--audios")
        self.assertEqual(self.membros(), ["conversa.txt", "dois.opus", "um.opus"])
        self.assertIn("2 já transcritos, apagados", self.rodar("--apagar-audio")[1])
        self.assertEqual(self.membros(), ["conversa.txt"])
        self.assertEqual(self.pacote.stat().st_mode & 0o077, 0)

    def test_o_que_falhou_ou_veio_mudo_fica(self):
        self.rodar("--audios", "--apagar-audio", motor=Motor({b"dois": ""}))
        self.assertEqual(self.membros(), ["conversa.txt", "dois.opus", "um.opus"])


class NaSaida(Base):
    def setUp(self):
        super().setUp()
        (self.pasta / "rotina-ligada").touch()
        ontem = f"{date.today() - timedelta(days=1):%d/%m/%Y}"
        conversa = f"{ontem} 10:00 - Dona: bom dia\n{ontem} 10:01 - Dona: {M}um.opus (arquivo anexado)\n"
        self.empacotar("Bia", conversa, um=b"um")

    def arquivo(self):
        return self.pasta / f"saida/{date.today()}.json"

    def itens(self, caminho=None):
        return json.loads((caminho or self.arquivo()).read_text(encoding="utf-8"))["itens"]

    def da_rotina(self):
        self.assertEqual(self.rodar("--rotina", motor=Motor({b"um": "gravei o roteiro"}))[0], 0)
        return sorted(item["texto"] for item in self.itens())

    def test_mensagem_fica_fora_da_saida_por_padrao(self):
        self.assertNotIn("bom dia", self.da_rotina())
        self.assertIn("bom dia", self.lido("dia"))

    def test_audio_fica_fora_da_saida_por_padrao(self):
        self.assertNotIn("gravei o roteiro", self.da_rotina())
        self.assertIn("gravei o roteiro", self.lido("dia"))

    def test_so_entra_com_o_arquivo_e_sai_dos_dias_passados_sem_ele(self):
        (self.pasta / "whatsapp-na-saida").touch()
        self.assertEqual(self.da_rotina(), ["bom dia", "gravei o roteiro"])
        self.assertEqual({item["publico"] for item in self.itens()}, {False})
        antigo = self.arquivo().rename(self.pasta / "saida/2026-01-01.json")
        (self.pasta / "whatsapp-na-saida").unlink()
        self.rodar()
        self.assertEqual(self.itens(antigo), [])


class QueNaoAbre(Base):
    def setUp(self):
        super().setUp()
        (self.pasta / "rotina-ligada").touch()

    def rotina(self, falas):
        (self.pasta / f"saida/{date.today()}.json").unlink(missing_ok=True)
        motor = Motor(falas)
        codigo, _ = self.rodar("--rotina", motor=motor)
        return codigo, len(self.avisos), motor.ouvidos

    def test_avisa_uma_vez_so(self):
        falas = {b"dois": "segue"}
        self.assertEqual(self.rotina(falas)[:2], (1, 1))
        self.assertEqual(self.rotina(falas), (0, 0, []))
        self.assertEqual(self.guardados(), ["segue"])

    def test_com_audio_novo_tenta_de_novo_e_so_avisa_do_novo(self):
        self.rotina({b"dois": "segue"})
        self.empacotar("Bia", CONVERSA + f"03/01/2026 10:00 - Dona: {M}tres.opus (arquivo anexado)\n",
                       um=b"um", dois=b"dois", tres=b"tres")
        self.assertEqual(self.rotina({b"tres": "novo"}), (0, 0, [b"um", b"tres"]))
        self.empacotar("Bia", CONVERSA + f"03/01/2026 11:00 - Dona: {M}ruim.opus (arquivo anexado)\n",
                       um=b"um", ruim=b"ruim")
        self.assertEqual(self.rotina({b"um": "abriu"}), (1, 1, [b"um", b"ruim"]))
        self.assertIn("abriu", self.guardados())

    def test_falha_num_lote_cheio_nao_se_perde(self):
        linhas = "".join(f"03/01/2026 10:0{numero} - Dona: {M}a{numero}.opus (arquivo anexado)\n" for numero in range(3))
        self.empacotar("Bia", linhas, a0=b"0", a1=b"1", a2=b"2")
        with mock.patch.object(audio.transcrever, "__defaults__", (1,)):
            self.assertEqual(self.rotina({b"1": "um", b"2": "dois"})[:2], (1, 1))


@unittest.skipUnless(shutil.which("ffmpeg") and importlib.util.find_spec("numpy"), "precisa do ffmpeg e do numpy")
class Conversao(unittest.TestCase):
    def test_o_audio_vira_as_amostras_que_o_modelo_recebe(self):
        tom = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", "-c:a", "libopus", "-f", "ogg", "pipe:1"]
        amostras = audio._amostras(subprocess.run(tom, capture_output=True, check=True).stdout)
        self.assertAlmostEqual(len(amostras), 16000, delta=800)
        self.assertTrue(0.01 < abs(amostras).max() <= 1)

    def test_lista_de_arquivos_disfarcada_de_audio_nao_e_seguida(self):
        with self.assertRaises(subprocess.CalledProcessError):
            audio._amostras(b"ffconcat version 1.0\nfile /etc/hostname\n")


class Modulo(unittest.TestCase):
    def test_o_comando_que_vai_para_a_fila_existe(self):
        comando = [sys.executable, "-m", "scripts.coletor.audio", "--help"]
        self.assertEqual(subprocess.run(comando, cwd=principal.REPO, capture_output=True, check=False).returncode, 0)
