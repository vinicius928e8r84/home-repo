import contextlib
import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import __main__ as principal
from scripts.coletor import dia, filtro, guarda, segredo, whatsapp, whatsapp_entrada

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

    def test_tipos_e_textos(self):
        lidos = [(item["tipo"], item["texto"]) for item in whatsapp.ler_exportacao(IPHONE)]
        self.assertEqual(lidos[0], ("sistema", ""))
        self.assertEqual(lidos[3], ("texto", "primeira linha\nsegunda linha"))
        self.assertEqual(lidos[4:7], [("audio", ""), ("texto", "olha isso"), ("texto", "corrigido")])

    def test_formato_estranho_para_em_vez_de_perder(self):
        with self.assertRaisesRegex(RuntimeError, "formato desconhecido"):
            whatsapp.ler_exportacao("nada\nque eu conheça\n")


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

    def test_so_a_conversa_marcada_entra_e_o_nome_vai_para_a_lista(self):
        lidos = list(whatsapp_entrada.coletar(self.pasta))
        self.assertEqual(len(lidos), 7)
        self.assertNotIn("alheio", str(lidos))
        self.assertEqual(whatsapp_entrada.fora_da_lista(self.pasta), 1)
        self.assertNotIn("Bia", str(lidos))
        self.assertEqual(lidos[-1]["texto"], "[número]")
        self.assertEqual(whatsapp_entrada.linhas(self.pasta / "terceiros.txt"), ["Bia", "Bia Souza"])

    def test_conversa_intima_fica_fora_do_aberto(self):
        limpos = list(dia.filtrar(whatsapp_entrada.coletar(self.pasta), filtro.trocador([]), FUSO))
        self.assertEqual(len(limpos), 6)
        self.assertTrue(all(limpo["intimo"] == ["conversa íntima"] for limpo in limpos))

    def test_sem_nenhuma_mensagem_do_dono_para(self):
        (self.pasta / "eu.txt").write_text("Outro nome", encoding="utf-8")
        with self.assertRaisesRegex(RuntimeError, "confira eu.txt"):
            list(whatsapp_entrada.coletar(self.pasta))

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

    def test_segredo_numa_conversa_nao_chega_ao_disco(self):
        texto = WINDOWS.replace("corrigido", "a senha do wifi é " + "abc12345xyz")
        (self.pasta / "entrada/whatsapp/Conversa com Bia.zip").unlink()
        (self.pasta / "entrada/whatsapp/Conversa com Bia.txt").write_text(texto, encoding="utf-8")
        self.assertIn("a senha do wifi é [segredo]", [item["texto"] for item in self.rodar()[2]])

    def test_chegar_de_novo_nao_repete(self):
        caminho = self.pasta / "bruto/whatsapp.jsonl"
        self.assertEqual(guarda.acrescentar(caminho, whatsapp_entrada.coletar(self.pasta)), 7)
        self.assertEqual(guarda.acrescentar(caminho, whatsapp_entrada.coletar(self.pasta)), 0)


class Documentos(unittest.TestCase):
    def test_cartao_e_cpf_saem_antes_de_gravar(self):
        texto = "cartão " + "4111 " * 4 + "e cpf " + "111.222.333" + "-44, dia 02/01/2026"
        self.assertEqual(segredo.sem_segredo(texto), "cartão [documento] e cpf [documento], dia 02/01/2026")

    def test_numero_solto_e_ficha_de_pessoa_saem_do_whatsapp(self):
        self.assertEqual(filtro.sem_dado_de_pessoa("liga " + "9" * 11 + " às 10:30 de 2026"), "liga [número] às 10:30 de 2026")
        ficha = "NOME: Fulana\nCPF: 1\nMÃE: Beltrana\nENDEREÇO: rua"
        self.assertEqual(filtro.sem_dado_de_pessoa(ficha), "[ficha de pessoa]")
        self.assertEqual(filtro.sem_dado_de_pessoa("MEU_TOKEN=" + "abc12345xyz"), "MEU_TOKEN=[segredo]")
        self.assertEqual(filtro.sem_dado_de_pessoa("https://x.com/i/status/" + "1" * 19), "https://x.com/i/status/" + "1" * 19)
