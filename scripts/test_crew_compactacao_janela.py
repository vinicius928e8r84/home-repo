import json
import os
import subprocess
import sys
import unittest

from scripts import crew_compactacao as compactacao
from scripts.test_crew_compactacao import CLI, FABLE, OPUS, SONNET, ROTEAMENTO, PastaDoPi

PEQUENO = "outro/modelo-de-128k"
MEDIO = "outro/modelo-de-200k"
GRANDE = "outro/modelo-de-400k"
SEM_JANELA = "outro/modelo-que-o-pi-nao-lista"


class Janelas(PastaDoPi):
    def test_le_a_janela_de_cada_modelo_do_pi(self):
        janelas = compactacao.janelas_do_pi(self.pasta, self.pi)
        self.assertEqual((janelas[OPUS], janelas[PEQUENO], janelas[MEDIO], janelas[GRANDE]), (1000000, 128000, 200000, 400000))

    def test_entende_a_casa_decimal_do_pi(self):
        self.assertEqual([compactacao.numero_de_tokens(t) for t in ("1M", "1.0M", "262.1K", "8.2K")], [1000000, 1000000, 262100, 8200])
        with self.assertRaises(ValueError):
            compactacao.numero_de_tokens("grande")

    def test_pi_que_nao_existe_vira_erro(self):
        with self.assertRaises(ValueError):
            compactacao.janelas_do_pi(self.pasta, os.path.join(self.bin, "nao-existe"))


class ReservaPelaJanela(PastaDoPi):
    def reservas(self):
        overrides = self.ler().get("compaction", {}).get("modelOverrides", {})
        return {modelo: valor["reserveTokens"] for modelo, valor in overrides.items()}

    def test_a_reserva_deixa_150000_de_contexto_em_cada_modelo(self):
        self.assertEqual(compactacao.garantir(self.pasta, [OPUS, MEDIO, GRANDE], self.pi), [OPUS, MEDIO, GRANDE])
        self.assertEqual(self.reservas(), {OPUS: 850000, MEDIO: 50000, GRANDE: 250000})

    def test_janela_de_150000_ou_menos_nao_ganha_override(self):
        self.assertEqual(compactacao.garantir(self.pasta, [PEQUENO], self.pi), [])
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "settings.json")))
        self.assertIsNone(compactacao.reserva_para(150000))
        self.assertEqual(compactacao.reserva_para(150001), 1)

    def test_o_que_tem_janela_pequena_nao_impede_gravar_o_resto(self):
        self.assertEqual(compactacao.garantir(self.pasta, [PEQUENO, OPUS], self.pi), [OPUS])
        self.assertEqual(self.reservas(), {OPUS: 850000})

    def test_modelo_que_o_pi_nao_lista_nao_grava_nada(self):
        with self.assertRaises(ValueError) as erro:
            compactacao.garantir(self.pasta, [OPUS, SEM_JANELA], self.pi)
        self.assertIn(SEM_JANELA, str(erro.exception))
        self.assertFalse(os.path.exists(os.path.join(self.pasta, "settings.json")))

    def test_modelo_com_override_nao_precisa_perguntar_ao_pi(self):
        self.escrever(dict(compaction=dict(modelOverrides={SEM_JANELA: dict(reserveTokens=1)})))
        self.assertEqual(compactacao.garantir(self.pasta, [SEM_JANELA], os.path.join(self.bin, "nao-existe")), [])

    def test_conferencia_ignora_janela_pequena_e_reprova_modelo_sem_janela(self):
        self.assertEqual(compactacao.problemas([self.pasta], [PEQUENO], self.pi), [])
        achados = compactacao.problemas([self.pasta], [SEM_JANELA], self.pi)
        self.assertEqual(len(achados), 1)
        self.assertIn(SEM_JANELA, achados[0])

    def test_so_confere_nao_grava_para_modelo_fora_do_roteamento(self):
        self.assertEqual(compactacao.cuidar([self.pasta], PEQUENO, False, self.pi), dict(corrigidos=[], faltam=[], erros=[]))
        self.assertEqual(compactacao.cuidar([self.pasta], GRANDE, False, self.pi)["faltam"], [self.pasta])

    def test_linha_de_comando_conta_o_que_gravou_e_o_que_nao_precisa(self):
        saida = subprocess.run([sys.executable, "-X", "utf8", "-I", CLI, "--pi", self.pi, self.pasta, GRANDE, PEQUENO],
                               capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertIn("gravei reserveTokens 250000 para " + GRANDE, saida.stdout)
        self.assertIn("a janela de %s não passa de 150000" % PEQUENO, saida.stdout)

    def test_roteamento_inteiro_com_modelo_de_janela_pequena(self):
        roteamento = dict(ROTEAMENTO, routes=dict(ROTEAMENTO["routes"], plan=dict(model=PEQUENO, thinking="low")))
        arquivo = os.path.join(self.pasta, "model_routing.json")
        with open(arquivo, "w", encoding="utf-8") as f:
            json.dump(roteamento, f)
        saida = subprocess.run([sys.executable, "-X", "utf8", "-I", CLI, "--pi", self.pi, self.pasta, "--roteamento", arquivo],
                               capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual(self.reservas(), {FABLE: 850000, OPUS: 850000, SONNET: 850000})


if __name__ == "__main__":
    unittest.main()
