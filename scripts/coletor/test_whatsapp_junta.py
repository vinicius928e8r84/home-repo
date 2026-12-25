import json
import zipfile
from unittest import mock

from scripts.coletor import whatsapp, whatsapp_entrada
from scripts.coletor.test_whatsapp_lista import CONVERSA, OUTRA, Base


class Junta(Base):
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

    def test_a_ordem_de_chegada_dos_dois_arquivos_nao_muda_o_que_entra(self):
        do_celular = CONVERSA + "02/01/2026 16:00 - Dona: @Caio Lima olha o corte novo do vídeo\n"
        self.do_computador(
            "10:00:00 AM] Dona: ideia de roteiro",
            "10:00:59 AM] Bia Souza: gostei do roteiro",
            "3:00:00 PM] Dona: gravei o vídeo",
            "4:00:01 PM] Dona: @5500900000000 olha o corte novo do vídeo",
        )
        self.listar("Bia = bia", "Aba = bia")
        (self.entrada / "Bia.txt").unlink()
        self.assertIn("whatsapp: 4 novos", self.rodar()[1])
        self.escrever("Bia", do_celular)
        self.assertIn("whatsapp: 0 novos, 4 no total", self.rodar()[1])

    def test_repetida_com_segredo_continua_repetida_na_rodada_seguinte(self):
        chave = "ghp_" + "a1B2c3D4" * 5
        self.escrever("Bia", CONVERSA + f"02/01/2026 16:00 - Dona: {chave}\n")
        self.do_computador("3:00:00 PM] Dona: gravei o vídeo", f"3:59:59 PM] Dona: {chave}")
        self.listar("Bia = bia", "Aba = bia")
        self.assertIn("whatsapp: 4 novos", self.rodar()[1])
        self.assertNotIn(chave, self.lido("bruto"))
        self.assertIn("whatsapp: 0 novos", self.rodar()[1])

    def test_fala_de_outra_pessoa_do_grupo_no_mesmo_segundo_entra(self):
        self.escrever("Bia", CONVERSA + "02/01/2026 16:00 - Bia Souza: levo o bolo\n")
        self.do_computador("3:00:00 PM] Dona: gravei o vídeo", "4:00:01 PM] Caio Lima: levo o bolo grande")
        self.listar("Bia = bia", "Aba = bia")
        self.rodar()
        self.assertIn("levo o bolo grande", self.lido("bruto"))

    def test_quem_aparece_com_outro_nome_no_computador_nao_repete(self):
        self.escrever("Bia", CONVERSA + "02/01/2026 16:00 - ~Caio: @todos\n02/01/2026 16:05 - ~Caio: levo o bolo\n")
        self.do_computador(
            "3:00:00 PM] Dona: gravei o vídeo",
            "4:00:00 PM] +55 00 0000-0000: @все",
            "4:04:59 PM] +55 00 0000-0000: levo o bolo",
            "4:30:00 PM] +55 00 0000-0000: cheguei",
        )
        self.listar("Bia = bia", "Aba = bia")
        self.assertIn("whatsapp: 6 novos", self.rodar()[1])
        self.assertIn("whatsapp: 0 novos", self.rodar()[1])

    def test_mesma_fala_de_quem_tem_o_mesmo_nome_nos_dois_e_outra_mensagem(self):
        self.escrever("Bia", CONVERSA + "02/01/2026 16:05 - Bia Souza: fechado\n")
        self.do_computador(
            "10:01:00 AM] Bia Souza: gostei do roteiro",
            "3:00:00 PM] Dona: gravei o vídeo",
            "4:04:59 PM] Caio Lima: fechado",
        )
        self.listar("Bia = bia", "Aba = bia")
        self.assertIn("whatsapp: 5 novos", self.rodar()[1])

    def test_apagar_deixa_o_pacote_que_tem_fala_igual_de_outra_pessoa(self):
        self.escrever("Bia", CONVERSA + "02/01/2026 16:00 - Bia Souza: fechado\n")
        self.do_computador("3:00:00 PM] Dona: gravei o vídeo", "4:00:00 PM] Caio Lima: fechado")
        self.listar("Bia = bia", "Aba = bia")
        self.rodar("--apagar-exportacao")
        self.assertEqual([arquivo.name for arquivo in self.entrada.iterdir()], ["Aba.zip"])

    def test_apagar_deixa_o_pacote_com_mensagem_tida_como_repetida(self):
        self.do_computador("3:00:00 PM] Dona: gravei o vídeo", "10:01:01 AM] Bia Souza: gostei do roteiro!")
        self.listar("Bia = bia", "Aba = bia")
        self.assertIn("whatsapp: 3 novos", self.rodar("--apagar-exportacao")[1])
        self.assertEqual([arquivo.name for arquivo in self.entrada.iterdir()], ["Aba.zip"])

    def test_pacote_estragado_fora_da_lista_nao_para_as_outras(self):
        for troca in ({6: 99}, {9: 8, 46: 255}):
            with self.subTest(troca=troca):
                self.do_computador("3:00:00 PM] Dona: gravei o vídeo")
                dados = bytearray((self.entrada / "Aba.zip").read_bytes())
                central = dados.index(b"PK\x01\x02")
                for posicao, valor in troca.items():
                    dados[central + posicao] = valor
                (self.entrada / "Aba.zip").write_bytes(dados)
                self.listar("Bia = bia")
                codigo, saida = self.rodar()
                self.assertEqual(codigo, 0, saida)
                self.assertIn("ideia de roteiro", self.lido("bruto"))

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
