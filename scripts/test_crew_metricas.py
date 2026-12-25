import contextlib
import datetime
import io
import json
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, SCRIPTS)
import crew_medida
import crew_sessao
import test_crew_remote as remoto

from scripts.crew_pasta import pasta_temporaria
from scripts.test_crew import CrewCase

CORPO = """## Summary

Mede os workers.

**Atenção:** media

**Categoria:** Recurso

Closes https://github.com/vinicius928e8r84/home-repo/issues/40

<!--
1. Atenção: uma linha "Atenção: BAIXA", "Atenção: MÉDIA" ou "Atenção: ALTA".
Categoria: limpeza
-->

```
Categoria: freio
```
"""


AGORA = datetime.datetime.now(datetime.timezone.utc)


def utc(minutos_atras):
    quando = AGORA - datetime.timedelta(minutes=minutos_atras)
    return quando.strftime("%Y-%m-%dT%H:%M:%S.000Z")


def linha(tipo, minutos_atras, **campos):
    return json.dumps(dict(type=tipo, timestamp=utc(minutos_atras), **campos), separators=(",", ":"))


def pedido(minutos_atras):
    return linha("message", minutos_atras, message=dict(role="user", content=[dict(type="text", text="[chief] siga")]))


def resposta(minutos_atras, tokens):
    entrada, saida, lido, escrito = tokens
    uso = dict(input=entrada, output=saida, cacheRead=lido, cacheWrite=escrito, totalTokens=sum(tokens), cost=dict(input=1.5, output=2.5, total=4.0))
    return linha("message", minutos_atras, message=dict(role="assistant", stopReason="toolUse", usage=uso))


def ferramenta(minutos_atras):
    return linha("message", minutos_atras, message=dict(role="toolResult", content=[dict(type="text", text='"role":"user" no texto')]))


def compactacao(minutos_atras, antes):
    return linha("compaction", minutos_atras, tokensBefore=antes, summary="resumo")


PRIMEIRA = [linha("session", 100, version=3, id="t-job"), pedido(100), resposta(99, (2, 100, 1000, 500)), ferramenta(96),
            compactacao(95, 151000), resposta(90, (3, 200, 2000, 0)), pedido(60), resposta(55, (1, 50, 3000, 100))]
SEGUNDA = [linha("session", 30, version=3, id="t-job"), linha("model_change", 30, modelId="x"), pedido(29),
           resposta(25, (4, 10, 4000, 0)), compactacao(24, 152000), ferramenta(20)]


def gravar(caminho, linhas):
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        f.write("\n".join(linhas) + "\nnão é json\n")


class MedirTest(unittest.TestCase):
    def setUp(self):
        self.pasta = pasta_temporaria(self, "crew-medida-")
        gravar(os.path.join(self.pasta, "1.jsonl"), PRIMEIRA)
        gravar(os.path.join(self.pasta, "2.jsonl"), SEGUNDA)

    def test_as_somas_batem_com_a_conta_a_mao(self):
        medida = crew_medida.medir([os.path.join(self.pasta, n) for n in ("1.jsonl", "2.jsonl")])
        self.assertEqual((medida["entrada"], medida["saida"]), (2 + 3 + 1 + 4, 100 + 200 + 50 + 10))
        self.assertEqual((medida["cache_lido"], medida["cache_escrito"]), (1000 + 2000 + 3000 + 4000, 500 + 0 + 100 + 0))
        self.assertEqual(medida["turnos"], 3)
        self.assertEqual(medida["minutos"], 10 + 5 + 9)
        self.assertEqual(medida["compactacoes"], [dict(em=utc(95), tokensBefore=151000), dict(em=utc(24), tokensBefore=152000)])
        self.assertEqual((medida["inicio"], medida["fim"]), (utc(100), utc(20)))
        self.assertNotIn("cost", json.dumps(medida))

    def test_sem_arquivo_nada_soma(self):
        medida = crew_medida.medir([os.path.join(self.pasta, "nao-existe.jsonl")])
        self.assertEqual((medida["turnos"], medida["minutos"], medida["entrada"], medida["compactacoes"]), (0, 0, 0, []))


class Base(CrewCase):
    def setUp(self):
        super().setUp()
        self.pi = os.path.join(self.tmp, "pi")
        os.environ["PI_CODING_AGENT_DIR"] = self.pi
        self.metricas = self.crew.module("crew_metricas")
        self.prs = {}
        self.metricas.prs_da_branch = lambda meta: self.prs.get(meta["branch"], [])

    def sessao(self, meta, *arquivos):
        pasta = os.path.join(self.pi, "sessions", crew_sessao.pasta_da_sessao(meta["worktree"]))
        for numero, linhas in enumerate(arquivos, 1):
            gravar(os.path.join(pasta, "%d.jsonl" % numero), linhas)

    def worker(self, nome, **campos):
        padrao = dict(pane="w4:p%s" % nome, branch="pi/" + nome, task=nome, worktree=os.path.join(self.home, "worktrees", "Test-" + nome).replace("\\", "/"),
                      started=(datetime.datetime.now().astimezone() - datetime.timedelta(hours=2)).isoformat(timespec="seconds"))
        return self.add_worker(name=nome, **dict(padrao, **campos))

    def gravadas(self):
        caminho = os.path.join(self.state, "metricas.jsonl")
        if not os.path.exists(caminho):
            return []
        with open(caminho, encoding="utf-8") as f:
            return [json.loads(x) for x in f.read().splitlines()]

    def close(self, nome):
        with contextlib.redirect_stdout(io.StringIO()):
            return self.crew.cmd_close(types.SimpleNamespace(name=nome, force=True))

    def metricas_cmd(self, **opcoes):
        a = types.SimpleNamespace(**dict(dict(por=None, desde=None, abertos=False, recolher=False, chief=False), **opcoes))
        resultado = self.metricas.comando(a)
        return resultado, resultado if isinstance(resultado, str) else ""


class CloseTest(Base):
    def test_o_close_grava_a_linha_com_tokens_compactacoes_e_a_categoria_da_pr(self):
        meta = self.worker("a")
        self.sessao(meta, PRIMEIRA, SEGUNDA)
        self.prs["pi/a"] = [dict(number=7, state="CLOSED", body="Categoria: limpeza"), dict(number=9, state="MERGED", body=CORPO)]
        resultado = self.close("a")
        self.assertTrue(resultado["ok"])
        [gravada] = self.gravadas()
        fechado = self.crew.read_meta("a")
        esperado = dict(worker="a", repo="Test", tarefa="a", tipo="implement", modelo="x/y", esforco="high", aberto=meta["started"],
                        fechado=fechado["closed"], inicio=utc(100), fim=utc(20), minutos=24, turnos=3, entrada=10, saida=360,
                        cache_lido=10000, cache_escrito=600, pr=9, categoria="recurso", atencao="MÉDIA", mesclada=True)
        self.assertEqual({k: gravada[k] for k in esperado}, esperado)
        self.assertEqual([c["tokensBefore"] for c in gravada["compactacoes"]], [151000, 152000])
        self.assertFalse([k for k in gravada if "cost" in k or "custo" in k])

    def test_sem_pr_a_linha_diz_se_a_branch_entrou(self):
        self.sessao(self.worker("b"), PRIMEIRA)
        self.close("b")
        [gravada] = self.gravadas()
        self.assertEqual((gravada["pr"], gravada["categoria"], gravada["atencao"], gravada["mesclada"]), (None, None, None, False))

    def test_o_close_nao_falha_quando_o_github_nao_responde(self):
        self.sessao(self.worker("c"), PRIMEIRA)

        def fora_do_ar(meta):
            raise self.crew.Fail("gh", "sem rede")

        self.metricas.prs_da_branch = fora_do_ar
        resultado = self.close("c")
        self.assertTrue(resultado["ok"])
        self.assertIn("métricas: PR sem leitura: sem rede", resultado["notes"])
        self.assertEqual(self.gravadas()[0]["turnos"], 2)

    def test_sem_sessao_no_disco_o_close_avisa_e_nao_grava(self):
        self.worker("d")
        resultado = self.close("d")
        self.assertTrue(resultado["ok"])
        self.assertTrue(any("sessão do Pi não está no disco" in n for n in resultado["notes"]), resultado["notes"])
        self.assertEqual(self.gravadas(), [])


class RecolherTest(Base):
    def test_grava_so_os_fechados_sem_linha_e_com_sessao(self):
        for nome in ("a", "b", "c", "d"):
            self.worker(nome)
        for nome in ("a", "b", "c"):
            self.sessao(self.crew.read_meta(nome), PRIMEIRA)
        self.close("a")
        for nome in ("b", "d"):
            meta = self.crew.read_meta(nome)
            meta["closed"] = meta["started"]
            self.crew.write_meta(meta)
        resultado, _ = self.metricas_cmd(recolher=True)
        self.assertEqual((resultado["gravados"], resultado["sem_sessao"]), (["b"], ["d"]))
        self.assertEqual([g["worker"] for g in self.gravadas()], ["a", "b"])
        self.assertEqual(self.metricas_cmd(recolher=True)[0]["gravados"], [])


class TabelaTest(Base):
    def escrever(self, *linhas):
        os.makedirs(self.state, exist_ok=True)
        with open(os.path.join(self.state, "metricas.jsonl"), "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(x) + "\n" for x in linhas))

    def linha(self, worker, categoria, aberto, numeros):
        minutos, entrada, compactacoes = numeros
        return dict(worker=worker, repo="Test", tarefa=worker, tipo="implement", modelo="x/y", categoria=categoria, aberto=aberto,
                    fechado=aberto, minutos=minutos, turnos=1, entrada=entrada, saida=1, cache_lido=0, cache_escrito=0,
                    compactacoes=[dict(em=aberto, tokensBefore=1)] * compactacoes)

    def test_por_categoria_soma_e_fecha_com_o_total(self):
        self.escrever(self.linha("a", "recurso", "2026-12-01T10:00:00-03:00", (10, 100, 2)), self.linha("b", "recurso", "2026-12-02T10:00:00-03:00", (5, 50, 0)),
                      self.linha("c", None, "2026-12-03T10:00:00-03:00", (1, 7, 0)))
        _, texto = self.metricas_cmd(por="categoria")
        tabela = [x.split() for x in texto.splitlines()]
        self.assertEqual(tabela[0][:4], ["categoria", "workers", "minutos", "turnos"])
        self.assertEqual(tabela[1], ["recurso", "2", "15", "2", "150", "2", "0", "0", "2"])
        self.assertEqual(tabela[2], ["sem", "categoria", "1", "1", "1", "7", "1", "0", "0", "0"])
        self.assertEqual(tabela[3], ["total", "3", "16", "3", "157", "3", "0", "0", "2"])
        _, texto = self.metricas_cmd(desde="2026-12-02")
        self.assertEqual(texto.splitlines()[-1].split(), ["total", "2", "6", "2", "57", "2", "0", "0", "0"])

    def test_o_comando_imprime_a_tabela(self):
        self.escrever(self.linha("a", "recurso", "2026-12-01T10:00:00-03:00", (10, 100, 2)))
        crew_py = os.path.join(SCRIPTS, "crew.py")
        saida = subprocess.run([sys.executable, "-I", crew_py, "metricas", "--por", "repo"], env=dict(os.environ), capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(saida.returncode, 0, saida.stderr)
        self.assertEqual([x.split()[:3] for x in saida.stdout.splitlines()], [["repo", "workers", "minutos"], ["Test", "1", "10"], ["total", "1", "10"]])

    def test_abertos_entram_medidos_agora_sem_gravar(self):
        self.sessao(self.worker("e"), PRIMEIRA)
        _, texto = self.metricas_cmd(abertos=True)
        self.assertIn("e (aberto)", texto)
        self.assertEqual(self.gravadas(), [])
        _, texto = self.metricas_cmd()
        self.assertIn("nenhuma métrica", texto)


class ChiefTest(Base):
    def test_numeros_do_chief_por_dia_e_buracos_acima_de_20_minutos(self):
        os.environ["CREW_CHIEF_CWD"] = os.path.join(self.home, "chief")
        self.addCleanup(os.environ.pop, "CREW_CHIEF_CWD")
        dia = lambda d, h, m: "2026-12-%02dT%02d:%02d:00.000Z" % (d, h, m)
        msg = lambda d, h, m, papel, **c: json.dumps(dict(type="message", timestamp=dia(d, h, m), message=dict(role=papel, content="segredo", **c)))
        uso = dict(usage=dict(input=1, output=10, cacheRead=100, cacheWrite=5))
        pasta = os.path.join(self.pi, "sessions", crew_sessao.pasta_da_sessao(os.environ["CREW_CHIEF_CWD"]))
        gravar(os.path.join(pasta, "a.jsonl"), [msg(1, 10, 0, "user"), msg(1, 10, 5, "assistant", **uso), msg(1, 10, 25, "user"),
                                                msg(1, 10, 45, "assistant", **uso), msg(1, 11, 5, "user"), msg(2, 9, 0, "user")])
        _, texto = self.metricas_cmd(chief=True)
        linhas = [x.split() for x in texto.splitlines()]
        self.assertEqual(linhas[1], ["2026-12-01", "3", "2", "20", "200", "10", "1"])
        self.assertEqual(linhas[2], ["2026-12-02", "1", "0", "0", "0", "0", "0"])
        self.assertNotIn("segredo", texto)


    def sessao_do_chief(self, linhas):
        os.environ["CREW_CHIEF_CWD"] = os.path.join(self.home, "chief")
        self.addCleanup(os.environ.pop, "CREW_CHIEF_CWD")
        gravar(os.path.join(self.pi, "sessions", crew_sessao.pasta_da_sessao(os.environ["CREW_CHIEF_CWD"]), "a.jsonl"), linhas)

    def test_valor_de_uso_nao_numerico_conta_zero_e_nao_aparece_no_erro(self):
        with mock.patch.object(sys.modules[__name__], "AGORA", datetime.datetime(2026, 12, 1, 12, tzinfo=datetime.timezone.utc)):
            ruim = linha("message", 5, message=dict(role="assistant", usage=dict(input="SEGREDO", output=True, cacheRead=None, cacheWrite=7)))
            self.sessao_do_chief([pedido(10), ruim, resposta(1, (1, 2, 3, 4))])
        _, texto = self.metricas_cmd(chief=True)
        self.assertEqual(texto.splitlines()[1].split()[1:6], ["1", "1", "2", "3", "11"])
        self.assertNotIn("SEGREDO", texto)

    def test_le_linha_a_linha_sem_guardar_a_mensagem(self):
        self.sessao_do_chief([pedido(10), resposta(5, (1, 2, 3, 4))])
        (_, _, guardado), = list(self.metricas.turnos_do_arquivo(os.path.join(self.pi, "sessions", crew_sessao.pasta_da_sessao(os.environ["CREW_CHIEF_CWD"]), "a.jsonl")))[1:]
        self.assertEqual(guardado, dict(entrada=1, saida=2, cache_lido=3, cache_escrito=4))
        self.assertNotIn("message", json.dumps(guardado))
        self.assertIn("dia (UTC)", self.metricas_cmd(chief=True)[1])


class HostTest(Base):
    def test_worker_da_vps_e_medido_la_e_a_linha_chega_aqui(self):
        vps = os.path.join(self.tmp, "vps", "home")
        trabalho = vps + "/worktrees/Test-v"
        gravar(os.path.join(vps, ".local", "share", "crew", "pi-agent", "sessions", crew_sessao.pasta_da_sessao(trabalho), "1.jsonl"), PRIMEIRA)
        with open(os.path.join(self.tmp, "fake_ssh.py"), "w", encoding="utf-8") as f:
            f.write(remoto.FAKE_SSH)
        os.environ.update(FAKE_VPS_HOME=vps, CREW_SSH=json.dumps([sys.executable, "-I", os.path.join(self.tmp, "fake_ssh.py")]))
        meta = self.worker("v", host="vps", worktree=trabalho)
        medida = self.metricas.medida(meta)
        self.assertEqual((medida["turnos"], medida["entrada"], medida["cache_lido"]), (2, 6, 6000))
        self.assertIsNone(self.metricas.medida(dict(meta, worktree=vps + "/worktrees/outro")))


class FechaNoHostTest(unittest.TestCase):
    setUp = remoto.RemoteCrewTest.setUp
    crew = remoto.RemoteCrewTest.crew
    spawn = remoto.RemoteCrewTest.spawn

    def test_o_close_de_um_worker_de_outro_host_grava_a_linha_no_estado_do_chief(self):
        self.spawn()
        pasta = self.vps + "/.local/share/crew/pi-agent/sessions/--" + (self.vps + "/worktrees/home-repo-toy").lstrip("/").replace("/", "-").replace(":", "-") + "--"
        os.makedirs(pasta)
        uso = dict(input=3, output=40, cacheRead=500, cacheWrite=60)
        agora = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(minutes=1)
        em = [(agora + datetime.timedelta(minutes=m)).strftime("%Y-%m-%dT%H:%M:%S.000Z") for m in (0, 4, 5)]
        sessao = [dict(type="message", timestamp=em[0], message=dict(role="user")),
                  dict(type="message", timestamp=em[1], message=dict(role="assistant", usage=uso)),
                  dict(type="compaction", timestamp=em[2], tokensBefore=150000)]
        with open(pasta + "/1.jsonl", "w", encoding="utf-8") as f:
            f.write("".join(json.dumps(x) + "\n" for x in sessao))
        os.makedirs(self.tmp + "/bin")
        with open(self.tmp + "/bin/gh", "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\necho '[]'\n")
        os.chmod(self.tmp + "/bin/gh", 0o755)
        self.env["PATH"] = self.tmp + "/bin" + os.pathsep + self.env["PATH"]
        closed, _ = self.crew("close", "home-toy", "--force")
        self.assertTrue(closed["ok"], closed)
        self.assertEqual(closed.get("notes"), [], closed)
        with open(self.state + "/metricas.jsonl", encoding="utf-8") as f:
            [linha] = [json.loads(x) for x in f.read().splitlines()]
        self.assertEqual((linha["worker"], linha["turnos"], linha["minutos"], linha["entrada"], linha["saida"]), ("home-toy", 1, 5, 3, 40))
        self.assertEqual((linha["cache_lido"], linha["cache_escrito"], linha["compactacoes"]), (500, 60, [dict(em=em[2], tokensBefore=150000)]))


if __name__ == "__main__":
    unittest.main()
