import json
import subprocess
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest import mock

from scripts.coletor import saude, saude_avisos

AGORA = datetime(2026, 3, 10, 15, 0, tzinfo=UTC)


def estado(cor="vermelho", problema=True, frase="O X está sem leitura."):
    item = {
        "chave": "x",
        "nome": "X",
        "cor": cor,
        "frase": frase,
        "problema": problema,
    }
    return {"fontes": [item], "conversas": []}


class Avisos(unittest.TestCase):
    def setUp(self):
        self.mandados = []
        self.chega = True

    def avisar(self, texto):
        self.mandados.append(texto)
        return self.chega

    def passo(self, atual, marcas, horas=0):
        return saude_avisos.avisar_novos(
            atual, marcas, AGORA + timedelta(hours=horas), self.avisar
        )

    def test_problema_novo_avisa_uma_vez_so(self):
        marcas = self.passo(estado(), {})
        self.passo(estado(), marcas, 1)
        self.assertEqual(len(self.mandados), 1)
        self.assertIn("X (vermelho): O X está sem leitura.", self.mandados[0])

    def test_amarelo_que_vira_vermelho_avisa_de_novo_e_a_volta_nao(self):
        marcas = self.passo(estado("amarelo"), {})
        marcas = self.passo(estado(), marcas, 1)
        self.passo(estado("amarelo"), marcas, 2)
        self.assertEqual(len(self.mandados), 2)

    def test_vermelho_que_dura_um_dia_e_lembrado(self):
        marcas = self.passo(estado(), {})
        self.passo(estado(), marcas, 25)
        self.assertEqual(len(self.mandados), 2)

    def test_aviso_que_nao_chegou_e_mandado_de_novo(self):
        self.chega = False
        marcas = self.passo(estado(), {})
        self.passo(estado(), marcas, 1)
        self.assertEqual(len(self.mandados), 2)

    def test_resolvido_e_quebrado_de_novo_avisa(self):
        marcas = self.passo(estado(), {})
        marcas = self.passo(estado("verde", False), marcas, 1)
        self.passo(estado(), marcas, 2)
        self.assertEqual(len(self.mandados), 2)

    def test_whatsapp_so_mostra_a_cor_e_as_outras_fontes_avisam(self):
        atual = estado()
        atual["conversas"] = [{**atual["fontes"][0], "chave": "whatsapp:bia"}]
        atual["conversas"][0]["nome"] = "Bia"
        marcas = self.passo(atual, {})
        self.assertEqual(
            (list(marcas), self.mandados),
            (["x"], ["[coletor painel] X (vermelho): O X está sem leitura."]),
        )

    def test_conversa_na_fila_nao_avisa(self):
        self.passo(estado("amarelo", False), {})
        self.assertEqual(self.mandados, [])

    def test_outro_problema_da_mesma_cor_avisa(self):
        marcas = self.passo(estado("amarelo", frase="Conversa parada há 20 dias."), {})
        self.passo(estado("amarelo", frase="Número redondo (1000)."), marcas, 1)
        self.assertEqual(len(self.mandados), 2)

    def test_mesmo_problema_com_outros_numeros_nao_repete(self):
        for antes, depois in (
            ("Parada há 9 dias.", "Parada há 10 dias."),
            ("Sem leitura desde ontem às 05:00.", "Sem leitura desde 08/03 às 05:00."),
        ):
            self.mandados = []
            marcas = self.passo(estado("amarelo", frase=antes), {})
            self.passo(estado("amarelo", frase=depois), marcas, 1)
            self.assertEqual(len(self.mandados), 1, depois)

    def test_problema_que_some_durante_a_rodada_nao_avisa_de_novo(self):
        marcas = self.passo(estado("amarelo"), {})
        rodando = estado("verde", False)
        rodando["fontes"][0]["conferindo"] = True
        marcas = self.passo(rodando, marcas, 1)
        self.passo(estado("amarelo"), marcas, 2)
        self.assertEqual(len(self.mandados), 1)

    def test_marca_antiga_sem_tipo_nao_repete(self):
        self.passo(estado(), {"x": {"cor": "vermelho", "em": AGORA.isoformat()}}, 1)
        self.assertEqual(self.mandados, [])


class DoisMonitores(unittest.TestCase):
    def test_dois_ao_mesmo_tempo_avisam_uma_vez_so(self):
        mandados = []

        def avisar(texto):
            mandados.append(texto)
            time.sleep(0.2)
            return True

        with (
            tempfile.TemporaryDirectory() as pasta,
            mock.patch.object(
                saude_avisos, "ler_servico", return_value=saude.Servico(None, "", False)
            ),
        ):
            raiz = Path(pasta)
            lugares = saude.Lugares(raiz / "persona", raiz / "rotina", raiz / "web")
            with ThreadPoolExecutor(2) as juntos:
                rodadas = [
                    juntos.submit(
                        saude_avisos.rodar, lugares, raiz / "saida", avisar, AGORA
                    )
                    for _ in range(2)
                ]
            for rodada in rodadas:
                rodada.result()
            gravado = json.loads((raiz / "saida/avisados.json").read_text("utf-8"))
        self.assertEqual(len(mandados), 1)
        self.assertIn("ia", gravado)


class Rodar(unittest.TestCase):
    def test_grava_o_estado_le_o_que_ja_avisou_e_nao_deixa_resto(self):
        mandados = []

        def avisar(texto):
            mandados.append(texto)
            return True

        with (
            tempfile.TemporaryDirectory() as pasta,
            mock.patch.object(
                saude_avisos, "ler_servico", return_value=saude.Servico(None, "", False)
            ),
        ):
            raiz = Path(pasta)
            lugares = saude.Lugares(raiz / "persona", raiz / "rotina", raiz / "web")
            for _ in range(2):
                saude_avisos.rodar(lugares, raiz / "saida", avisar, AGORA)
            estado_gravado = json.loads((raiz / "saida/estado.json").read_text("utf-8"))
            restos = list((raiz / "saida").glob("*.novo"))
        self.assertEqual((len(mandados), restos), (1, []))
        self.assertTrue(estado_gravado["fontes"])


class DoSystemd(unittest.TestCase):
    def servico(
        self, proxima, ligado="active", resultado="success", agora_rodando="inactive"
    ):
        def chamar(*argumentos):
            if argumentos[0] == "list-timers":
                return json.dumps([{"next": proxima, "unit": "coletor-diario.timer"}])
            propriedades = {
                "ActiveState": ligado
                if argumentos[1].endswith(".timer")
                else agora_rodando,
                "Result": resultado,
            }
            return "".join(f"{nome}={valor}\n" for nome, valor in propriedades.items())

        return saude_avisos.ler_servico("coletor-diario", AGORA, chamar)

    def test_le_a_proxima_rodada_e_o_resultado(self):
        daqui = AGORA + timedelta(hours=3)
        servico = self.servico(int(daqui.timestamp() * 1_000_000), resultado="timeout")
        self.assertEqual(
            (servico.proxima, servico.resultado, servico.rodando),
            (daqui, "timeout", False),
        )

    def test_systemctl_que_falha_nao_derruba_o_monitor(self):
        for falha in (
            subprocess.CalledProcessError(1, "systemctl"),
            subprocess.TimeoutExpired("systemctl", 60),
            FileNotFoundError("systemctl"),
        ):
            chamar = mock.Mock(side_effect=falha)
            servico = saude_avisos.ler_servico("coletor-diario", AGORA, chamar)
            self.assertFalse(servico.consultado, falha)

    def test_timer_desligado_nao_tem_proxima(self):
        self.assertIsNone(self.servico(None, ligado="inactive").proxima)

    def test_rodando_agora_nao_conta_como_desligado(self):
        servico = self.servico(None, agora_rodando="activating")
        self.assertEqual((servico.proxima, servico.rodando), (AGORA, True))


if __name__ == "__main__":
    unittest.main()
