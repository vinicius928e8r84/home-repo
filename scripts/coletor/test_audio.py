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
            raise audio.AudioRuim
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
        (self.pasta / "rotina-ligada").touch()
        for opcoes in ((), ("--rotina",)):
            with self.subTest(opcoes):
                self.rodar(*opcoes)
                self.assertEqual((self.guardados(), self.comandos), ([], []))

    def test_um_audio_ruim_nao_derruba_os_outros(self):
        codigo, saida = self.rodar("--audios", motor=Motor({b"dois": "segue"}))
        self.assertEqual(codigo, 1)
        self.assertEqual(self.guardados(), ["segue"])
        self.assertIn("um áudio não foi lido (AudioRuim)", saida)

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
        self.assertEqual(self.rodar("--rotina", "--audios", motor=Motor({b"um": "gravei o roteiro"}))[0], 0)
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

    def test_erro_na_lista_nao_faz_o_entregue_sair_de_novo(self):
        (self.pasta / "whatsapp-na-saida").touch()
        self.da_rotina()
        self.arquivo().rename(self.pasta / "saida/2026-01-01.json")
        lista = self.pasta / "conversas.txt"
        lista.write_text("Bia = bia | intma", encoding="utf-8")
        self.rodar()
        lista.write_text("Bia = bia", encoding="utf-8")
        self.assertEqual(self.da_rotina(), [])

    def test_rotina_que_falhou_pode_ser_repetida_no_dia_sem_perder_o_entregue(self):
        (self.pasta / "whatsapp-na-saida").touch()
        with mock.patch.object(audio, "_amostras", side_effect=FileNotFoundError("ffmpeg")):
            self.assertEqual(self.rodar("--rotina", "--audios")[0], 1)
        self.assertEqual([item["texto"] for item in self.itens() if item["texto"] == "bom dia"], ["bom dia"])
        texto = self.da_rotina()
        self.assertIn("bom dia", texto)
        self.assertIn("gravei o roteiro", texto)
        self.assertEqual(json.loads(self.arquivo().read_text(encoding="utf-8"))["falhas"], [])
        self.assertIn("já rodou", self.rodar("--rotina")[1])


class QueNaoAbre(Base):
    def setUp(self):
        super().setUp()
        (self.pasta / "rotina-ligada").touch()

    def rotina(self, falas):
        (self.pasta / f"saida/{date.today()}.json").unlink(missing_ok=True)
        motor = Motor(falas)
        codigo, _ = self.rodar("--rotina", "--audios", motor=motor)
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


class Passageira(Base):
    def test_sem_o_conversor_num_dia_o_audio_e_ouvido_no_outro(self):
        with mock.patch.object(audio, "_amostras", side_effect=FileNotFoundError("ffmpeg")):
            self.assertEqual(self.rodar("--audios")[0], 1)
        self.assertEqual(self.rodar("--audios")[0], 0)
        self.assertEqual(len(self.guardados()), 2)

    def test_falta_de_memoria_nao_desiste_do_audio(self):
        class SemMemoria(Motor):
            def transcribe(self, dito, **opcoes):
                raise MemoryError

        self.assertEqual(self.rodar("--audios", motor=SemMemoria())[0], 1)
        self.assertEqual(self.rodar("--audios")[0], 0)
        self.assertEqual(len(self.guardados()), 2)


    def test_conversor_quebrado_nao_marca_audio_nenhum(self):
        with mock.patch.object(audio, "_amostras", side_effect=audio.AudioRuim):
            with self.assertRaises(RuntimeError):
                audio.main([str(self.pasta)])
        self.assertEqual(self.rodar("--audios")[0], 0)
        self.assertEqual(len(self.guardados()), 2)


class NaoPerde(Base):
    def test_audio_que_herda_o_numero_de_outro_no_mesmo_minuto_e_ouvido(self):
        primeiro = f"02/01/2026 10:01 - Dona: {M}a.opus (arquivo anexado)\n"
        segundo = primeiro.replace("a.opus", "b.opus")
        self.empacotar("Bia", primeiro + segundo, a=b"a", b=b"bb")
        self.rodar("--audios", motor=Motor({b"a": "fala a"}))
        self.empacotar("Bia", segundo, b=b"bb")
        self.rodar("--audios", "--apagar-audio", motor=Motor({b"bb": "fala b"}))
        self.assertEqual(sorted(self.guardados()), ["fala a", "fala b"])
        self.assertEqual(self.membros(), ["conversa.txt"])

    def test_audio_ja_ouvido_que_herda_o_numero_nao_e_ouvido_de_novo(self):
        primeiro = f"02/01/2026 10:01 - Dona: {M}a.opus (arquivo anexado)\n"
        segundo = primeiro.replace("a.opus", "b.opus")
        com_segundos = f"[02/01/2026, 10:01:37] Dona: {M}<anexado: b.opus>\n"
        self.empacotar("Bia", primeiro + segundo, a=b"a", b=b"bb")
        self.rodar("--audios", motor=Motor({b"a": "fala a", b"bb": "fala b"}))
        for reexportada in (segundo, com_segundos):
            self.empacotar("Bia", reexportada, b=b"bb")
            motor = Motor({b"bb": "fala b"})
            self.rodar("--audios", "--apagar-audio", motor=motor)
            self.assertEqual((motor.ouvidos, sorted(self.guardados())), ([], ["fala a", "fala b"]))
            self.assertEqual(self.membros(), ["conversa.txt"])

    def test_som_citado_por_duas_mensagens_so_sai_com_as_duas_transcritas(self):
        class SoAPrimeira(Motor):
            def transcribe(self, dito, **opcoes):
                if self.ouvidos:
                    raise MemoryError
                return super().transcribe(dito, **opcoes)

        linhas = "".join(f"02/01/2026 1{hora}:00 - Dona: {M}um.opus (arquivo anexado)\n" for hora in range(2))
        self.empacotar("Bia", linhas, um=b"um")
        self.rodar("--audios", "--apagar-audio", motor=SoAPrimeira())
        self.assertEqual((len(self.guardados()), self.membros()), (1, ["conversa.txt", "um.opus"]))

    def test_pacote_com_um_audio_estragado_nao_derruba_a_rotina(self):
        (self.pasta / "rotina-ligada").touch()
        self.empacotar("Bia", um=b"um", dois=b"dois-som-inteiro")
        estragado = bytearray(self.pacote.read_bytes())
        estragado[estragado.index(b"dois-som-inteiro")] ^= 1
        self.pacote.write_bytes(estragado)
        codigo, _ = self.rodar("--rotina", "--audios", "--apagar-audio")
        self.assertEqual((codigo, len(self.avisos)), (1, 1))
        self.assertTrue((self.pasta / f"saida/{date.today()}.json").exists())
        self.assertEqual(list(self.pasta.glob(".pacote.novo")), [])
        self.assertEqual(self.pacote.read_bytes(), bytes(estragado))

    def test_pacote_estragado_avisa_mesmo_sem_transcrever(self):
        (self.pasta / "rotina-ligada").touch()
        self.empacotar("Bia", um=b"um", dois=b"dois-som-inteiro")
        self.rodar("--audios", motor=Motor({b"um": "fala"}))
        estragado = bytearray(self.pacote.read_bytes())
        estragado[estragado.index(b"dois-som-inteiro")] ^= 1
        self.pacote.write_bytes(estragado)
        self.assertEqual(self.rodar("--rotina", "--apagar-audio")[0], 1)
        self.assertIn("falhou em audios;", self.avisos[0])


@unittest.skipUnless(shutil.which("ffmpeg") and importlib.util.find_spec("numpy"), "precisa do ffmpeg e do numpy")
class Conversao(unittest.TestCase):
    def som(self, *formato, segundos=60):
        with tempfile.TemporaryDirectory() as pasta:
            destino = Path(pasta) / f"tom.{formato[0]}"
            tom = ["ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"sine=duration={segundos}", *formato[1:], str(destino)]
            subprocess.run(tom, capture_output=True, check=True)
            return destino.read_bytes()

    def test_o_audio_chega_inteiro_ao_modelo(self):
        for formato in (("ogg", "-c:a", "libopus"), ("m4a", "-c:a", "aac"), ("mp3",)):
            with self.subTest(formato=formato[0]):
                amostras = audio._amostras(self.som(*formato))
                self.assertAlmostEqual(len(amostras), 60 * 16000, delta=1600)
                self.assertTrue(0.01 < abs(amostras).max() <= 1)

    def test_erro_do_conversor_e_audio_ruim(self):
        inteiro = self.som("m4a", "-c:a", "aac", segundos=5)
        for nome, som in (("metade", inteiro[: len(inteiro) // 2]), ("lixo", b"isto nao e audio"), ("vazio", b"")):
            with self.subTest(nome), self.assertRaises(audio.AudioRuim):
                audio._amostras(som)

    def test_mensagem_de_erro_com_codigo_zero_tambem_e_audio_ruim(self):
        feito = SimpleNamespace(returncode=0, stderr=b"pedaco perdido", stdout=bytes(2))
        with mock.patch.object(audio.subprocess, "run", return_value=feito), self.assertRaises(audio.AudioRuim):
            audio._amostras(b"som")

    def test_conversor_que_nao_rodou_nao_e_audio_ruim(self):
        for codigo in (-9, 127):
            feito = SimpleNamespace(returncode=codigo, stderr=b"failed to map segment", stdout=b"")
            with self.subTest(codigo), mock.patch.object(audio.subprocess, "run", return_value=feito):
                with self.assertRaises(OSError):
                    audio._amostras(b"som")

    def test_lista_de_arquivos_disfarcada_de_audio_nao_e_seguida(self):
        with self.assertRaises(audio.AudioRuim):
            audio._amostras(b"ffconcat version 1.0\nfile /etc/hostname\n")


class Modulo(unittest.TestCase):
    def test_o_comando_que_vai_para_a_fila_existe(self):
        comando = [sys.executable, "-m", "scripts.coletor.audio", "--help"]
        self.assertEqual(subprocess.run(comando, cwd=principal.REPO, capture_output=True, check=False).returncode, 0)
