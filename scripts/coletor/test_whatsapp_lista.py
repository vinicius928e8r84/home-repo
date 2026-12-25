import contextlib
import io
import json
import tempfile
import unicodedata
import unittest
import zipfile
from pathlib import Path
from unittest import mock

from scripts.coletor import __main__ as principal
from scripts.coletor import whatsapp, whatsapp_entrada, x_conta

CONVERSA = """02/01/2026 09:00 - As mensagens são protegidas
02/01/2026 10:00 - Dona: ideia de roteiro
02/01/2026 10:01 - Bia Souza: gostei do roteiro
02/01/2026 15:00 - Dona: gravei o vídeo
"""
OUTRA = CONVERSA.replace("roteiro", "cenário").replace("Bia Souza", "Caio Lima")


class Base(unittest.TestCase):
    def setUp(self):
        temporaria = tempfile.TemporaryDirectory()
        self.addCleanup(temporaria.cleanup)
        self.pasta = Path(temporaria.name) / "persona"
        self.entrada = self.pasta / "entrada/whatsapp"
        self.entrada.mkdir(parents=True)
        self.escrever("Bia", CONVERSA)
        (self.pasta / "eu.txt").write_text("Dona", encoding="utf-8")
        (self.pasta / "fuso.txt").write_text("UTC", encoding="utf-8")
        for alvo, nome, valor in ((x_conta, "ARQUIVO", self.pasta / "sem.json"), (principal, "FONTES", ("whatsapp",))):
            troca = mock.patch.object(alvo, nome, valor)
            troca.start()
            self.addCleanup(troca.stop)

    def escrever(self, nome, texto):
        (self.entrada / f"{nome}.txt").write_text(texto, encoding="utf-8")

    def listar(self, *linhas):
        (self.pasta / "conversas.txt").write_text("\n".join(linhas), encoding="utf-8")

    def rodar(self, *opcoes):
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            codigo = principal.main(["--pasta", str(self.pasta), *opcoes])
        return codigo, saida.getvalue()

    def lido(self, nome):
        return "".join(arquivo.read_text(encoding="utf-8") for arquivo in sorted((self.pasta / nome).glob("*")))

    def aberto(self):
        return self.lido("filtrado") + self.lido("dia")


class Marca(Base):
    def test_intima_vale_com_acento_e_maiuscula(self):
        for marca in ("intima", "íntima", "Intima", "ÍNTIMA", "intimo", "íntimo", unicodedata.normalize("NFD", "íntima")):
            with self.subTest(marca=marca):
                self.listar(f"Bia = bia | {marca}")
                self.assertEqual(self.rodar()[0], 0)
                self.assertNotIn("roteiro", self.aberto())
                self.assertIn("ideia de roteiro", self.lido("autoconhecimento"))
                self.assertNotIn("gostei", self.lido("autoconhecimento"))

    def test_marca_desconhecida_para_a_conversa_e_avisa_sem_dizer_o_nome(self):
        self.escrever("Caio", OUTRA)
        for linha in ("Bia = bia | intma", "Bia = bia |", "Bia = bia intima", "Bia", "Bia = ", " = bia"):
            with self.subTest(linha=linha):
                self.listar("Caio = caio", linha)
                codigo, saida = self.rodar()
                self.assertEqual(codigo, 1)
                self.assertIn("linha 2", saida)
                self.assertNotIn("Bia", saida)
                self.assertNotIn("roteiro", self.lido("bruto") + self.aberto())
                self.assertIn("cenário", self.aberto())

    def test_marca_errada_depois_tira_do_dia_o_que_ja_entrou(self):
        self.listar("Bia = bia")
        self.rodar()
        self.listar("Bia = bia | intma")
        self.rodar()
        self.assertNotIn("roteiro", self.aberto() + self.lido("autoconhecimento"))

    def test_aviso_diz_a_linha_certa_com_linha_em_branco_antes(self):
        self.listar("", "Bia = bia | intma")
        self.assertIn("linha 2", self.rodar()[1])

    def test_a_marca_mais_fechada_vale_quando_a_conversa_tem_dois_arquivos(self):
        self.escrever("Bia nova", CONVERSA)
        for linhas in (("Bia = bia | íntima", "Bia nova = Bia"), ("Bia nova = Bia", "Bia = bia | íntima")):
            with self.subTest(linhas=linhas):
                self.listar(*linhas)
                self.rodar()
                self.assertNotIn("roteiro", self.aberto())

    def test_o_mesmo_arquivo_em_duas_conversas_para(self):
        self.listar("Bia = bia")
        self.rodar()
        self.listar("Bia = bia", "Bia = outra")
        self.assertEqual(self.rodar()[0], 1)
        self.assertNotIn("roteiro", self.aberto())


class ListaAtual(Base):
    def test_marcar_como_intima_depois_muda_o_que_ja_entrou(self):
        self.listar("Bia = bia")
        self.rodar()
        self.assertIn("roteiro", self.lido("filtrado"))
        self.assertIn("roteiro", self.lido("dia"))
        self.listar("Bia = bia | íntima")
        self.assertIn("whatsapp: 0 novos", self.rodar()[1])
        self.assertNotIn("roteiro", self.aberto())
        self.assertIn("roteiro", self.lido("autoconhecimento"))
        self.listar("Bia = bia")
        self.rodar()
        self.assertIn("roteiro", self.aberto())

    def test_sair_da_lista_tira_do_dia_mesmo_sem_o_arquivo(self):
        self.listar("Bia = bia")
        self.rodar()
        self.listar("")
        for arquivo in self.entrada.iterdir():
            arquivo.unlink()
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 0)
        self.assertIn("1 conversas guardadas não estão mais em conversas.txt", saida)
        self.assertNotIn("roteiro", self.aberto() + self.lido("autoconhecimento"))
        self.assertIn("roteiro", self.lido("bruto"))

    def test_a_decisao_da_lista_nao_fica_no_registro(self):
        self.listar("Bia = bia")
        self.rodar()
        for linha in self.lido("filtrado").splitlines():
            self.assertNotIn("intima", json.loads(linha))
        self.assertNotIn("intima", self.lido("bruto"))

    def test_lista_fora_de_utf8_fecha_tudo_e_avisa(self):
        self.listar("Bia = bia")
        self.rodar()
        self.assertIn("roteiro", self.aberto())
        (self.pasta / "conversas.txt").write_bytes("Bia = bia | íntima".encode("cp1252"))
        codigo, saida = self.rodar("--apagar-exportacao")
        self.assertEqual(codigo, 1)
        self.assertIn("conversas.txt não está em UTF-8", saida)
        self.assertNotIn("não estão mais em conversas.txt", saida)
        self.assertNotIn("roteiro", self.aberto() + self.lido("autoconhecimento"))
        self.assertIn("roteiro", self.lido("bruto"))
        self.assertTrue((self.entrada / "Bia.txt").exists())


class Vizinhos(Base):
    def test_resposta_perto_de_assunto_intimo_fecha_junto_e_a_distante_nao(self):
        self.listar("Bia = bia", "Caio = caio")
        self.escrever("Bia", CONVERSA.replace("gostei do roteiro", "e a sua namorada").replace("ideia de roteiro", "terminou mesmo"))
        self.escrever("Caio", OUTRA)
        self.rodar()
        self.assertNotIn("terminou mesmo", self.aberto())
        self.assertNotIn("namorada", self.aberto() + self.lido("autoconhecimento"))
        self.assertIn("terminou mesmo", self.lido("autoconhecimento"))
        self.assertIn("gravei o vídeo", self.aberto())
        self.assertIn("ideia de cenário", self.aberto())

    def test_dez_minutos_dos_dois_lados(self):
        horas = ("09:49", "09:50", "10:10", "10:11")
        linhas = [f"02/01/2026 {hora} - Dona: fala das {hora}" for hora in horas]
        linhas.insert(2, "02/01/2026 10:00 - Dona: minha namorada")
        self.listar("Bia = bia")
        self.escrever("Bia", "\n".join(linhas) + "\n")
        self.rodar()
        self.assertEqual([hora in self.aberto() for hora in (f"fala das {hora}" for hora in horas)], [True, False, False, True])

    def test_mensagens_antigas_que_chegam_depois_tambem_fecham_as_vizinhas(self):
        self.listar("Bia = bia")
        for dia in ("05", "02"):
            self.escrever("Bia", f"{dia}/01/2026 10:00 - Dona: minha namorada\n{dia}/01/2026 10:05 - Dona: fala do dia {dia}\n")
            self.rodar()
        self.assertNotIn("fala do dia", self.aberto())

    def test_pagina_do_dia_conta_so_o_que_esta_na_pasta_intima(self):
        self.listar("Bia = bia | íntima")
        self.rodar()
        self.assertIn("2 trechos íntimos ficaram na pasta de autoconhecimento e 1 de outras pessoas", self.lido("dia"))


class Arquivos(Base):
    def test_nome_com_acento_vindo_de_mac_e_achado(self):
        (self.entrada / "Bia.txt").rename(self.entrada / (unicodedata.normalize("NFD", "Avó João") + ".txt"))
        self.listar("Avó João = bia")
        self.assertIn("3 novos", self.rodar()[1])

    def test_copia_com_numero_no_nome_e_avisada(self):
        self.escrever("Bia (1)", CONVERSA)
        self.escrever("Caio (1)", OUTRA)
        self.listar("Bia = bia")
        saida = self.rodar()[1]
        self.assertIn("2 arquivos fora da lista, não lidos; 1 têm “(1)” no nome", saida)

    def test_original_fica_por_padrao(self):
        self.listar("Bia = bia")
        self.rodar()
        self.assertTrue((self.entrada / "Bia.txt").exists())

    def test_apagar_so_tira_o_que_esta_inteiro_no_bruto(self):
        self.escrever("Caio", OUTRA)
        self.escrever("Parada", OUTRA)
        self.escrever("Estragada", "nada que eu conheça")
        with zipfile.ZipFile(self.entrada / "Com audio.zip", "w") as pacote:
            pacote.writestr("conversa.txt", OUTRA)
            pacote.writestr("PTT-1.opus", b"som")
        self.listar("Bia = bia", "Parada = parada | intma", "Estragada = estragada", "Com audio = som")
        self.assertIn("1 exportações já guardadas, apagadas", self.rodar("--apagar-exportacao")[1])
        ficaram = sorted(arquivo.name for arquivo in self.entrada.iterdir())
        self.assertEqual(ficaram, ["Caio.txt", "Com audio.zip", "Estragada.txt", "Parada.txt"])

    def test_apagar_nao_mexe_em_conversa_parada_que_ja_estava_guardada(self):
        self.listar("Bia = bia")
        self.rodar()
        self.listar("Bia = bia | intma")
        self.rodar("--apagar-exportacao")
        self.assertTrue((self.entrada / "Bia.txt").exists())

    def test_limpar_refaz_o_bruto_antigo_com_a_regra_de_dado_de_pessoa(self):
        self.listar("Bia = bia")
        self.rodar()
        bruto = self.pasta / "bruto/whatsapp.jsonl"
        bruto.write_text(bruto.read_text(encoding="utf-8").replace("gravei o vídeo", "cvv " + "123"), encoding="utf-8")
        self.rodar("--limpar")
        self.assertNotIn("cvv 123", self.lido("bruto"))
        self.assertIn("cvv [segredo]", self.lido("bruto"))

    def test_apagar_passa_pelo_pacote_corrompido_sem_mostrar_o_nome(self):
        for nome, metodo in (("Aaa", zipfile.ZIP_STORED), ("Abb", zipfile.ZIP_DEFLATED)):
            caminho = self.entrada / f"{nome}.zip"
            with zipfile.ZipFile(caminho, "w", metodo) as pacote:
                pacote.writestr("Conversa com Bia Souza.txt", OUTRA)
            dados = bytearray(caminho.read_bytes())
            dados[60:70] = b"\xff" * 10
            caminho.write_bytes(dados)
        self.listar("Aaa = aaa", "Abb = abb", "Bia = bia")
        codigo, saida = self.rodar("--apagar-exportacao")
        self.assertEqual(codigo, 1)
        self.assertNotIn("Souza", saida)
        self.assertIn("1 exportações já guardadas, apagadas", saida)
        self.assertEqual(sorted(arquivo.name for arquivo in self.entrada.iterdir()), ["Aaa.zip", "Abb.zip"])

    def test_apagar_deixa_o_arquivo_que_nao_entrou_inteiro(self):
        self.listar("Bia = bia")
        self.assertEqual(whatsapp_entrada.apagar_guardadas(self.pasta), 0)
        self.assertTrue((self.entrada / "Bia.txt").exists())

    def do_computador(self, *linhas):
        with zipfile.ZipFile(self.entrada / "Aba.zip", "w") as pacote:
            pacote.writestr("chat.md", "# Conversa\n\n---\n\n## 2 de janeiro de 2026\n")
            pacote.writestr("chat.txt", "".join(f"[1/2/26, {linha}\n" for linha in linhas))

    def test_exportacao_do_computador_nao_repete_a_do_celular(self):
        self.escrever("Bia", CONVERSA + "02/01/2026 15:00 - Dona: curto\n")
        self.do_computador(
            "9:59:59 AM] Dona: ideia de roteiro",
            "10:01:00 AM] Bia Souza: gostei do roteiro!",
            "10:01:01 AM] Dona: resposta no mesmo segundo",
            "3:00:00 PM] Dona: gravei o vídeo",
            "3:00:00 PM] Dona: curto",
            "3:00:00 PM] Dona: curto",
            "3:00:03 PM] Dona: novidade",
        )
        self.listar("Bia = bia", "Aba = bia")
        self.assertIn("whatsapp: 7 novos", self.rodar()[1])
        for novidade in ("resposta no mesmo segundo", "novidade"):
            self.assertEqual(self.lido("bruto").count(novidade), 1)
        self.assertIn("whatsapp: 0 novos", self.rodar()[1])

    def test_no_computador_o_dono_se_chama_voce(self):
        for minuto, nome in enumerate(("Você", "You", "Вы", "Tú")):
            with self.subTest(nome=nome):
                self.do_computador(f"9:0{minuto}:00 PM] {nome}: falei como {nome}")
                self.listar("Aba = aba")
                self.assertEqual(self.rodar()[0], 0)
                ultima = json.loads(self.lido("bruto").splitlines()[-1])
                self.assertEqual((ultima["autor"], ultima["texto"]), ("eu", f"falei como {nome}"))

    def test_computador_so_com_o_outro_entra_se_o_dono_ja_falou_nessa_conversa(self):
        self.do_computador("9:00:00 PM] Bia Souza: mandei agora")
        self.listar("Aba = bia")
        codigo, saida = self.rodar()
        self.assertEqual(codigo, 1)
        self.assertIn("confira eu.txt", saida)
        self.listar("Bia = bia", "Aba = bia")
        self.assertEqual(self.rodar()[0], 0)
        self.assertIn("mandei agora", self.lido("bruto"))

    def test_computador_so_com_o_outro_para_se_o_dono_nunca_falou_ali(self):
        self.listar("Bia = bia")
        self.rodar()
        bruto = self.pasta / "bruto/whatsapp.jsonl"
        bruto.write_text(bruto.read_text(encoding="utf-8").replace('"autor": "eu"', '"autor": "abc"'), encoding="utf-8")
        self.do_computador("9:00:00 PM] Bia Souza: mandei agora")
        self.listar("Aba = bia")
        self.assertIn("confira eu.txt", self.rodar()[1])

    def test_celular_sem_o_dono_para_mesmo_com_conversa_guardada(self):
        self.listar("Bia = bia")
        self.rodar()
        self.escrever("Bia", "02/01/2026 15:00 - Você: oi\n")
        self.assertEqual(self.rodar()[0], 1)

    def test_mesma_hora_em_outra_conversa_nao_e_repeticao(self):
        self.escrever("Caio", OUTRA)
        self.do_computador("10:00:00 AM] Dona: mensagem só daqui")
        self.listar("Caio = caio", "Aba = aba")
        self.rodar()
        self.assertIn("mensagem só daqui", self.lido("bruto"))

    def test_apagar_passa_pelo_arquivo_que_acaba_no_meio(self):
        self.listar("Bia = bia")
        with mock.patch.object(whatsapp, "abrir", side_effect=EOFError):
            self.assertEqual(whatsapp_entrada.apagar_guardadas(self.pasta), 0)

    def test_apagar_a_do_computador_quando_tudo_ja_esta_guardado(self):
        self.do_computador("10:00:00 AM] Dona: ideia de roteiro", "9:01:00 PM] Dona: outra")
        self.listar("Bia = bia", "Aba = bia")
        self.assertIn("2 exportações já guardadas, apagadas", self.rodar("--apagar-exportacao")[1])


class Nomes(Base):
    def nomes(self, autor):
        self.escrever("Bia", CONVERSA.replace("Bia Souza", autor))
        self.rodar()
        return set(whatsapp_entrada.linhas(self.pasta / "terceiros.txt"))

    def test_palavra_comum_no_nome_do_contato_nao_vai_sozinha(self):
        self.listar("Bia = bia")
        self.assertEqual(self.nomes("Minha Vida"), set())
        self.assertEqual(self.nomes("Doutora Helena"), {"Doutora Helena", "Helena"})

    def test_nome_do_dono_e_nome_curto_demais_nao_vao_para_a_lista(self):
        self.listar("Bia = bia")
        (self.pasta / "eu.txt").write_text("Zeca Prado", encoding="utf-8")
        self.escrever("Bia", CONVERSA.replace("Dona", "Zeca Prado").replace("Bia Souza", "Li Wen"))
        self.rodar()
        self.assertEqual(whatsapp_entrada.linhas(self.pasta / "terceiros.txt"), ["Li Wen"])

    def test_nome_que_ja_estava_na_lista_continua(self):
        self.listar("Bia = bia")
        (self.pasta / "terceiros.txt").write_text("Zuleica\n", encoding="utf-8")
        self.assertEqual(self.nomes("Bia Souza"), {"Zuleica", "Bia Souza", "Bia"})

    def test_pacote_com_senha_nao_mostra_o_nome_de_dentro(self):
        self.listar("Bia = bia")
        (self.entrada / "Bia.txt").unlink()
        with zipfile.ZipFile(self.entrada / "Bia.zip", "w") as pacote:
            pacote.writestr("Conversa com Bia Souza.txt", CONVERSA)
        cru = (self.entrada / "Bia.zip").read_bytes()
        central = cru.index(b"PK\x01\x02")
        (self.entrada / "Bia.zip").write_bytes(cru[:6] + b"\x01" + cru[7 : central + 8] + b"\x01" + cru[central + 9 :])
        saida = self.rodar()[1]
        self.assertIn("o pacote tem senha", saida)
        self.assertNotIn("Souza", saida)

    def test_nome_da_conversa_e_do_autor_nao_vao_para_o_bruto(self):
        self.listar("Bia = conversa-da-bia")
        self.rodar()
        self.assertNotIn("bia", self.lido("bruto").lower())
        self.assertIn(whatsapp.codigo("conversa-da-bia"), self.lido("bruto"))
