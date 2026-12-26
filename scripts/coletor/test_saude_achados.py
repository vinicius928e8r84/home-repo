import json
import unittest
from datetime import timedelta

from scripts.coletor import saude
from scripts.coletor.test_saude import AGORA, Copia


class UltimosAchados(Copia):
    CHAVE = "whatsapp:bia-chat"

    def test_mensagens_temporarias_dizem_desde_quando_nao_ha_coleta(self):
        self.zap("RESULTADO Temporarias linha 1")
        self.cai(
            self.CHAVE,
            "vermelho",
            "Mensagens temporárias (90 dias): o WhatsApp Web não exporta. Sem coleta desde 10/03.",
        )

    def test_temporarias_sem_nada_guardado_nao_inventa_data(self):
        self.gravar("persona/bruto/whatsapp.jsonl", "")
        self.zap("RESULTADO Temporarias linha 1")
        item = self.ver(self.CHAVE)
        self.assertIn("Mensagens temporárias", item["frase"])
        self.assertNotIn("desde", item["frase"])

    def test_exportacao_apagada_depois_de_guardada_nao_e_falha(self):
        caminho = self.lugares.persona / "entrada/whatsapp/bia-chat.zip"
        chegou = AGORA - timedelta(hours=5)
        caminho.unlink()
        self.gravar(
            "persona/bruto/whatsapp-apagadas.json",
            json.dumps({"bia-chat": chegou.isoformat()}),
        )
        item = self.ver(self.CHAVE)
        self.assertEqual(item["cor"], "verde", item["frase"])

    def test_diaria_de_ontem_que_fica_de_fora_nao_vira_recem_chegada(self):
        self.gravar("web/diario.txt", "bia-chat\n", AGORA - timedelta(hours=1))
        self.gravar("web/diario-ultimo.txt", "data\nsaida 0\n")
        antes = {"2026-03-09": {"diaria:bia-chat": 1}}
        itens = saude.montar(self.lugares, self.servicos, AGORA, antes)["conversas"]
        item = next(item for item in itens if item["chave"] == self.CHAVE)
        self.assertEqual((item["cor"], item["problema"]), ("vermelho", True))
        self.assertIn("ficou de fora", item["frase"])

    def test_o_dia_guarda_quem_estava_na_lista_diaria(self):
        estado = saude.montar(self.lugares, self.servicos, AGORA)
        hoje = saude.passo_de_dias({}, estado, AGORA)["2026-03-10"]
        self.assertIn("diaria:bia-chat", hoje)
        self.assertNotIn("diaria:caio-chat", hoje)

    def test_servico_sem_resposta_nao_se_diz_desligado(self):
        sem = saude.Servico(None, "", False, consultado=False)
        self.servicos = {"coletor": sem, "whatsapp": sem}
        for chave in ("ia", self.CHAVE):
            self.cai(chave, "vermelho", "Não consegui consultar o serviço")


class PontosSemTeste(Copia):
    CHAVE = "whatsapp:bia-chat"

    def test_fonte_nao_e_julgada_pela_linha_durante_a_coleta(self):
        self.rodada({})
        self.servicos["coletor"] = saude.Servico(AGORA, "success", True)
        self.assertEqual(self.ver("ia")["cor"], "verde")

    def test_x_parado_no_limite_de_leituras(self):
        self.estado_x(AGORA - timedelta(hours=5), parado=True)
        self.cai("x", "vermelho", "limite de leituras")

    def test_os_dias_anteriores_ficam_e_os_velhos_saem(self):
        estado = saude.montar(self.lugares, self.servicos, AGORA)
        dias = saude.passo_de_dias(
            {"2026-03-09": {"ia": 1}, "2026-02-01": {"ia": 1}}, estado, AGORA
        )
        self.assertEqual(sorted(dias), ["2026-03-09", "2026-03-10"])

    def test_entraram_nao_compara_com_o_total_de_hoje(self):
        antes = {"2026-03-09": {"ia": 1}, "2026-03-10": {"ia": 3}}
        itens = saude.montar(self.lugares, self.servicos, AGORA, antes)["fontes"]
        self.assertEqual(itens[0]["entraram"], "2 hoje")

    def test_entre_problemas_de_mesmo_peso_vale_o_primeiro(self):
        self.servicos["coletor"] = saude.Servico(None, "success", False)
        self.bruto("ia", 0)
        self.cai("ia", "vermelho", "desligada")

    def test_arquivo_exportado_estragado(self):
        self.gravar("persona/entrada/whatsapp/bia-chat.zip", "isto não é zip")
        self.cai(self.CHAVE, "vermelho", "estragado")

    def test_conversa_que_costuma_ficar_dias_calada_nao_conta_como_parada(self):
        self.conversa("bia", [AGORA - timedelta(days=dias) for dias in (8, 18, 28)])
        self.assertEqual(self.ver(self.CHAVE)["cor"], "verde")

    def test_vale_o_ultimo_resultado_da_rodada(self):
        self.gravar(
            "web/diario-ultimo.txt",
            "data\n04:36:56 bia-chat RESULTADO SemExportar\n04:40:00 bia-chat RESULTADO ok\nsaida 0\n",
        )
        self.assertEqual(self.ver(self.CHAVE)["cor"], "verde")


if __name__ == "__main__":
    unittest.main()
