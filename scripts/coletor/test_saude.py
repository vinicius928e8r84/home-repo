import json
import os
import tempfile
import unittest
import zipfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

from scripts.coletor import saude, whatsapp

AGORA = datetime(2026, 3, 10, 15, 0, tzinfo=UTC)
FONTES = ("ia", "lavish", "github", "x", "whatsapp")


class Copia(unittest.TestCase):
    def setUp(self):
        pasta = tempfile.TemporaryDirectory()
        self.addCleanup(pasta.cleanup)
        raiz = Path(pasta.name)
        self.lugares = saude.Lugares(raiz / "persona", raiz / "rotina", raiz / "web")
        for nome in ("persona/bruto", "persona/entrada/whatsapp", "rotina", "web"):
            (raiz / nome).mkdir(parents=True)
        self.servicos = {
            nome: saude.Servico(AGORA + timedelta(hours=18), "success", False)
            for nome in ("coletor", "whatsapp")
        }
        for fonte in FONTES[:4]:
            self.bruto(fonte, 3, tipo="post")
        self.rodada({fonte: "2 novos, 3 no total" for fonte in FONTES})
        self.estado_x(AGORA - timedelta(hours=5))
        self.gravar("persona/conversas.txt", "bia-chat=bia\ncaio-chat=caio\n")
        self.gravar("web/diario.txt", "bia-chat\n")
        self.gravar("web/fila.txt", "caio-chat\n")
        self.gravar(
            "web/nomes.json", json.dumps({"bia-chat": "Bia", "caio-chat": "Caio"})
        )
        self.conversa(
            "bia", [AGORA - timedelta(days=dias, hours=2) for dias in range(10)]
        )
        self.exportacao("bia-chat", 10)
        self.zap("RESULTADO ok")

    def gravar(self, nome, texto, quando=None):
        caminho = self.lugares.persona.parent / nome
        caminho.write_text(texto, encoding="utf-8")
        momento = (quando or AGORA - timedelta(hours=5)).timestamp()
        os.utime(caminho, (momento, momento))
        return caminho

    def bruto(self, fonte, quantos, dias=0, tipo="post"):
        linhas = [
            {
                "id": f"{fonte}:{n}",
                "fonte": fonte,
                "data": (AGORA - timedelta(days=dias, hours=6)).isoformat(),
                "texto": "",
                "tipo": tipo,
            }
            for n in range(quantos)
        ]
        self.gravar(
            f"persona/bruto/{fonte}.jsonl",
            "".join(json.dumps(linha) + "\n" for linha in linhas),
        )

    def rodada(self, linhas, saida=0, quando=None):
        texto = (
            "data\n"
            + "".join(f"{fonte}: {linha}\n" for fonte, linha in linhas.items())
            + f"saida {saida}\n"
        )
        self.gravar("rotina/ultimo.txt", texto, quando)

    def estado_x(self, ate, **mais):
        self.gravar(
            "persona/bruto/x-estado.json",
            json.dumps({"falta": {}, "ate": ate.isoformat(), **mais}),
        )

    def conversa(self, nome, datas):
        codigo = whatsapp.codigo(nome)
        linhas = [
            {
                "id": f"w:{n}",
                "fonte": "whatsapp",
                "data": data.isoformat(),
                "texto": "",
                "conversa": codigo,
                "autor": "eu",
            }
            for n, data in enumerate(datas)
        ]
        self.gravar(
            "persona/bruto/whatsapp.jsonl",
            "".join(json.dumps(linha) + "\n" for linha in linhas),
        )

    def exportacao(self, arquivo, mensagens, horas=5):
        texto = "".join(
            f"[01/03/2026, 10:00:{n % 60:02d}] Bia: m{n}\n" for n in range(mensagens)
        )
        caminho = self.lugares.persona / f"entrada/whatsapp/{arquivo}.zip"
        with zipfile.ZipFile(caminho, "w") as pacote:
            pacote.writestr("conversa.txt", texto)
        momento = (AGORA - timedelta(hours=horas)).timestamp()
        os.utime(caminho, (momento, momento))

    def zap(self, resultado, quando=None):
        self.gravar(
            "web/diario-ultimo.txt",
            f"data\n04:36:56 bia-chat {resultado}\nsaida 0\n",
            quando,
        )

    def ver(self, chave):
        itens = saude.montar(self.lugares, self.servicos, AGORA)
        return next(
            item
            for item in itens["fontes"] + itens["conversas"]
            if item["chave"] == chave
        )

    def cai(self, chave, cor, trecho):
        item = self.ver(chave)
        self.assertEqual((item["cor"], item["problema"]), (cor, True), item["frase"])
        self.assertIn(trecho, item["frase"])


class TudoCerto(Copia):
    def test_cada_fonte_e_a_conversa_diaria_ficam_verdes(self):
        for chave in ("ia", "lavish", "github", "x", "whatsapp:bia-chat"):
            item = self.ver(chave)
            self.assertEqual(item["cor"], "verde", f"{chave}: {item['frase']}")

    def test_mostra_horas_de_fortaleza_e_quantos_entraram(self):
        item = self.ver("ia")
        self.assertEqual(item["ultima_rodada"], "hoje às 07:00")
        self.assertEqual(item["dado_mais_novo"], "hoje às 06:00")
        self.assertEqual(item["proxima_rodada"], "amanhã às 06:00")
        self.assertEqual(item["entraram"], "2 na última rodada")

    def test_entraram_hoje_compara_com_o_total_de_ontem(self):
        antes = {"2026-03-09": {"ia": 1, "whatsapp:bia-chat": 4}}
        itens = saude.montar(self.lugares, self.servicos, AGORA, antes)
        por_chave = {
            item["chave"]: item["entraram"]
            for item in itens["fontes"] + itens["conversas"]
        }
        self.assertEqual(
            (por_chave["ia"], por_chave["whatsapp:bia-chat"]), ("2 hoje", "6 hoje")
        )

    def test_conversa_na_fila_avisa_quando_entra_sem_virar_problema(self):
        item = self.ver("whatsapp:caio-chat")
        self.assertEqual((item["cor"], item["problema"]), ("amarelo", False))
        self.assertIn("entra em 13/03", item["frase"])


class CadaFonteDerrubada(Copia):
    def test_fonte_que_falhou_na_rodada(self):
        for fonte in FONTES[:4]:
            with self.subTest(fonte=fonte):
                self.rodada(
                    {
                        **{f: "0 novos, 3 no total" for f in FONTES},
                        fonte: "falhou (RuntimeError)",
                    },
                    saida=1,
                )
                self.cai(fonte, "vermelho", "falhou")

    def test_rodada_certa_sem_dado_novo_por_tempo_demais(self):
        for fonte, amarelo, vermelho in (
            ("ia", 2, 4),
            ("github", 2, 4),
            ("lavish", 4, 7),
            ("x", 3, 5),
        ):
            with self.subTest(fonte=fonte):
                self.bruto(fonte, 3, dias=amarelo)
                self.cai(fonte, "amarelo", "sem nada novo")
                self.bruto(fonte, 3, dias=vermelho)
                self.cai(fonte, "vermelho", "sem nada novo")

    def test_fonte_sem_nenhum_dado(self):
        (self.lugares.persona / "bruto/ia.jsonl").unlink()
        self.cai("ia", "vermelho", "nada guardado")

    def test_contagem_redonda_no_limite(self):
        self.bruto("github", 1000, tipo="pr_mesclada")
        self.cai("github", "amarelo", "redondo")

    def test_rodada_com_mil_novos_exatos(self):
        self.rodada(
            {
                **{f: "0 novos, 3 no total" for f in FONTES},
                "ia": "1000 novos, 3000 no total",
            }
        )
        self.cai("ia", "amarelo", "redondo")

    def test_x_sem_leitura(self):
        self.estado_x(AGORA - timedelta(hours=40))
        self.cai("x", "vermelho", "sem leitura")

    def test_x_leu_pela_metade(self):
        self.estado_x(AGORA - timedelta(hours=5), falta={"24h": [["a", "b"]]})
        self.cai("x", "amarelo", "pela metade")

    def test_x_sem_login(self):
        self.rodada(
            {**{f: "0 novos, 3 no total" for f in FONTES}, "x": "ainda sem login"}
        )
        self.cai("x", "vermelho", "login")

    def test_rotina_parada_ha_mais_de_um_dia(self):
        self.rodada(
            {f: "0 novos, 3 no total" for f in FONTES},
            quando=AGORA - timedelta(hours=27),
        )
        self.cai("ia", "vermelho", "mais de um dia")

    def test_rotina_desligada(self):
        self.servicos["coletor"] = saude.Servico(None, "success", False)
        self.cai("ia", "vermelho", "desligada")

    def test_rodada_morreu_sem_dizer_qual_fonte(self):
        self.servicos["coletor"] = saude.Servico(
            AGORA + timedelta(hours=18), "timeout", False
        )
        self.cai("lavish", "vermelho", "não terminou bem")

    def test_rodada_que_nao_chegou_na_fonte(self):
        self.rodada({"ia": "0 novos, 3 no total"}, saida=1)
        self.cai("github", "vermelho", "não rodou")


class ConversaDerrubada(Copia):
    CHAVE = "whatsapp:bia-chat"

    def test_rotina_do_whatsapp_desligada(self):
        self.servicos["whatsapp"] = saude.Servico(None, "success", False)
        self.cai(self.CHAVE, "vermelho", "desligada")

    def test_conversa_que_entrou_na_onda_desta_rodada_nao_e_falha(self):
        self.conversa("caio", [AGORA - timedelta(days=1)])
        self.gravar(
            "web/diario.txt", "bia-chat\ncaio-chat\n", AGORA - timedelta(hours=6)
        )
        self.gravar(
            "web/diario-ultimo.txt",
            "data\n04:36:56 bia-chat RESULTADO ok\nentram na proxima: caio-chat\nsaida 0\n",
        )
        item = self.ver("whatsapp:caio-chat")
        self.assertFalse(item["problema"], item["frase"])

    def test_conversa_ainda_nunca_exportada_nao_conta_como_parada(self):
        self.conversa("caio", [AGORA - timedelta(days=30)])
        self.gravar(
            "web/diario.txt", "bia-chat\ncaio-chat\n", AGORA - timedelta(hours=1)
        )
        item = self.ver("whatsapp:caio-chat")
        self.assertEqual(
            (item["problema"], item["ultima_rodada"]),
            (False, "ainda não rodou"),
            item["frase"],
        )

    def test_exportacao_falhou(self):
        self.zap("RESULTADO SemExportar")
        self.cai(self.CHAVE, "vermelho", "não deu certo")

    def test_exportacao_diz_ok_mas_o_arquivo_e_velho(self):
        self.exportacao("bia-chat", 10, horas=40)
        self.cai(self.CHAVE, "vermelho", "não chegou")

    def test_ficou_de_fora_da_rodada(self):
        self.gravar("web/diario.txt", "bia-chat\n", AGORA - timedelta(days=2))
        self.gravar("web/diario-ultimo.txt", "data\nsaida 0\n")
        self.cai(self.CHAVE, "vermelho", "ficou de fora")

    def test_rotina_do_whatsapp_sem_rodar_ha_um_dia(self):
        self.zap("RESULTADO ok", AGORA - timedelta(hours=30))
        self.cai(self.CHAVE, "vermelho", "mais de um dia")

    def test_mensagem_sem_abrir(self):
        self.zap("RESULTADO NaoLida")
        self.cai(self.CHAVE, "amarelo", "sem abrir")
        self.exportacao("bia-chat", 10, horas=80)
        self.cai(self.CHAVE, "vermelho", "sem abrir")

    def test_sem_o_nome_no_whatsapp(self):
        self.gravar("web/nomes.json", "{}")
        self.cai("whatsapp:bia-chat", "vermelho", "falta o nome")

    def test_conversa_que_parou(self):
        self.conversa("bia", [AGORA - timedelta(days=dias) for dias in range(20, 40)])
        self.cai(self.CHAVE, "amarelo", "parada há 20 dias")

    def test_conversa_parada_continua_marcada_enquanto_exporta(self):
        self.conversa("bia", [AGORA - timedelta(days=dias) for dias in range(20, 40)])
        self.servicos["whatsapp"] = saude.Servico(AGORA, "success", True)
        self.gravar("web/diario-ultimo.txt", "data\n")
        self.cai(self.CHAVE, "amarelo", "parada há 20 dias")

    def test_exportacao_com_numero_redondo(self):
        self.exportacao("bia-chat", 1000)
        self.cai(self.CHAVE, "amarelo", "redondo")

    def test_nenhuma_frase_traz_texto_de_conversa(self):
        saida = json.dumps(
            saude.montar(self.lugares, self.servicos, AGORA), ensure_ascii=False
        )
        self.assertNotIn("m3", saida)


class SilencioQueEscondiaFalha(Copia):
    CHAVE = "whatsapp:bia-chat"

    def linhas(self, **trocadas):
        return {**{f: "0 novos, 3 no total" for f in FONTES}, **trocadas}

    def test_exportacao_presa_ha_dias_fica_vermelha_mesmo_rodando(self):
        self.servicos["whatsapp"] = saude.Servico(AGORA, "success", True)
        self.zap("RESULTADO ok", AGORA - timedelta(days=5))
        self.exportacao("bia-chat", 10, horas=120)
        self.cai(self.CHAVE, "vermelho", "mais de um dia")

    def test_diaria_que_falta_na_lista_do_coletor(self):
        self.gravar("persona/conversas.txt", "caio-chat=caio\n")
        self.cai(self.CHAVE, "vermelho", "falta em conversas.txt")

    def test_lista_do_coletor_sumiu(self):
        (self.lugares.persona / "conversas.txt").unlink()
        self.cai("whatsapp", "vermelho", "não existe")
        self.cai(self.CHAVE, "vermelho", "falta em conversas.txt")

    def test_lista_do_coletor_ilegivel(self):
        (self.lugares.persona / "conversas.txt").write_bytes(b"bia-chat=b\xeda\n")
        self.cai("whatsapp", "vermelho", "UTF-8")

    def test_marca_errada_para_a_conversa(self):
        self.gravar("persona/conversas.txt", "bia-chat=bia | intma\n")
        self.cai(self.CHAVE, "vermelho", "linha errada")

    def test_lista_errada_explica_a_saida_um_nas_outras_fontes(self):
        self.gravar("persona/conversas.txt", "bia-chat=bia | intma\n")
        self.rodada(self.linhas(), saida=1)
        self.assertEqual(self.ver("ia")["cor"], "verde")

    def test_x_sem_login_nao_esconde_outra_queda(self):
        linhas = self.linhas(x="ainda sem login")
        del linhas["whatsapp"]
        self.rodada(linhas)
        self.servicos["coletor"] = saude.Servico(AGORA, "timeout", False)
        self.cai("ia", "vermelho", "não terminou bem")
        self.cai(self.CHAVE, "vermelho", "não conseguiu ler")

    def test_whatsapp_falhou_marca_as_diarias(self):
        self.rodada(self.linhas(whatsapp="falhou (OSError)"), saida=1)
        self.cai(self.CHAVE, "vermelho", "não conseguiu ler")
        self.assertEqual(self.ver("ia")["cor"], "verde")

    def test_whatsapp_que_falhou_em_parte_tambem_marca_as_diarias(self):
        self.rodada(self.linhas(), saida=1)
        ultimo = self.lugares.rotina / "ultimo.txt"
        texto = ultimo.read_text(encoding="utf-8")
        self.gravar("rotina/ultimo.txt", "whatsapp: falhou (OSError)\n" + texto)
        self.cai(self.CHAVE, "vermelho", "não conseguiu ler")

    def test_whatsapp_falhou_sem_nenhuma_diaria(self):
        self.gravar("web/diario.txt", "")
        self.rodada(self.linhas(whatsapp="falhou (OSError)"), saida=1)
        self.cai("whatsapp", "vermelho", "não conseguiu ler")

    def test_saida_diferente_de_zero_sem_explicacao(self):
        for saida in (1, 2):
            self.rodada(self.linhas(), saida=saida)
            self.cai("ia", "vermelho", "não terminou bem")

    def test_coleta_em_andamento_nao_e_julgada_pela_metade(self):
        self.servicos["coletor"] = saude.Servico(AGORA, "success", True)
        self.gravar("rotina/ultimo.txt", "data\n")
        for chave in ("ia", self.CHAVE):
            self.assertEqual(self.ver(chave)["cor"], "verde")

    def test_item_diz_quando_a_rodada_esta_em_andamento(self):
        for servico, chave in (("coletor", "ia"), ("whatsapp", self.CHAVE)):
            self.assertFalse(self.ver(chave)["conferindo"])
            self.servicos[servico] = saude.Servico(AGORA, "success", True)
            self.assertTrue(self.ver(chave)["conferindo"])

    def test_arquivo_auxiliar_partido_nao_derruba_as_outras_fontes(self):
        self.gravar("web/nomes.json", '{"bia-chat": "Bi')
        self.gravar("web/bons", "dois\n")
        self.assertEqual(self.ver("ia")["cor"], "verde")
        self.cai(self.CHAVE, "vermelho", "falta o nome")

    def test_total_menor_que_o_de_ontem_e_perda(self):
        antes = {"2026-03-09": {"ia": 1000, self.CHAVE: 500}}
        itens = saude.montar(self.lugares, self.servicos, AGORA, antes)
        for item in itens["fontes"] + itens["conversas"]:
            if item["chave"] in antes["2026-03-09"]:
                self.assertEqual(item["cor"], "vermelho", item["chave"])
                self.assertIn("menos registros", item["frase"])


if __name__ == "__main__":
    unittest.main()
