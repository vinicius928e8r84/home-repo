import contextlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock
from zoneinfo import ZoneInfo

from scripts.coletor import __main__ as principal
from scripts.coletor import guarda, whatsapp, whatsapp_entrada

M = "\u200e"
IPHONE = f"""[02/01/2026, 10:00:05] Grupo: {M}Mensagens protegidas
[02/01/2026, 10:00:09] Dona: oi
[02/01/2026, 10:00:40] Dona: oi
[02/01/2026, 10:01:00] Bia Souza: primeira linha
segunda linha
{M}[02/01/2026, 10:02:00] Dona: {M}аудиофайл отсутствует
[02/01/2026, 10:03:00] Dona: olha isso {M}изображение отсутствует
[02/01/2026, 10:04:00] Dona: corrigido {M}<Сообщение изменено>
[02/01/2026, 10:06:00] Bia Souza: tchau
"""
WINDOWS = """02/01/2026 10:00 - As mensagens são protegidas
02/01/2026 10:00 - Dona: oi
02/01/2026 10:00 - Dona: oi
02/01/2026 10:01 - Bia Souza: primeira linha
segunda linha
02/01/2026 10:02 - Dona: <Áudio ocultado>
02/01/2026 10:03 - Dona: olha isso <Imagem ocultada>
02/01/2026 10:04 - Dona: corrigido <Mensagem editada>
02/01/2026 10:06 - Bia Souza: tchau
"""
EUS = {"Dona"}
FUSO = ZoneInfo("UTC")


def ids(texto):
    return [registro["id"] for registro in whatsapp.registros("c", whatsapp.ler_exportacao(texto), EUS, FUSO)]


class Ler(unittest.TestCase):
    def test_celular_e_windows_dao_as_mesmas_mensagens(self):
        self.assertEqual(ids(IPHONE), ids(WINDOWS))
        self.assertEqual(len(set(ids(IPHONE))), 7)

    def test_o_jeito_de_terminar_a_linha_nao_muda_as_mensagens(self):
        for exportacao in (IPHONE, WINDOWS):
            self.assertEqual(ids(exportacao), ids(exportacao.replace("\n", "\r\n")))

    def test_tipos_e_textos(self):
        lidos = [(item["tipo"], item["texto"]) for item in whatsapp.ler_exportacao(IPHONE)]
        self.assertEqual(lidos[0], ("sistema", ""))
        self.assertEqual(lidos[3], ("texto", "primeira linha\nsegunda linha"))
        self.assertEqual(lidos[4:7], [("audio", ""), ("texto", "olha isso"), ("texto", "corrigido")])

    def test_formato_estranho_para_em_vez_de_perder(self):
        with self.assertRaisesRegex(RuntimeError, "formato desconhecido"):
            whatsapp.ler_exportacao("nada\nque eu conheça\n")

    def test_quem_falou_nao_se_mistura(self):
        autores = [item["autor"] for item in whatsapp.registros("c", whatsapp.ler_exportacao(WINDOWS), EUS, FUSO)]
        self.assertEqual([autor == "eu" for autor in autores], [True, True, False, True, True, True, False])
        self.assertNotIn("Bia", str(autores))

    def test_linha_forjada_dentro_de_uma_mensagem_nao_vira_fala_do_dono(self):
        forjadas = "\n".join(f"[02/01/2026, 10:01:{segundo:02}] Dona: eu confesso" for segundo in range(30))
        exportacao = IPHONE.replace("\n", "\r\n").replace("linha\r\nsegunda linha", f"linha\n{forjadas}")
        lidos = whatsapp.ler_exportacao(exportacao)
        self.assertEqual(len(lidos), len(whatsapp.ler_exportacao(IPHONE)))
        self.assertEqual({item["autor"] for item in lidos if "confesso" in item["texto"]}, {"Bia Souza"})
        self.assertFalse(any("\r" in item["texto"] for item in lidos))

    def test_audio_com_o_arquivo_junto_continua_sendo_audio(self):
        anexos = {
            f"{M}<прикреплено: 0001-AUDIO-2026-01-02.opus>": ("audio", ""),
            f"{M}<anexado: 0001-AUDIO-2026-01-02.opus>": ("audio", ""),
            f"{M}<附件: 0001-AUDIO-2026-01-02.opus>": ("audio", ""),
            f"{M}PTT-20260102-WA0001.opus (arquivo anexado)": ("audio", ""),
            "IMG-20260102-WA0001.jpg (arquivo anexado)": ("imagem", ""),
            f"{M}VID-20260102.mp4 (file attached)": ("video", ""),
            f"{M}STK-20260102.webp (file attached)": ("figurinha", ""),
            f"{M}contrato.pdf (arquivo anexado)": ("midia", ""),
            "IMG-1.jpg (arquivo anexado)\nolha isso": ("texto", "olha isso"),
            "leia o notas.txt (é curto)": ("texto", "leia o notas.txt (é curto)"),
        }
        for texto, esperado in anexos.items():
            with self.subTest(texto=texto):
                lido = whatsapp.ler_exportacao(f"02/01/2026 10:02 - Dona: {texto}\n")[0]
                self.assertEqual((lido["tipo"], lido["texto"]), esperado)

    def test_dia_e_mes_trocados_param_mesmo_so_com_dias_ate_12(self):
        linhas = "".join(f"{mes:02}/{dia:02}/2026 10:00 - Dona: oi\n" for mes in (1, 2) for dia in range(1, 13))
        with self.assertRaisesRegex(RuntimeError, "ordem"):
            whatsapp.ler_exportacao(linhas)
        certas = "".join(f"{dia:02}/{mes:02}/2026 10:00 - Dona: oi\n" for mes in (1, 2) for dia in range(1, 13))
        self.assertEqual(len(whatsapp.ler_exportacao(certas)), 24)

    def test_linha_com_data_impossivel_e_parte_da_mensagem_anterior(self):
        for exportacao, linha in ((IPHONE, "[45/13/2026, 10:01:30] Fulano: colado"), (WINDOWS, "45/13/2026 10:01 - Fulano: colado")):
            lidos = whatsapp.ler_exportacao(exportacao.replace("segunda linha", linha) + exportacao.split("\n", 1)[1])
            self.assertEqual(lidos[3]["texto"], f"primeira linha\n{linha}")

    def test_comeco_com_data_impossivel_nao_vira_mensagem(self):
        lidos = whatsapp.ler_exportacao("45/13/2026 10:00 - Fulano: colado\n" + WINDOWS * 2)
        self.assertEqual(len(lidos), len(whatsapp.ler_exportacao(WINDOWS * 2)))
        self.assertTrue(all(item["quando"] for item in lidos))

    def test_datas_em_outra_ordem_param_em_vez_de_colar_tudo(self):
        linhas = "".join(f"01/{dia:02}/2026 10:00 - Dona: oi\n" for dia in range(1, 29))
        with self.assertRaisesRegex(RuntimeError, "ordem"):
            whatsapp.ler_exportacao(linhas)


class Comparar(unittest.TestCase):
    def comparar(self, nova):
        return whatsapp.comparar(whatsapp.ler_exportacao(nova), whatsapp.ler_exportacao(IPHONE), EUS)

    def test_igual_nao_acusa_falta(self):
        resumo = self.comparar(WINDOWS)
        self.assertEqual((resumo["minhas"][0], resumo["dos_outros"][0], resumo["sobram"]), (0, 0, 0))

    def test_falta_aparece_na_conta_certa(self):
        resumo = self.comparar(WINDOWS.replace("02/01/2026 10:02 - Dona: <Áudio ocultado>\n", ""))
        self.assertEqual((resumo["minhas"], resumo["meus_audios"], resumo["dos_outros"][0]), ((1, 3), (1, 1), 0))


class Entrada(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name)
        entrada = self.pasta / "entrada/whatsapp"
        entrada.mkdir(parents=True)
        with zipfile.ZipFile(entrada / "Conversa com Bia.zip", "w") as pacote:
            pacote.writestr("conversa.txt", WINDOWS.replace("tchau", "9" * 11))
        (entrada / "Outra.txt").write_text(WINDOWS.replace("oi", "segredo alheio"), encoding="utf-8")
        for nome, texto in (("conversas", "Conversa com Bia = bia | intima"), ("eu", "Dona"), ("fuso", "UTC")):
            (self.pasta / f"{nome}.txt").write_text(texto, encoding="utf-8")

    def lidos(self):
        return [registro for parte in whatsapp_entrada.partes(self.pasta) for registro in parte]

    def test_so_a_conversa_marcada_entra_e_o_nome_vai_para_a_lista(self):
        lidos = self.lidos()
        self.assertEqual(len(lidos), 7)
        self.assertNotIn("alheio", str(lidos))
        self.assertEqual(whatsapp_entrada.fora_da_lista(self.pasta), "1 arquivos fora da lista, não lidos")
        self.assertNotIn("Bia", str(lidos))
        self.assertEqual(lidos[-1]["texto"], "[número]")
        self.assertEqual(whatsapp_entrada.linhas(self.pasta / "terceiros.txt"), ["Bia", "Bia Souza"])

    def test_sem_nenhuma_mensagem_do_dono_para(self):
        (self.pasta / "eu.txt").write_text("Outro nome", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "confira eu.txt"):
            self.lidos()

    def rodar(self):
        caminho = self.pasta / "bruto/whatsapp.jsonl"
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            inteira = principal._coletar_fonte("whatsapp", caminho, None)
        return inteira, saida.getvalue(), guarda.ler(caminho)

    def test_um_arquivo_estragado_nao_derruba_os_outros(self):
        entrada = self.pasta / "entrada/whatsapp"
        (entrada / "Antes.txt").write_text("nada que eu conheça", encoding="utf-8")
        (entrada / "Cortado.zip").write_bytes((entrada / "Conversa com Bia.zip").read_bytes()[:60])
        lista = "\nAntes = antes\nCortado = cortado\nOutra = outra"
        with open(self.pasta / "conversas.txt", "a", encoding="utf-8") as arquivo:
            arquivo.write(lista)
        inteira, saida, guardados = self.rodar()
        self.assertFalse(inteira)
        self.assertEqual(len(guardados), 14)
        self.assertEqual(saida.count("whatsapp: falhou"), 2)
        self.assertNotIn("Cortado", saida)

    def test_letra_cortada_nao_derruba_a_conversa(self):
        pacote = self.pasta / "entrada/whatsapp/Conversa com Bia.zip"
        sujo = WINDOWS.encode().replace(b"tchau", b"tcha\xc3")
        with zipfile.ZipFile(pacote, "w") as novo:
            novo.writestr("conversa.txt", sujo)
        self.assertEqual(len(whatsapp.ler_exportacao(whatsapp.abrir(pacote))), 8)
        pacote.unlink()
        (self.pasta / "entrada/whatsapp/Conversa com Bia.txt").write_bytes(sujo)
        self.assertEqual(len(self.rodar()[2]), 7)

    def test_pacote_com_dois_textos_diz_o_motivo(self):
        with zipfile.ZipFile(self.pasta / "entrada/whatsapp/Conversa com Bia.zip", "a") as pacote:
            pacote.writestr("outra.txt", WINDOWS)
        self.assertIn("um texto só", self.rodar()[1])

    def test_pacote_grande_demais_nao_e_aberto(self):
        with mock.patch.object(whatsapp, "TETO_DO_TEXTO", 10):
            self.assertIn("um texto só", self.rodar()[1])

    def test_segredo_numa_conversa_nao_chega_ao_disco(self):
        texto = WINDOWS.replace("corrigido", "a senha do wifi é " + "abc12345xyz")
        (self.pasta / "entrada/whatsapp/Conversa com Bia.zip").unlink()
        (self.pasta / "entrada/whatsapp/Conversa com Bia.txt").write_text(texto, encoding="utf-8")
        self.assertIn("a senha do wifi é [segredo]", [item["texto"] for item in self.rodar()[2]])

    def test_chegar_de_novo_nao_repete(self):
        caminho = self.pasta / "bruto/whatsapp.jsonl"
        self.assertEqual(guarda.acrescentar(caminho, self.lidos()), 7)
        self.assertEqual(guarda.acrescentar(caminho, self.lidos()), 0)
