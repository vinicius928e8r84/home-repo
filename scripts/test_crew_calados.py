import json
import os

from scripts.test_crew_vigia import VigiaCase

PR = dict(repo="Test", number=7, head="a" * 40, title="T")
NUNCA = (
    dict(kind="spawn_failed", worker="n1", error="x"), dict(kind="gone", worker="n2"), dict(kind="never_started", worker="n3"),
    dict(kind="not_pi", worker="n4", agent="bash"), dict(kind="stalled", worker="n5"), dict(kind="stopped", worker="n6", cause="Pi saiu"),
    dict(kind="maquina_muda", worker="mac", maquina="mac"), dict(kind="maquina_reiniciada", worker="pc", maquina="pc"),
    dict(kind="main_vermelha", worker="main", url="u", titulo="t"), dict(kind="autopull_falhou", worker="home-repo", motivo="colisão"),
    dict(kind="retomada_esgotada", worker="n7", causa="rede", tentativas=3), dict(kind="codigo_sem_pr", worker="n8"),
    dict(kind="pr_conflito", worker="autoatualiza", prs=[dict(repo="Test", pr=3, arquivos=["a.py"])]),
    dict(kind="decision_needed", worker="n9", id="D1", question="A ou B?"), dict(kind="question_for_chief", worker="n10", id="P1", question="C ou D?"),
    dict(kind="firstmate_reply", worker="firstmate", note="oi", reply="olá"), dict(kind="chief_resume_failed", worker="chief", error="sem painel"),
    dict(kind="revisao_auto", worker="n11", resultado="sem veredito, reserva liberada; abra à mão: caiu"),
    dict(kind="fila_espera", worker="n12", minutos=20, motivo="VPS: sem Folga no VPS: memória: 1 GB livres; disco: 3 GB livres"),
    dict(kind="fila_espera", worker="n13", minutos=20, motivo="cota ilegível: tudo espera a leitura voltar"),
    dict(kind="report_written", worker="n14", report="/nao/existe"), dict(kind="tipo_inventado", worker="n15", detalhe="um"),
    dict(kind="tipo_inventado", worker="n15", detalhe="dois"))
COMUM = "VPS: carga alta no VPS: 13 em 5 min (máximo 12 para abrir); PC: sem Folga no PC: memória: 2 GB livres (mínimo 4)"
EM_LOTE = (
    dict(PR, kind="pr_ready_merge", worker="l1"), dict(PR, kind="pr_ready_review", worker="l2", number=8), dict(PR, kind="pr_orfa", worker="PR #9", number=9),
    dict(kind="handoff", worker="l3"), dict(kind="merged", worker="l4"), dict(kind="revisao_auto", worker="l5", resultado="CLEAN em l5/report.md; registro"),
    dict(kind="fila_espera", worker="l6", minutos=20, motivo=COMUM))
CALADOS = (
    dict(kind="main_verde", worker="main", url="u"), dict(kind="maquina_voltou", worker="mac", maquina="mac"),
    dict(kind="report_written", worker="t-pronto", report="r"), dict(kind="merged", worker="t-pronto"))


class Calados(VigiaCase):
    def setUp(self):
        super().setUp()
        self.crew.module("crew_atraso").aberta = lambda numero: True
        self.crew.module("crew_fila").ler = lambda: [dict(name=n) for n in ("n12", "n13", "l6")]
        self.vigia = self.crew.module("crew_vigia")
        self.vigia.andar_a_fila = lambda: None

    def ligar(self):
        with open(os.path.join(self.state, "avisos-de-rotina.ligado"), "w"):
            pass

    def itens(self):
        return [item for linha in self.avisos() for item in json.loads(linha[len(self.vigia.PREFIXO):])]

    def registro(self):
        return self.crew.jsonl_entries("", self.crew.jsonl_lines(os.path.join(self.state, "calados.jsonl")))[0]

    def comando(self, *argv):
        a = dict(dict(desde=None, tipo=None), **dict(argv))
        return self.crew.module("crew_calados").comando(self.crew.argparse.Namespace(**a))

    def test_desligado_tudo_chega_como_hoje(self):
        self.add_events(CALADOS + EM_LOTE)
        self.rodada()
        itens = self.itens()
        self.assertLessEqual({"main_verde", "maquina_voltou", "merged", "pr_ready_merge"}, {i["kind"] for i in itens})
        self.assertFalse([i for i in itens if "lote" in i])
        self.assertEqual(self.registro(), [])
        self.assertIn("desligada", self.comando())

    def test_rotina_que_o_codigo_responde_nao_acorda_e_fica_no_registro(self):
        self.ligar()
        self.crew.module("crew_prs").com_pr = lambda: {"t-pronto"}
        self.add_events(CALADOS)
        self.rodada()
        self.assertEqual(self.avisos(), [])
        self.assertEqual({r["kind"]: r["destino"] for r in self.registro()}, dict(main_verde="calado", maquina_voltou="calado", merged="calado"))
        texto = self.comando()
        for parte in ("LIGADA", "Calados: 3", "- merged: 1", "- main_verde: 1", "Entregues em lote: 0"):
            self.assertIn(parte, texto)
        self.assertNotIn("main_verde", self.comando(("tipo", "merged")))
        self.assertIn("Calados: 0", self.comando(("desde", "2999-01-01")))

    def test_o_resto_vai_num_lote_que_espera(self):
        self.ligar()
        self.add_events(EM_LOTE)
        self.rodada()
        self.assertEqual({i["worker"] for i in self.itens()}, {e["worker"] for e in EM_LOTE})
        entregue = self.vigia.entregar(self.avisos())
        self.assertTrue(entregue.startswith("[rotina] %d avisos em lote" % len(EM_LOTE)), entregue)
        self.assertEqual({r["destino"] for r in self.registro()}, {"em lote"})

    def test_o_que_nunca_espera_acorda_na_hora_um_por_um(self):
        self.ligar()
        for evento in NUNCA:
            with self.subTest(evento):
                antes = len(self.avisos())
                self.add_events([evento])
                self.rodada(0)
                novas = self.avisos()[antes:]
                entregue = self.vigia.entregar(novas)
                self.assertIn(evento.get("detalhe", evento["worker"] if "maquina" not in evento else evento["maquina"]).split()[0] if evento["kind"] not in (
                    "main_vermelha", "autopull_falhou", "pr_conflito", "firstmate_reply") else self.vigia.PREFIXO, entregue)
                self.assertNotIn("[rotina]", entregue)
        self.assertEqual(self.registro(), [])

    def test_dois_avisos_de_tipo_sem_regra_chegam_os_dois(self):
        self.ligar()
        self.add_events(NUNCA[-2:])
        self.rodada()
        entregue = self.vigia.entregar(self.avisos())
        self.assertIn('"um"', entregue)
        self.assertIn('"dois"', entregue)

    def test_erro_leva_o_lote_junto(self):
        self.ligar()
        self.add_events([EM_LOTE[0], NUNCA[1]])
        self.rodada()
        entregue = self.vigia.entregar(self.avisos())
        self.assertTrue(entregue.startswith(self.vigia.PREFIXO + "erro: n2"), entregue)
        self.assertIn("[rotina] 1 aviso em lote", entregue)

    def test_relatorio_so_espera_quando_diz_feito_e_nao_pergunta(self):
        self.ligar()
        regra = self.crew.module("crew_avisos_regra")
        caminho = os.path.join(self.tmp, "r.md")
        for texto, destino in (("**Resultado**: feito — pronto", regra.LOTE), ("**Resultado**: bloqueado — sem acesso", regra.HORA),
                               ("**Resultado**: feito | parcial | bloqueado", regra.HORA), ("sem a linha", regra.HORA),
                               ("**Resultado**: parcial — não está feito", regra.HORA), ("**Resultado**: feito\n\n## Perguntas\nA ou B?\n", regra.HORA)):
            self.crew.write_text(caminho, texto)
            self.assertEqual(regra.destino(dict(kind="report_written", worker="w", report=caminho), set()), destino, texto)

    def test_mesclada_so_cala_quando_o_codigo_vai_fechar_o_worker(self):
        self.ligar()
        self.add_events([dict(kind="report_written", worker="w", report="r"), dict(kind="spawned", worker="w"), dict(kind="merged", worker="w")])
        self.rodada()
        self.assertIn("merged", {i["kind"] for i in self.itens()})

    def test_sem_conseguir_registrar_nada_e_calado(self):
        self.ligar()
        os.makedirs(os.path.join(self.state, "calados.jsonl"))
        self.add_events(CALADOS[:1])
        self.rodada()
        self.assertEqual([i["kind"] for i in self.itens()], ["main_verde"])

    def test_mensagem_do_dono_e_de_worker_entram_na_caixa_intactas(self):
        self.ligar()
        linhas = ["[mesa] o dono escreveu na Mesa: para tudo", "[time] w avisa o chief: a main ficou verde"]
        for linha in linhas:
            self.crew.tell_chief(None, linha)
        self.add_events(CALADOS[:1])
        self.rodada()
        self.assertEqual(self.avisos(), linhas)
        self.assertEqual(self.vigia.entregar(self.avisos()), "\n".join(linhas))
