import contextlib
import datetime
import io
import json
import os
import types
from unittest import mock

from scripts.test_crew_fila import utc_minutes_ago
from scripts.test_crew_vigia import VigiaCase


class PrazosCase(VigiaCase):
    def setUp(self):
        super().setUp()
        self.prazos = self.crew.module("crew_prazos")

    def ditos(self, trecho):
        return [a for a in self.avisos() if trecho in a]

    def pergunta(self, ident="D90", worker="t-job", horas=25, **campos):
        os.makedirs(self.state, exist_ok=True)
        at = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=horas)).isoformat(timespec="seconds")
        with open(os.path.join(self.state, "decisions.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(dict(dict(id=ident, worker=worker, status="open", question="Letra de 40 px na trava da cola?", repo="r", at=at), **campos)) + "\n")

    def disco(self, *livres, maquina="vps", minutos=0, **campos):
        os.makedirs(self.state, exist_ok=True)
        leitura = dict(at=utc_minutes_ago(minutos), alcancavel=True, historico=[dict(disco_livre_gb=n) for n in livres], **campos)
        with open(self.crew.module("crew_recursos").arquivo(maquina), "w", encoding="utf-8") as f:
            json.dump(leitura, f)


class FinalSemConferir(PrazosCase):
    def setUp(self):
        super().setUp()
        self.padrao = self.prazos.VIDEOS
        raiz = os.path.join(self.tmp, "videos")
        depois = os.path.join(raiz, "trabalho", "parte-1-v8.2", "depois")
        os.makedirs(depois)
        self.video, pedido = os.path.join(raiz, "parte-1-v8.2.mp4"), os.path.join(depois, "pedido.json")
        with open(self.video, "w") as f:
            f.write("v")
        with open(pedido, "w") as f:
            json.dump(dict(video=self.video, pasta=depois, parte="p.json", raiz=raiz, repo="/repo"), f)
        for caminho in (self.video, pedido):
            os.utime(caminho, (1000, 1000))
        self.pedido = pedido
        self.resultado = os.path.join(depois, "conferir.json")
        self.prazos.VIDEOS = raiz

    def test_avisa_uma_vez(self):
        self.rodada()
        self.rodada()
        self.assertEqual(len(self.ditos("não tem resultado do conferir")), 1)

    def ditos_do_video(self):
        return len(self.ditos("não tem resultado do conferir"))

    def test_a_hora_que_vira_nao_repete_e_o_video_refeito_avisa(self):
        modulo = self.crew.module("video/revisar/sem_conferir")
        for hora in (5, 6, 7):
            with mock.patch.object(modulo, "time", types.SimpleNamespace(time=lambda hora=hora: 1000 + hora * 3600)):
                self.rodada()
        self.assertEqual(self.ditos_do_video(), 1)
        os.utime(self.video, (2000, 2000))
        self.rodada()
        self.assertEqual(self.ditos_do_video(), 2)

    def test_video_que_some_e_volta_nao_repete(self):
        self.rodada()
        os.rename(self.video, self.video + ".fora")
        self.rodada()
        os.rename(self.video + ".fora", self.video)
        self.rodada()
        self.assertEqual(self.ditos_do_video(), 1)

    def test_olha_a_pasta_dos_videos_do_dono(self):
        self.assertEqual(self.padrao, "~/edicao-padrao")

    def test_erro_nos_videos_nao_cala_o_disco_e_sai_como_erro_do_vigia(self):
        with open(self.pedido, "w") as f:
            f.write("[" * 100000)
        self.disco(7)
        with contextlib.redirect_stdout(io.StringIO()) as saida:
            self.crew.module("crew_vigia").rodada("w1:p1")
        self.assertEqual(len(self.ditos("disco do VPS")), 1)
        erros = [json.loads(linha) for linha in saida.getvalue().splitlines() if '"prazos"' in linha]
        self.assertEqual([e["ok"] for e in erros], [False])
        self.assertIn("RecursionError", erros[0]["error"])

    def test_checagem_inteira_quebrada_nao_cala_o_disco_nem_perde_o_aviso_na_caixa(self):
        self.rodada()
        self.disco(7)
        with mock.patch.object(self.crew.module("video/revisar/sem_conferir"), "atrasados", side_effect=RuntimeError("quebrou")):
            self.assertEqual(self.prazos.rodada("w1:p1"), "RuntimeError: quebrou")
            entregue = self.crew.module("crew_vigia").entregar(self.avisos())
        self.assertIn("disco do VPS", entregue)
        self.assertIn("parte-1-v8.2.mp4", entregue)

    def test_com_resultado_nao_avisa(self):
        with open(self.resultado, "w") as f:
            f.write("{}")
        self.rodada()
        self.assertEqual(self.ditos("não tem resultado do conferir"), [])


class DiscoAvisaAntesDeTravar(PrazosCase):
    def test_avisa_uma_vez_abaixo_de_25_e_outra_abaixo_de_15(self):
        vistos = []
        for livre in (40, 26, 24.9, 20, 24, 14.8, 7):
            self.disco(livre)
            self.rodada()
            vistos.append(len(self.ditos("disco do VPS")))
        self.assertEqual(vistos, [0, 0, 1, 1, 1, 2, 2])
        self.assertIn("24,9 GB livres", self.ditos("disco do VPS")[0])

    def test_queda_direta_da_um_aviso_so(self):
        self.disco(7)
        self.rodada()
        self.rodada()
        self.assertEqual(len(self.ditos("disco do VPS")), 1)

    def test_so_volta_a_avisar_depois_de_passar_de_30(self):
        vistos = []
        for livre in (24, 29, 24, 31, 24):
            self.disco(livre)
            self.rodada()
            vistos.append(len(self.ditos("disco do VPS")))
        self.assertEqual(vistos, [1, 1, 1, 1, 2])

    def test_leitura_velha_queda_de_um_instante_ou_maquina_fora_nao_avisam(self):
        self.disco(7, minutos=60)
        self.disco(40, 40, 7, maquina="mac")
        self.disco(maquina="pc", erro="fora")
        self.rodada()
        self.assertEqual(self.ditos("disco do"), [])

    def na_entrega(self):
        return self.crew.module("crew_vigia").entregar(self.avisos())

    def test_aviso_na_caixa_so_some_acima_de_30(self):
        self.disco(24.9)
        self.rodada()
        for livre, minutos in ((25.1, 0), (30, 0), (7, 16), (31, 16)):
            with self.subTest(livre=livre, minutos=minutos):
                self.disco(livre, minutos=minutos)
                self.assertIn("disco do VPS", self.na_entrega())
        self.disco(maquina="vps", erro="fora")
        self.assertIn("disco do VPS", self.na_entrega())
        self.disco(30.1)
        self.assertEqual(self.na_entrega(), "")

    def test_estado_com_conteudo_estranho_nao_derruba_a_rodada(self):
        for estranho in ("[]", '{"avisados": null}', '{"avisados": 3}', "{"):
            with self.subTest(estranho):
                antes = len(self.ditos("disco do VPS"))
                self.crew.write_text(self.prazos.arquivo(), estranho)
                self.disco(7)
                self.rodada()
                self.assertEqual(len(self.ditos("disco do VPS")), antes + 1)

    def test_leitura_vale_por_15_minutos_em_qualquer_maquina(self):
        self.disco(7, maquina="mac", minutos=16)
        self.rodada(0)
        self.assertEqual(self.ditos("disco do"), [])
        self.disco(7, maquina="mac", minutos=14)
        self.rodada(0)
        self.assertEqual(len(self.ditos("disco do Mac")), 1)

    def test_leitura_perdida_nao_repete_o_aviso(self):
        self.disco(24)
        self.rodada()
        self.disco(24, minutos=60)
        self.rodada()
        self.disco(24)
        self.rodada()
        self.assertEqual(len(self.ditos("disco do VPS")), 1)


class PerguntaAoDonoNaoEnvelhece(PrazosCase):
    def test_a_d90_avisa_uma_vez_e_as_de_hoje_nao(self):
        self.pergunta("D90", worker="home-rev279", horas=141)
        self.pergunta("D97", horas=5)
        self.pergunta("P3", horas=100)
        self.pergunta("D80", horas=300, status="answered")
        self.rodada()
        self.rodada()
        ditos = self.ditos("espera o dono")
        self.assertEqual(len(ditos), 1)
        self.assertIn("D90 espera o dono há 141 h (home-rev279)", ditos[0])
        for outra in ("D97", "P3", "D80"):
            self.assertNotIn(outra, ditos[0])

    def test_avisa_a_partir_de_24_horas(self):
        self.pergunta("D1", horas=23.9)
        self.pergunta("D2", horas=24.1)
        self.rodada()
        self.assertEqual([len(self.ditos(d + " espera")) for d in ("D1", "D2")], [0, 1])

    def test_numero_reaproveitado_avisa_de_novo(self):
        self.pergunta("D90", horas=30)
        self.rodada()
        self.pergunta("D90", horas=26)
        self.rodada()
        self.assertEqual(len(self.ditos("D90 espera")), 2)

    def test_aviso_que_nao_chegou_sai_na_rodada_seguinte(self):
        self.pergunta()
        with self.sem_caixa():
            self.prazos.rodada("w1:p1")
        self.prazos.rodada("w1:p1")
        self.assertEqual(len(self.ditos("D90 espera")), 1)

    def sem_caixa(self):
        return mock.patch.object(self.crew, "tell_chief", side_effect=OSError("caixa fora"))

    def test_aviso_na_caixa_some_quando_a_resposta_chega_antes(self):
        self.pergunta()
        self.rodada()
        vigia = self.crew.module("crew_vigia")
        self.assertIn("D90", vigia.entregar(self.avisos()))
        self.pergunta(status="answered")
        self.assertNotIn("D90", vigia.entregar(self.avisos()))


class ParadoComRelatorio(PrazosCase):
    def parado(self, nome="t-cobertura", minutos=65 * 60, estado="idle", relatorio=True):
        meta = self.add_worker(nome, state=estado, at=utc_minutes_ago(minutos), branch="pi/" + nome)
        if relatorio:
            with open(meta["report"], "w", encoding="utf-8") as f:
                f.write("pronto")

    def gravar_prs(self, *lista):
        with open(self.crew.module("crew_prs").arquivo(), "w", encoding="utf-8") as f:
            json.dump(dict(prs={self.crew.read_meta("t-cobertura")["repo"]: list(lista)}), f)

    def test_caso_da_384_parado_ha_65_h_com_pr_aberta_avisa_uma_vez(self):
        self.parado()
        self.gravar_prs(dict(number=383, state="OPEN", branch="pi/outra"), dict(number=300, state="MERGED", branch="pi/t-cobertura"),
                        dict(number=384, state="OPEN", branch="pi/t-cobertura", estado="espera CI"))
        self.prazos.rodada("w1:p1")
        self.prazos.rodada("w1:p1")
        ditos = self.ditos("entregou o relatório")
        self.assertEqual(len(ditos), 1)
        self.assertIn("t-cobertura entregou o relatório e está parado há 65 h com a PR #384 aberta: leia", ditos[0])
        self.assertIn("`crew.py close t-cobertura`", ditos[0])

    def test_avisa_a_partir_de_6_horas_tambem_sem_pr(self):
        self.parado("t-quase", 5.9 * 60)
        self.parado("t-passou", 6.1 * 60)
        self.rodada()
        self.assertEqual(self.ditos("t-quase entregou"), [])
        self.assertIn("t-passou entregou o relatório e está parado há 6 h: leia", self.ditos("entregou o relatório")[0])

    def ler(self, caminho):
        with open(caminho, encoding="utf-8") as f:
            return f.read()

    def escrever(self, caminho, texto):
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(texto)

    def quebrados(self):
        meta = self.crew.read_meta("t-cobertura")
        ficha = os.path.join(self.state, "t-cobertura", "meta.json")
        prs, repo = self.crew.module("crew_prs").arquivo(), meta["repo"]
        sem = {"meta.json sem %s" % campo: (ficha, {k: v for k, v in meta.items() if k != campo}) for campo in ("report", "state_file", "branch")}
        return {"estado do worker como lista": (meta["state_file"], []), "estado do worker null": (meta["state_file"], None), **sem,
                "prs.json como lista": (prs, []), "prs null": (prs, dict(prs=None)), "repo null": (prs, dict(prs={repo: None})),
                "PR sem number": (prs, dict(prs={repo: [dict(state="OPEN", branch=meta["branch"])]}))}

    def rodada_estragada(self, caminho, conteudo):
        for resto in ("prazos.json", os.path.join("_chief", "chief.inbox")):
            with contextlib.suppress(FileNotFoundError):
                os.remove(os.path.join(self.state, resto))
        self.assertFalse(self.prazos.rodada("w1:p1"))
        certo = self.ler(caminho)
        self.escrever(caminho, json.dumps(conteudo))
        self.disco(7)
        erro = self.prazos.rodada("w1:p1")
        self.escrever(caminho, certo)
        self.assertRegex(erro, "^parados: (AttributeError|TypeError|KeyError)")
        self.assertFalse(self.prazos.rodada("w1:p1"))
        self.assertEqual(len(self.ditos("entregou o relatório")), 1)
        self.assertEqual(len(self.ditos("disco do VPS")), 1)
        os.remove(self.crew.module("crew_recursos").arquivo("vps"))

    def test_dado_estragado_nao_cala_os_outros_avisos_nem_repete_o_de_parado(self):
        self.parado()
        self.gravar_prs(dict(number=384, state="OPEN", branch="pi/t-cobertura"))
        for nome, (caminho, conteudo) in self.quebrados().items():
            with self.subTest(nome):
                self.rodada_estragada(caminho, conteudo)

    def test_o_erro_sai_como_erro_do_vigia(self):
        with mock.patch.object(self.prazos, "achar_parados", side_effect=KeyError("report")), contextlib.redirect_stdout(io.StringIO()) as saida:
            self.crew.module("crew_vigia").rodada("w1:p1")
        self.assertIn('"step": "prazos", "error": "parados: KeyError', saida.getvalue())

    def test_espera_justa_nao_avisa(self):
        self.parado("t-trabalha", estado="working")
        self.parado("t-sem-relatorio", relatorio=False)
        self.parado("t-pergunta-ao-dono")
        self.parado("t-pergunta-ao-chief")
        self.pergunta("D1", worker="t-pergunta-ao-dono", horas=1)
        self.pergunta("P1", worker="t-pergunta-ao-chief", horas=1)
        self.rodada()
        self.assertEqual(self.ditos("entregou o relatório"), [])

    def test_quem_voltou_a_trabalhar_e_parou_de_novo_avisa_de_novo(self):
        vistos = []
        for minutos, estado in ((400, "idle"), (0, "working"), (10, "idle"), (370, "idle")):
            self.parado(minutos=minutos, estado=estado)
            self.prazos.rodada("w1:p1")
            vistos.append(len(self.ditos("entregou o relatório")))
        self.assertEqual(vistos, [1, 1, 1, 2])

    def test_aviso_na_caixa_some_se_o_worker_voltou_antes(self):
        self.parado()
        self.rodada()
        vigia = self.crew.module("crew_vigia")
        self.assertIn("entregou o relatório", vigia.entregar(self.avisos()))
        self.parado(minutos=0, estado="working")
        self.assertNotIn("entregou o relatório", vigia.entregar(self.avisos()))


class FecharComPerguntaAberta(PrazosCase):
    def fechar(self, nome="t-job", merged=False):
        self.crew.snapshot = lambda meta, full: dict(merged=merged)
        self.crew.take_down = lambda meta, force: []
        return self.crew.cmd_close(types.SimpleNamespace(name=nome, force=True))

    def test_recusa_ate_com_force_e_o_worker_segue_aberto(self):
        self.add_worker()
        self.pergunta(horas=1)
        with self.assertRaises(self.crew.Fail) as caught:
            self.fechar()
        self.assertIn("pergunta ao dono sem resposta (D90)", caught.exception.error)
        self.assertIn("herdr pane close w4:p1", caught.exception.error)
        meta = self.crew.read_meta("t-job")
        self.assertNotIn("closed", meta)
        self.assertNotIn("closing", meta)

    def test_pergunta_respondida_ao_chief_ou_de_outro_nao_segura(self):
        self.add_worker()
        self.pergunta("D1", status="answered")
        self.pergunta("P2")
        self.pergunta("D3", worker="t-outro")
        self.pergunta("D4", worker="t-job-2")
        self.pergunta("D5", worker="t-jo")
        self.assertTrue(self.fechar()["ok"])

    def test_pr_mesclada_tambem_segura(self):
        self.add_worker()
        self.pergunta()
        with self.assertRaises(self.crew.Fail):
            self.fechar(merged=True)

    def test_vigia_nem_tenta_fechar_o_mesclado_que_espera_o_dono(self):
        vigia, fechados = self.crew.module("crew_vigia"), []
        vigia.mesclado_com_relatorio = lambda meta: True
        self.crew.module("crew_fecha_sozinho").fechar = lambda meta, porque: fechados.append(meta["name"])
        self.add_worker("t-job", state="idle")
        self.add_worker("t-livre", state="idle")
        self.pergunta()
        vigia.fechar_mesclados()
        self.assertEqual(fechados, ["t-livre"])


if __name__ == "__main__":
    import unittest

    unittest.main()
