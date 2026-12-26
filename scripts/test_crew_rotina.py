import json
import os
import unittest
from unittest import mock

from scripts import crew
from scripts.crew_pasta import pasta_temporaria

rotina = crew.module("crew_rotina")
vigia = crew.module("crew_vigia")
FALAS = (
    "a suíte ficou vermelha", "revisão deu FINDINGS de risco ALTA", "a chave vazou no log", "me dá o ok", "falta o seu ok para subir",
    "qual das duas", "Vinicius pediu para parar tudo", "metade lida")

CERTO = json.dumps(dict(ok=True, delivered=True), indent=2)
RECADOS = (
    (CERTO, True), (CERTO + "\n" + CERTO + "\n", True), ("", False), (CERTO + '\n{"ok": false}', False), ('{"ok": true, "delivered": false}', False),
    ('{"ok": true, "error": "x"}', False), ("Traceback\n" + CERTO, False), ("crew.py: error: falta o nome\n" + CERTO, False),
    (CERTO + "\nbash: crwe: command not found\n" + CERTO, False), ("[]", False), ('{"delivered": true}', False))


class PodeEsperar(unittest.TestCase):
    def test_texto_de_worker_sempre_acorda(self):
        for fala in FALAS:
            for marca in ("", "sem pressa: "):
                with self.subTest(marca + fala):
                    self.assertFalse(rotina.pode_esperar("[time] w avisa o chief: " + marca + fala))

    def test_so_a_lista_fechada_espera(self):
        tipos = set().union(*vigia.ACORDAM.values()) | {"report_written", "lembrete", "prazo", "tipo_novo"}
        self.assertEqual({t for t in tipos if rotina.pode_esperar(dict(kind=t, texto="x"))}, {"merged", "main_verde", "handoff", "pr_ready_review", "rascunhos_prontos"})

    def test_fila_parada_acorda_por_qualquer_motivo(self):
        for motivo in ("cota ilegível: tudo espera a leitura voltar", "o repo não está clonado", "disco: 13 GB livres", "respiro"):
            self.assertFalse(rotina.pode_esperar(dict(kind="fila_espera", texto=motivo)))

    def test_lembrete_de_pr_parada_acorda(self):
        self.assertFalse(rotina.pode_esperar(dict(kind="pr_ready_review", texto="x", lembrete=True)))

    def test_recados_do_chief_esperam_so_com_o_log_limpo(self):
        log = os.path.join(pasta_temporaria(self, "crew-rotina-"), "a.log")
        linha = "[time] recados: juiz, 468: acabou, deu certo. Log: " + log
        self.assertFalse(rotina.pode_esperar(linha))
        for texto, espera in RECADOS:
            with open(log, "w", encoding="utf-8") as f:
                f.write(texto)
            self.assertEqual(rotina.pode_esperar(linha), espera, texto)
        with open(log, "w", encoding="utf-8") as f:
            f.write("ok")
        self.assertFalse(rotina.pode_esperar(linha.replace("deu certo", "FALHOU (código 1)")))
        self.assertFalse(rotina.pode_esperar(linha.replace("recados: juiz", "merge da 1")))


class Entregar(unittest.TestCase):
    def setUp(self):
        self.pasta = pasta_temporaria(self, "crew-rotina-")
        for alvo in (mock.patch.object(crew, "STATE", self.pasta), mock.patch.object(crew, "read_events", list), mock.patch.object(crew, "decisions", dict)):
            alvo.start()
            self.addCleanup(alvo.stop)

    def linha(self, *itens):
        return vigia.PREFIXO + json.dumps(list(itens))

    def test_pergunta_que_se_junta_a_pr_acorda(self):
        pr = dict(kind="pr_ready_review", worker="w", repo="r", number=7, head="a", texto="r#7 pronta")
        pergunta = dict(kind="question_for_chief", worker="w", pedido=["P", "1"], texto="P1 sobre a #7")
        self.assertTrue(vigia.entregar([self.linha(pr)]).startswith("[rotina] 1 aviso em lote"))
        junto = vigia.entregar([self.linha(pr, pergunta)])
        self.assertNotIn("[rotina]", junto)
        self.assertIn("P1 sobre a #7", junto)

    def test_lembrete_da_mesma_pr_acorda_com_o_aviso_original(self):
        pr = dict(kind="pr_ready_review", worker="w", repo="r", number=7, head="a", texto="r#7 pronta")
        lembrete = dict(pr, lembrete=True, texto="r#7 parada")
        for linhas in ([self.linha(pr), self.linha(lembrete)], [self.linha(lembrete, pr)], [self.linha(pr), self.linha(lembrete), self.linha(pr)]):
            saiu = vigia.entregar(linhas)
            self.assertNotIn("[rotina]", saiu)
            self.assertEqual(saiu.count("r#7"), 1)
            self.assertIn("r#7 pronta", saiu)
        self.assertIn("[rotina]", vigia.entregar([self.linha(pr), self.linha(pr)]))

    def test_pr_orfa_nao_vira_rotina_quando_fica_pronta(self):
        orfa = dict(kind="pr_orfa", worker="w", repo="r", number=7, head="a", texto="r#7 sem dono")
        saiu = vigia.entregar([self.linha(orfa, dict(orfa, kind="pr_ready_review", texto="r#7 pronta"))])
        self.assertNotIn("[rotina]", saiu)

    def test_main_verde_antiga_nao_sai_depois_de_ficar_vermelha_de_novo(self):
        verde = self.linha(dict(kind="main_verde", worker="main", texto="voltou"))
        self.assertIn("voltou", vigia.entregar([verde]))
        with open(os.path.join(self.pasta, "main_vermelha.json"), "w", encoding="utf-8") as f:
            json.dump(dict(vermelha=True), f)
        self.assertEqual(vigia.entregar([verde]), "")


if __name__ == "__main__":
    unittest.main()
