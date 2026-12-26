import contextlib
import io
import json
import os
import types
import unittest

from scripts.test_crew import git, utc_minutes_ago
from scripts.test_crew_close_sem_force import CasoDeFechar
from scripts.test_crew_dono import estado, sessao
from scripts.test_crew_fila import SEM_MEMORIA, FilaCase
from scripts.test_crew_vigia_fecha import CasoMesclado


def ficha(caso, worker, estado="roda"):
    pasta = os.path.join(caso.state, "_pesado")
    os.makedirs(pasta, exist_ok=True)
    caminho = os.path.join(pasta, "f1.json")
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(dict(id="f1", pid=os.getpid(), em=1, estado=estado, prioridade="normal", comando="montar.py", worker=worker), f)
    return caminho


class CloseDeQuemEstaEmServico(CasoDeFechar):
    def estado(self, **campos):
        with open(self.crew.read_meta("t-job")["state_file"], "w", encoding="utf-8") as f:
            json.dump(campos, f)

    def sem_estado(self, **campos):
        meta = self.crew.read_meta("t-job")
        os.remove(meta["state_file"])
        self.crew.write_meta({**meta, **campos})

    def test_trabalhando_recusa_e_parado_fecha(self):
        self.estado(state="working", turns=1)
        self.recusou("t-job está trabalhando agora. Espere terminar, ou passe --force")
        self.estado(state="idle", turns=2)
        self.fechou()

    def test_trabalhando_com_force_fecha(self):
        self.estado(state="working", turns=1)
        self.crew.module("crew_destino").recusar_sem_destino = lambda *a: None
        self.assertTrue(self.crew.cmd_close(types.SimpleNamespace(name="t-job", force=True))["ok"])

    def test_trabalhando_com_o_painel_morto_fecha(self):
        self.estado(state="working", turns=1)
        self.herdr.panes["w4:p1"]["alive"] = False
        self.fechou()

    def test_comecando_recusa(self):
        self.sem_estado()
        self.recusou("ainda está começando")

    def test_abertura_que_falhou_nao_esta_comecando(self):
        self.sem_estado(error=dict(step="pane", error="x"))
        self.fechou()

    def test_pesado_dele_rodando_recusa_e_quando_acaba_fecha(self):
        caminho = ficha(self, "t-job")
        self.recusou("tem um comando pesado rodando (montar.py)")
        os.remove(caminho)
        self.fechou()

    def test_pesado_dele_na_fila_recusa(self):
        ficha(self, "t-job", "espera")
        self.recusou("tem um comando pesado na fila (montar.py)")

    def test_pesado_de_outro_nao_segura(self):
        ficha(self, "t-outro")
        self.fechou()


class VigiaNaoFechaQuemEstaEmServico(CasoMesclado):
    def estado(self, **campos):
        with open(os.path.join(self.state, "t-job", "state.json"), "w", encoding="utf-8") as f:
            json.dump(campos, f)

    def retrato_velho(self):
        with open(os.path.join(self.state, "t-job", "watch.json"), "w", encoding="utf-8") as f:
            json.dump(dict(state="idle", turns=12, report=True, merged=True), f)

    def ciclo(self):
        saida = io.StringIO()
        with contextlib.redirect_stdout(saida):
            self.crew.module("crew_vigia").fechar_mesclados()
        return " ".join(json.loads(linha)["error"] for linha in saida.getvalue().splitlines())

    def aberto(self):
        return len(self.crew.workers()) == 1

    def parado_e_mesclado(self):
        self.worker_com_branch(mesclada=True, relatorio=True)
        self.retrato_velho()
        self.estado(state="idle", turns=12, at=utc_minutes_ago(60))

    def dentro_da_trava(self, faz):
        troca = self.crew.module("crew_troca")
        original = troca.trancado

        @contextlib.contextmanager
        def trancado(nome, passo):
            with original(nome, passo) as minha:
                faz()
                yield minha
        troca.trancado = trancado

    def test_mesclado_com_pesado_espera_ele_acabar(self):
        self.parado_e_mesclado()
        caminho = ficha(self, "t-job")
        self.ciclo()
        self.assertTrue(self.aberto())
        os.remove(caminho)
        self.ciclo()
        self.assertFalse(self.aberto())

    def test_retrato_velho_diz_parado_mas_ele_trabalha(self):
        self.parado_e_mesclado()
        self.estado(state="working", turns=12, at=utc_minutes_ago(0))
        self.assertEqual(self.ciclo(), "")
        self.assertTrue(self.aberto())

    def test_o_clean_sai_o_recado_chega_e_ele_fica(self):
        self.parado_e_mesclado()
        destino = self.crew.module("crew_destino")

        def sem_clean(meta, herdeira):
            raise self.crew.Fail("close", "t-job tem a PR #1392 aberta e sem revisão CLEAN")
        com_clean, destino.recusar_sem_destino = destino.recusar_sem_destino, sem_clean
        for _ in range(3):
            self.assertIn("sem revisão CLEAN", self.ciclo())
        destino.recusar_sem_destino = com_clean
        self.crew.cmd_tell(types.SimpleNamespace(name="t-job", message="#1392 CLEAN: corrija o corpo"))
        self.assertEqual(self.ciclo(), "")
        self.assertTrue(self.aberto())
        self.estado(state="idle", turns=13, at=utc_minutes_ago(-1))
        self.ciclo()
        self.assertFalse(self.aberto())

    def test_resposta_que_chegou_depois_do_ultimo_turno_segura(self):
        self.parado_e_mesclado()
        self.crew.emit("decision_answered", "t-job", id="P1")
        self.ciclo()
        self.assertTrue(self.aberto())

    def test_recado_para_outro_worker_nao_segura(self):
        self.parado_e_mesclado()
        self.crew.emit("told", "t-outro", message="oi")
        self.ciclo()
        self.assertFalse(self.aberto())

    def test_recado_que_chega_com_a_trava_na_mao_segura(self):
        self.parado_e_mesclado()
        self.dentro_da_trava(lambda: self.crew.emit("told", "t-job", message="mais uma coisa"))
        self.assertIn("recebeu recado depois do último turno", self.ciclo())
        self.assertTrue(self.aberto())
        self.assertTrue(self.herdr.panes["w4:p1"]["alive"])

    def test_turno_que_comeca_com_a_trava_na_mao_segura(self):
        self.parado_e_mesclado()
        self.dentro_da_trava(lambda: self.estado(state="working", turns=12, at=utc_minutes_ago(0)))
        self.assertIn("está trabalhando agora", self.ciclo())
        self.assertTrue(self.aberto())
        self.assertTrue(self.herdr.panes["w4:p1"]["alive"])

    def test_o_evento_diz_quem_fechou_e_por_que_e_o_chief_recebe_uma_linha(self):
        self.parado_e_mesclado()
        avisos = self.rodada()
        fechado = [e for e in self.events() if e["kind"] == "closed"]
        self.assertEqual([(e["quem"], e["motivo"]) for e in fechado], [("vigia", "a branch entrou na base e o relatório está pronto")])
        self.assertEqual(sum("fechado sozinho: t-job: a branch entrou na base" in aviso for aviso in avisos), 1, avisos)


class FechadoAMao(CasoDeFechar):
    def test_o_evento_diz_quem_fechou_e_o_chief_nao_e_avisado(self):
        self.fechou()
        fechado = [e for e in self.events() if e["kind"] == "closed"]
        self.assertEqual([(e["quem"], e["motivo"]) for e in fechado], [("chief", "close")])
        self.assertIsNone(self.crew.module("crew_vigia").motivo(fechado[0], set(), {}))


class FilaNaoFechaQuemEstaEmServico(FilaCase):
    def setUp(self):
        super().setUp()
        self.parado_com_relatorio("velho", "w4:p2", 300)
        self.parado_com_relatorio("meio", "w4:p3", 120)

    def fechados(self, motivo=SEM_MEMORIA):
        self.recursos(folga=False, motivo=motivo)
        self.spawn("espera")
        self.watch()
        return [e["worker"] for e in self.events() if e["kind"] == "closed"]

    def pedido(self, *estados, quem="velho"):
        pasta = os.path.join(self.home, "video-dados", "links-do-dono")
        os.makedirs(pasta)
        with open(os.path.join(pasta, "pedidos.jsonl"), "w", encoding="utf-8") as f:
            f.writelines(json.dumps(dict(tipo="estado", id="t-1", estado=estado, quem=quem)) + "\n" for estado in estados)

    def test_com_memoria_curta_fecha_o_mais_antigo(self):
        self.assertEqual(self.fechados(), ["velho"])

    def test_com_pesado_fica_e_sai_o_seguinte(self):
        ficha(self, "velho")
        self.assertEqual(self.fechados(), ["meio"])

    def test_com_recado_fica_e_sai_o_seguinte(self):
        self.crew.emit("told", "velho", message="mais uma coisa")
        self.assertEqual(self.fechados(), ["meio"])

    def test_com_pedido_do_dono_andando_fica_e_sai_o_seguinte(self):
        self.pedido("andando", quem="outro, velho")
        self.assertEqual(self.fechados(), ["meio"])

    def test_pedido_do_dono_ja_feito_nao_segura(self):
        self.pedido("andando", "feito")
        self.assertEqual(self.fechados(), ["velho"])

    def test_com_pagina_esperando_o_voto_fica_e_sai_o_seguinte(self):
        pasta = os.path.join(self.tmp, "lavish")
        os.makedirs(pasta)
        os.environ["LAVISH_AXI_STATE_DIR"] = pasta
        with open(os.path.join(pasta, "state.json"), "w", encoding="utf-8") as f:
            f.write(estado(sessao(self.crew.read_meta("velho")["worktree"] + "/voto.html", "http://pc.exemplo:4387/session/aaaa")))
        self.crew.write_meta({**self.crew.read_meta("meio"), "worktree": os.path.join(self.home, "worktrees", "Test-meio")})
        self.assertEqual(self.fechados(), ["meio"])

    def test_se_o_close_recusa_o_primeiro_tenta_o_seguinte_e_nunca_forca(self):
        pasta = os.path.join(self.home, "worktrees", "Test-velho")
        git(self.repo, "worktree", "add", "-q", "-b", "pi/velho", pasta, "origin/main")
        with open(os.path.join(pasta, "prova.md"), "w", encoding="utf-8") as f:
            f.write("só existe aqui")
        self.crew.write_meta({**self.crew.read_meta("velho"), "worktree": pasta, "branch": "pi/velho"})
        self.assertEqual(self.fechados(), ["meio"])
        self.assertTrue(os.path.isfile(os.path.join(pasta, "prova.md")))

    def test_espera_por_carga_nao_fecha_ninguem(self):
        self.assertEqual(self.fechados("processador: carga de 5 min 13,4 em 8 núcleos (máximo 12,0)"), [])

    def test_carga_alta_medida_na_hora_nao_fecha_ninguem(self):
        self.crew.module("crew_fila").carga_de = lambda leitura: 13.42
        self.assertEqual(self.fechados(), [])
        self.assertIn("carga alta no PC: 13.42", self.fila()[0]["espera"])

    def test_sem_folga_e_sem_motivo_na_leitura_nao_fecha_ninguem(self):
        self.assertEqual(self.fechados(None), [])

    def test_memoria_e_carga_juntas_nao_fecham_ninguem(self):
        self.assertEqual(self.fechados(SEM_MEMORIA + "; processador: uso 99% (máximo 95)"), [])

    def test_memoria_curta_em_outra_maquina_nao_fecha_quem_esta_nesta(self):
        self.recursos("vps", folga=False, motivo=SEM_MEMORIA)
        self.spawn("espera", host="vps")
        self.watch()
        self.assertEqual([e for e in self.events() if e["kind"] == "closed"], [])


if __name__ == "__main__":
    unittest.main()
