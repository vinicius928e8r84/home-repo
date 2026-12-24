import tempfile
import unittest
import zipfile
from pathlib import Path
from zoneinfo import ZoneInfo

from scripts.coletor import dia, filtro, guarda, whatsapp, whatsapp_entrada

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
        with self.assertRaises(ValueError):
            whatsapp.ler_exportacao("nada\nque eu conheça\n")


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
        with self.assertRaises(ValueError):
            list(whatsapp_entrada.coletar(self.pasta))

    def test_chegar_de_novo_nao_repete(self):
        caminho = self.pasta / "bruto/whatsapp.jsonl"
        self.assertEqual(guarda.acrescentar(caminho, whatsapp_entrada.coletar(self.pasta)), 7)
        self.assertEqual(guarda.acrescentar(caminho, whatsapp_entrada.coletar(self.pasta)), 0)


class Documentos(unittest.TestCase):
    def test_cartao_e_cpf_saem_antes_de_gravar(self):
        texto = "cartão " + "4111 " * 4 + "e cpf " + "111.222.333" + "-44, dia 02/01/2026"
        self.assertEqual(filtro.sem_segredo(texto), "cartão [documento] e cpf [documento], dia 02/01/2026")

    def test_numero_solto_e_ficha_de_pessoa_saem_do_whatsapp(self):
        self.assertEqual(filtro.sem_dado_de_pessoa("liga " + "9" * 11 + " às 10:30 de 2026"), "liga [número] às 10:30 de 2026")
        ficha = "NOME: Fulana\nCPF: 1\nMÃE: Beltrana\nENDEREÇO: rua"
        self.assertEqual(filtro.sem_dado_de_pessoa(ficha), "[ficha de pessoa]")
        self.assertEqual(filtro.sem_dado_de_pessoa("https://x.com/i/status/" + "1" * 19), "https://x.com/i/status/" + "1" * 19)
