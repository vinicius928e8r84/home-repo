import tempfile
import unittest
import zipfile
from datetime import datetime
from pathlib import Path

from scripts.coletor import whatsapp
from scripts.coletor.test_whatsapp import FUSO, IPHONE, M

AVISO = "As mensagens são protegidas\n"
PC = f"""{AVISO}[1/2/26, 10:00:09 AM] Dona: oi
[1/2/26, 10:00:40 AM] Dona: oi
[1/2/26, 10:01:00 AM] Bia Souza: primeira linha
segunda linha
[1/2/26, 10:02:00 AM] Dona: {M}<Áudio ocultado>
[1/2/26, 10:03:00 AM] Dona: olha isso {M}<Imagem ocultada>
[1/2/26, 10:04:00 AM] Dona: corrigido {M}<Mensagem editada>
[1/2/26, 10:06:00 AM] Bia Souza: tchau
"""
TITULO = "# Conversa: Bia Souza\nData: 9 de março de 2026 às 10:00\n\n---\n\n## {}\n\n[10:00] **Dona:**\noi\n"


def datas(texto, primeiro_dia=None):
    return [item["quando"] for item in whatsapp.ler_exportacao(texto, primeiro_dia)]


def em(*dias):
    return "".join(f"[{dia}/26, 4:31:11 PM] Dona: oi\n" for dia in dias)


class Pacote(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.caminho = Path(temporaria.name) / "Bia.zip"

    def ler(self, texto, titulo="2 de janeiro de 2026"):
        with zipfile.ZipFile(self.caminho, "w") as pacote:
            pacote.writestr("chat.md", TITULO.format(titulo))
            pacote.writestr("chat.txt", texto)
        return whatsapp.ler_arquivo(self.caminho)

    def ids(self, mensagens):
        return [item["id"] for item in whatsapp.registros("c", mensagens, {"Dona"}, FUSO)]

    def test_celular_e_pc_dao_as_mesmas_mensagens_uma_vez_so(self):
        self.assertEqual(self.ids(self.ler(PC)), self.ids(whatsapp.ler_exportacao(IPHONE)))

    def test_o_titulo_do_dia_resolve_a_data_ambigua(self):
        for titulo, certa in (("7 de novembro de 2026", (11, 7)), ("November 7, 2026", (11, 7)), ("11 de julho de 2026", (7, 11))):
            with self.subTest(titulo=titulo):
                quando = self.ler(em("11/7"), titulo)[0]["quando"]
                self.assertEqual((quando.month, quando.day), certa)

    def test_o_titulo_vale_para_a_primeira_data_e_decide_as_outras(self):
        self.assertEqual(self.ler(em("11/7", "11/8"), "7 de novembro de 2026")[1]["quando"].day, 8)

    def test_titulo_que_nao_bate_com_a_data_para(self):
        for texto in (em("11/7"), IPHONE):
            with self.assertRaisesRegex(RuntimeError, "ordem"):
                self.ler(texto, "20 de março de 2026")

    def test_titulo_contra_a_ordem_do_arquivo_para(self):
        with self.assertRaisesRegex(RuntimeError, "ordem"):
            self.ler(em("1/2", "1/20", "1/30", "2/3"), "1 de fevereiro de 2026")


class Linhas(unittest.TestCase):
    def test_aviso_do_sistema_nao_vira_mensagem_de_ninguem(self):
        for aviso in ("Bia Souza mudou o tema", 'Bia Souza mudou o nome para "obra: fase 2"'):
            texto = f"{AVISO}[1/20/26, 9:59:45 AM] - {aviso}\n"
            with self.subTest(aviso=aviso):
                lida = whatsapp.ler_exportacao(texto)[0]
                self.assertEqual((lida["tipo"], lida["autor"], lida["texto"]), ("sistema", "", ""))
        junto = whatsapp.ler_exportacao(texto + "[1/20/26, 10:00:00 AM] Dona: oi\n")
        self.assertEqual([item["tipo"] for item in junto], ["sistema", "texto"])

    def test_mensagem_de_voz_e_audio(self):
        for marca in ("<голосовое сообщение отсутствует>", "<Mensagem de voz ocultada>", "<voice message omitted>"):
            with self.subTest(marca=marca):
                lida = whatsapp.ler_exportacao(f"[1/20/26, 9:59:45 AM] Dona: {marca}\n")[0]
                self.assertEqual((lida["tipo"], lida["texto"]), ("audio", ""))

    def test_marca_antes_da_legenda_sai_e_a_legenda_fica(self):
        for marca in ("<изображение отсутствует>", "<Imagem ocultada>", "<документ отсутствует>"):
            with self.subTest(marca=marca):
                lida = whatsapp.ler_exportacao(f"[1/20/26, 9:59:45 AM] Dona: {marca} olha <isso> aqui\n")[0]
                self.assertEqual((lida["tipo"], lida["texto"]), ("texto", "olha <isso> aqui"))
        comum = whatsapp.ler_exportacao("[1/20/26, 9:59:45 AM] Dona: <título> do vídeo\n")[0]
        self.assertEqual(comum["texto"], "<título> do vídeo")

    def test_marca_de_album_nao_vira_texto_do_dono(self):
        lida = whatsapp.ler_exportacao("[1/20/26, 9:59:45 AM] Dona: <Mensagem (album)>\n")[0]
        self.assertEqual((lida["tipo"], lida["texto"]), ("midia", ""))


def guardado(nome, segundo, autor="eu", tipo="texto"):
    return {"id": nome, "data": f"2026-01-02T10:00:{segundo:02}+00:00", "autor": autor, "tipo": tipo, "texto": "oi"}


class Repeticao(unittest.TestCase):
    def entram(self, novos, guardados):
        return [item["id"] for item in whatsapp.sem_repetir(novos, guardados)]

    def test_so_um_segundo_de_diferenca_e_a_mesma(self):
        self.assertEqual(self.entram([guardado("n", 11)], [guardado("g", 10)]), [])
        self.assertEqual(self.entram([guardado("n", 12)], [guardado("g", 10)]), ["n"])

    def test_autor_ou_tipo_diferente_e_outra_mensagem(self):
        for outro in (guardado("g", 10, autor="abc"), guardado("g", 10, tipo="audio")):
            self.assertEqual(self.entram([guardado("n", 10)], [outro]), ["n"])

    def test_texto_diferente_no_mesmo_segundo_e_outra_mensagem(self):
        guardada = guardado("g", 10) | {"texto": "vou gravar amanhã cedo"}
        for texto, entra in (("vou gravar amanhã cedo!", []), ("perdi o ônibus", ["n"])):
            with self.subTest(texto=texto):
                self.assertEqual(self.entram([guardado("n", 10) | {"texto": texto}], [guardada]), entra)

    def test_fala_do_outro_igual_a_do_dono_e_outra_mensagem(self):
        self.assertEqual(self.entram([guardado("n", 10, autor="abc")], [guardado("g", 10)]), ["n"])

    def test_cada_guardada_so_desconta_uma(self):
        self.assertEqual(self.entram([guardado("n", 10), guardado("m", 10)], [guardado("g", 10)]), ["m"])

    def test_a_que_ja_estava_guardada_nao_gasta_o_par_da_outra(self):
        guardados = [guardado("igual", 10), guardado("g", 10)]
        self.assertEqual(self.entram([guardado("igual", 10), guardado("n", 10)], guardados), [])


class Datas(unittest.TestCase):
    def test_meio_dia_e_meia_noite(self):
        texto = "".join(f"[1/20/26, {hora}] Dona: oi\n" for hora in ("12:05:01 AM", "1:00:00 AM", "12:30:00 PM", "11:59:59 PM"))
        lidas = [(data.hour, data.minute, data.second) for data in datas(texto)]
        self.assertEqual(lidas, [(0, 5, 1), (1, 0, 0), (12, 30, 0), (23, 59, 59)])

    def test_hora_que_nao_existe_com_am_pm_nao_abre_mensagem(self):
        lidas = whatsapp.ler_exportacao(em(*["1/20"] * 20) + "[1/20/26, 14:00:00 PM] Fulano: colado\n")
        self.assertEqual(len(lidas), 20)
        self.assertIn("colado", lidas[-1]["texto"])

    def test_o_arquivo_inteiro_decide_a_ordem(self):
        self.assertEqual(datas(em("1/2", "1/20", "2/3"))[0], datetime(2026, 1, 2, 16, 31, 11))
        self.assertEqual(datas(em("2/1", "20/1", "3/2"))[0], datetime(2026, 1, 2, 16, 31, 11))
        self.assertEqual(datas(em(*(f"1/{dia}" for dia in range(1, 14))))[-1].day, 13)
        so_ate_12 = em(*(f"{mes}/{dia}" for mes in (1, 2) for dia in range(1, 13)))
        self.assertEqual(datas(so_ate_12)[-1], datetime(2026, 2, 12, 16, 31, 11))

    def test_sem_como_saber_a_ordem_para(self):
        for dias in (("11/7",), ("1/2", "1/3"), ("1/2", "2/3")):
            with self.subTest(dias=dias), self.assertRaisesRegex(RuntimeError, "não dá para saber"):
                datas(em(*dias))

    def test_datas_impossiveis_demais_nas_duas_ordens_param(self):
        with self.assertRaisesRegex(RuntimeError, "ordem"):
            datas(em(*["1/20"] * 8, "45/13"))

    def test_dia_igual_ao_mes_nao_precisa_de_ordem(self):
        self.assertEqual(datas(em("7/7", "8/8"))[1], datetime(2026, 8, 8, 16, 31, 11))


if __name__ == "__main__":
    unittest.main()
