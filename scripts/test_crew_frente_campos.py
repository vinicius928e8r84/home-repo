import datetime
import json
import os
import unittest

from scripts.test_crew_frentes import FrentesCase, issue

COMPLETA = "Um texto qualquer.\n\n**Próximo passo**: escolher o fornecedor\n- Responsável: o Chief\nHora: {hora}\nPronto quando: três orçamentos na pasta\n"


def daqui_a(horas):
    return (datetime.datetime.now() + datetime.timedelta(hours=horas)).strftime("%Y-%m-%d %H:%M")


class CamposCase(FrentesCase):
    def frente_com(self, corpo, numero=300, estado="open"):
        self.github.issues = [i for i in self.github.issues if i["number"] != numero]
        self.github.issues.append(issue(numero, "Mudança de galpão", estado, rotulos=["frente"], corpo=corpo))
        self.crew.module("crew_frentes").refresh(agora=True)

    def quadro_dela(self):
        return self.frente(self.texto(tudo=True), 300)

    def do_chief(self):
        return [linha for linha in self.told_chief() if "Test#300" in linha]


class CamposNaMesa(CamposCase):
    def test_mostra_passo_responsavel_hora_e_condicao_de_pronto(self):
        hora = daqui_a(5)
        self.frente_com(COMPLETA.format(hora=hora))
        dela = self.quadro_dela()
        self.assertIn("próximo passo: escolher o fornecedor", dela)
        self.assertIn("responsável: o Chief · hora: %s · pronto quando: três orçamentos na pasta" % hora, dela)
        self.assertNotIn("aviso", dela)

    def test_o_json_traz_os_campos_e_os_avisos(self):
        self.frente_com("Próximo passo: medir\nHora: %s" % daqui_a(-2))
        dela = next(f for f in self.texto(json=True)["frentes"] if f["numero"] == 300)
        self.assertEqual((dela["proximo"], dela["campos"]["passo"]), ("medir", "medir"))
        self.assertEqual(len(dela["avisos"]), 2)

    def test_a_spec_que_sai_do_mapa_vale_sobre_o_mapa(self):
        for item in self.github.issues:
            if item["number"] in (26, 66):
                self.addCleanup(item.update, body=item["body"])
                item["body"] += "\nPróximo passo: passo da %d\n" % item["number"]
        self.crew.module("crew_frentes").refresh(agora=True)
        self.assertIn("próximo passo: passo da 66", self.frente(self.texto(tudo=True), 26))


class Avisos(CamposCase):
    def test_frente_sem_proximo_passo_avisa_na_mesa_e_o_chief_uma_vez(self):
        self.frente_com(COMPLETA.format(hora=daqui_a(5)).replace("**Próximo passo**: escolher o fornecedor", ""))
        self.assertIn("aviso: falta próximo passo", self.quadro_dela())
        self.watch()
        self.watch()
        self.assertEqual(len(self.do_chief()), 1)
        self.assertIn("falta próximo passo", self.do_chief()[0])

    def test_frente_com_hora_vencida_avisa_e_a_hora_nova_que_vence_avisa_de_novo(self):
        self.frente_com(COMPLETA.format(hora=daqui_a(-3)))
        self.assertIn("aviso: a hora venceu há 3h", self.quadro_dela())
        self.watch()
        self.assertEqual(len(self.do_chief()), 1)
        self.frente_com(COMPLETA.format(hora=daqui_a(4)))
        self.watch()
        self.assertEqual(len(self.do_chief()), 1)
        self.frente_com(COMPLETA.format(hora=daqui_a(-1)))
        self.watch()
        self.assertEqual(len(self.do_chief()), 2)

    def test_campo_vazio_conta_como_falta_e_hora_ilegivel_e_dita(self):
        self.frente_com("Próximo passo:\nResponsável: o Chief\nHora: amanhã cedo\nPronto quando: assinado")
        dela = self.quadro_dela()
        self.assertIn("falta próximo passo", dela)
        self.assertIn("não entendi a hora «amanhã cedo»", dela)

    def test_frente_fechada_nao_avisa(self):
        self.frente_com("Próximo passo: x\nHora: %s" % daqui_a(-3), estado="closed")
        self.watch()
        self.assertEqual(self.do_chief(), [])


class FichaAntiga(CamposCase):
    def test_frente_sem_nenhum_campo_segue_com_o_passo_calculado_e_nao_enche_a_caixa(self):
        dela = self.frente(self.texto(tudo=True), 90)
        self.assertIn("próximo passo: «Freios no PerpetualMiner» (#92)", dela)
        self.assertIn("ficha antiga: sem próximo passo, responsável, hora e condição de pronto", dela)
        self.watch()
        self.assertFalse([linha for linha in self.told_chief() if "Test#90" in linha])

    def test_leitura_salva_antes_dos_campos_continua_valendo(self):
        self.frente_com("Sem campo nenhum.")
        caminho = self.crew.module("crew_frentes").arquivo()
        salvo = self.crew.file_state(caminho)
        for frente in salvo["frentes"]["Test"]:
            frente.pop("campos", None)
        with open(caminho, "w", encoding="utf-8") as f:
            json.dump(salvo, f)
        self.assertTrue(os.path.exists(caminho))
        self.assertIn("nenhuma sub-issue aberta: fechar a Frente ou abrir a próxima", self.quadro_dela())
        self.watch()
        self.assertEqual(self.do_chief(), [])


if __name__ == "__main__":
    unittest.main()
