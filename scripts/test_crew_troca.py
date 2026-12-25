import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from scripts.crew_pasta import pasta_temporaria, sem_o_time

ROOT = Path(__file__).resolve().parent.parent
HARNESS = """
const [raiz, cenario] = process.argv.slice(1);
const fs = await import("node:fs");
const { registerHooks } = await import("node:module");
registerHooks({ resolve: (nome, ctx, segue) => nome === "@earendil-works/pi-coding-agent"
  ? { url: "data:text/javascript,export const convertToLlm = (m) => m; export const serializeConversation = (m) => JSON.stringify(m);", shortCircuit: true }
  : segue(nome, ctx) });
const { entradas, falha, sessao, tokens, volta, ocupado, meio, ponte, corrida } = JSON.parse(fs.readFileSync(cenario, "utf8"));
const handlers = {};
const { default: extensao } = await import("file://" + raiz + "/.pi/extensions/crew-troca.ts");
extensao({ on: (nome, fn) => { handlers[nome] = fn; } });
const pedidos = [];
const ramo = [...entradas];
let compactou, fim, soltar, recente = false, volta_atual = 0;
const ctx = {
  cwd: raiz,
  isIdle: () => !(ocupado && volta_atual === 0),
  getContextUsage: () => { const agora = recente ? 28000 : tokens; recente = false; return { tokens: agora }; },
  sessionManager: { getSessionId: () => sessao, getBranch: () => ramo },
  modelRegistry: { find: (provedor, nome) => ({ provedor, nome }), complete: async (modelo, pedido) => {
    pedidos.push(pedido.messages[0].content[0].text);
    if (falha) throw new Error("caiu");
    const vez = corrida ? ` ${pedidos.length}` : "";
    if (vez === " 1") await new Promise((resolve) => { soltar = resolve; });
    return { stopReason: "stop", content: [{ type: "text", text: "### Frentes\\nnotas novas" + vez }], usage: {} };
  } },
  compact: () => { compactou = true; fim?.(); },
};
await handlers.session_start({}, ctx);
const saidas = [];
const avisadas = [];
if (ponte) globalThis[Symbol.for("claude-bridge:markRebuildHooks")] = new Set([(sessao) => avisadas.push(sessao)]);
if (corrida) {
  await handlers.agent_settled({}, ctx);
  const feito = await handlers.session_before_compact({ branchEntries: ramo, preparation: { tokensBefore: tokens } }, ctx);
  const entrada = { type: "compaction", id: "corrida", timestamp: new Date().toISOString(), ...feito.compaction };
  ramo.push(entrada);
  await handlers.session_compact({ reason: "threshold", compactionEntry: entrada, fromExtension: true }, ctx);
  soltar();
  await new Promise((resolve) => setTimeout(resolve, 50));
  recente = true;
}
for (let i = 0; i < meio; i++) {
  const feito = await handlers.turn_end({ outcome: "completed", entries: [] }, ctx);
  await new Promise((resolve) => setTimeout(resolve, 50));
  for (const entrada of feito?.entries ?? []) ramo.push({ id: "m" + i, timestamp: new Date().toISOString(), ...entrada });
  recente = Boolean(feito);
  saidas.push(feito?.entries[0] ?? null);
  ramo.push({ type: "message", id: "a" + i, message: { role: "assistant", content: [{ type: "text", text: "passo" }] } });
}
for (let i = 0; i < volta; i++) {
  compactou = false;
  volta_atual = i;
  const espera = new Promise((resolve) => { fim = resolve; setTimeout(resolve, 700); });
  await handlers.agent_settled({}, ctx);
  await espera;
  if (!compactou) { saidas.push(null); continue; }
  const feito = await handlers.session_before_compact({ branchEntries: ramo, preparation: { tokensBefore: tokens } }, ctx);
  const entrada = { type: "compaction", id: "c" + i, timestamp: new Date().toISOString(), ...feito?.compaction };
  ramo.push(entrada);
  await handlers.session_compact({ reason: "manual", compactionEntry: { summary: "", ...entrada }, fromExtension: Boolean(feito) }, ctx);
  recente = true;
  saidas.push(feito?.compaction ?? null);
}
console.log(JSON.stringify({ saidas, pedidos, avisadas, compactou: Boolean(compactou) }));
"""

CAIXA = """
const [raiz, caixa, fim] = process.argv.slice(1);
const fs = await import("node:fs");
const { default: extensao } = await import("file://" + raiz + "/.pi/extensions/crew-aviso.ts");
const handlers = {};
const enviadas = [];
extensao({ on: (nome, fn) => { handlers[nome] = fn; }, sendMessage: async (mensagem) => { enviadas.push(mensagem.content); } });
await handlers.session_start({}, { cwd: raiz, isIdle: () => false, sessionManager: { getSessionId: () => "chief" } });
await handlers.session_before_compact({});
fs.writeFileSync(caixa, "[mesa] o dono escreveu na página dele (m-1): no meio da troca\\n");
await new Promise((resolve) => setTimeout(resolve, 200));
const durante = enviadas.length;
await handlers[fim]({});
await new Promise((resolve) => setTimeout(resolve, 200));
await handlers.session_shutdown();
console.log(JSON.stringify({ durante, enviadas }));
"""


def usuario(ident, texto):
    return dict(type="message", id=ident, message=dict(role="user", content=[dict(type="text", text=texto)]))


def chief(ident, texto, comando=None):
    partes = [dict(type="text", text=texto)] + ([dict(type="toolCall", id="t" + ident, name="bash", arguments=dict(command=comando))] if comando else [])
    return dict(type="message", id=ident, message=dict(role="assistant", content=partes, stopReason="toolUse" if comando else "stop"))


def aviso(ident, texto):
    return dict(type="custom_message", id=ident, customType="time", content=texto, display=False)


ORDEM = "Nunca publique nada sem o meu sim.\nE pare o robô do sininho às 9h."
RESPOSTA = "Sim, os dois"
PERGUNTA = "Posso trocar a conversa aos 60 mil e ligar o piloto?"
DA_PAGINA = "[mesa] o dono escreveu na página dele (m-01057e002e): Quero o link público || Para ele ler a resposta no celular: python3 responder.py m-01057e002e 'uma frase'"
TOQUE = "[mesa] (r-4b35ca0145) o dono respondeu «Gastar até US$ 7?»: Sim\nsegunda linha dele || Ao repassar, para ele ver que andou: python3 situacao.py x"
ENCERROU = "[mesa] (3 notas) o dono ENCERROU na página «Postar»: a nota dois está errada"
NA_PAGINA = "python3 pagina/responder.py m-01057e002e 'Qual capa você prefere?' --opcao A"
PEDIDO_DO_VIGIA = "[time] aviso automático: relatório sem PR: home-x"


@unittest.skipUnless(shutil.which("node"), "node não está instalado")
class TrocaDeConversa(unittest.TestCase):
    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-troca-")
        self.pasta = Path(self.tmp, "state", "_chief")
        self.pasta.mkdir(parents=True)
        self.pagina = Path(self.tmp, "pagina")
        self.pagina.mkdir()
        self.env = {k: v for k, v in sem_o_time(os.environ).items() if k not in ("CREW_STATE_FILE", "TIME_STATE_FILE")}
        self.env.update(HERDR_ENV="1", HERDR_PANE_ID="w3:p3", CREW_STATE_DIR=str(self.pasta.parent))

    def crew(self, *args):
        feito = subprocess.run(["python3", str(ROOT / "scripts" / "crew.py"), "troca", *args], capture_output=True, text=True, env=self.env, timeout=60)
        return feito.stdout + feito.stderr

    def rodar(self, entradas, **opcoes):
        hora = opcoes.pop("hora", "2099-12-25T0%d:%02d:00.000Z")
        entradas = [dict(timestamp=hora % (i // 60, i % 60), **e) if "timestamp" not in e else e for i, e in enumerate(entradas)]
        cenario = Path(self.tmp, "cenario.json")
        cenario.write_text(json.dumps(dict(dict(entradas=entradas, sessao="chief", tokens=61000, volta=1, falha=False, ocupado=False), **opcoes)))
        feito = subprocess.run(["node", "--input-type=module", "-e", HARNESS, str(ROOT), str(cenario)], capture_output=True, text=True, env=self.env, timeout=60)
        self.assertEqual(feito.returncode, 0, feito.stderr)
        return json.loads(feito.stdout.strip().splitlines()[-1])

    def ligar(self):
        self.assertIn("60000", self.crew("ligar", "--pagina", str(self.pagina)))

    def conversa(self, recheio=40):
        enche = [chief("e%d" % i, "trabalho %d " % i + "x" * 900) for i in range(recheio)]
        return [chief("a1", PERGUNTA), usuario("u1", RESPOSTA), usuario("u2", ORDEM), aviso("m1", DA_PAGINA + "\n" + PEDIDO_DO_VIGIA + "\n" + TOQUE), aviso("m2", ENCERROU),
                chief("a2", "", NA_PAGINA), *enche]

    def confere(self, estado):
        for fala in (ORDEM, RESPOSTA, PERGUNTA, "Quero o link público", "«Gastar até US$ 7?»: Sim\nsegunda linha dele", "a nota dois está errada", "Qual capa você prefere?"):
            self.assertIn(fala, estado)

    def test_nenhuma_fala_do_dono_se_perde(self):
        self.ligar()
        troca, = self.rodar(self.conversa())["saidas"]
        self.confere(troca["summary"])
        self.assertIn("notas novas", troca["summary"])
        self.assertIn("Agentes abertos (0): nenhum", troca["summary"])
        self.assertNotIn("Para ele ler a resposta no celular", troca["summary"])
        self.assertEqual((self.pasta / "chief.estado.md").read_text(), troca["summary"])
        self.assertNotIn(troca["firstKeptEntryId"], ("a1", "u1", "u2", "m1"))

    def test_pedido_do_superior_sobrevive_na_conversa_e_nos_arquivos_da_frente(self):
        self.ligar()
        os.replace(self.pasta / "chief.troca.json", self.pasta / "chief-pm.troca.json")
        self.env["CREW_CHEFE"] = "chief-pm"
        pedido = "[superior] R1, pedido do dono (m-1): Troca o botão || Pronto quando: no ar"
        troca, = self.rodar([aviso("s1", pedido), *self.conversa()], sessao="chief-pm")["saidas"]
        self.assertIn("R1, pedido do dono (m-1): Troca o botão", troca["summary"])
        self.assertEqual((self.pasta / "chief-pm.estado.md").read_text(), troca["summary"])
        self.assertEqual(sorted(p.name for p in self.pasta.glob("chief.*")), [])

    def test_continuam_depois_de_muitas_trocas(self):
        self.ligar()
        saidas = self.rodar(self.conversa(), volta=9)["saidas"]
        self.assertEqual(len([s for s in saidas if s]), 5)
        self.confere(saidas[-1]["summary"])

    def test_continuam_quando_as_notas_falham(self):
        self.ligar()
        dados = self.rodar(self.conversa(), falha=True)
        self.confere(dados["saidas"][0]["summary"])
        self.assertIn("Trecho sem resumo", dados["saidas"][0]["summary"])
        self.assertIn("caiu", (self.pasta / "chief.trocas.jsonl").read_text())

    def test_fala_que_nao_cabe_fica_apontada_e_inteira_no_arquivo(self):
        self.ligar()
        muitas = [usuario("u%d" % i, "pedido %d " % i + "y" * 900) for i in range(200)]
        estado = self.rodar(muitas + self.conversa())["saidas"][0]["summary"]
        self.confere(estado)
        self.assertLess(len(estado), 60000)
        self.assertIn("mais antigas", estado)
        guardadas = [json.loads(linha) for linha in (self.pasta / "chief.falas.jsonl").read_text().splitlines() if linha]
        self.assertEqual(len([f for f in guardadas if f["tipo"] == "dono"]), 205)
        self.assertIn("y" * 900, self.crew("ver", "u7:d0"))

    def test_so_sai_o_que_foi_fechado(self):
        self.ligar()
        self.rodar(self.conversa())
        self.crew("fechar", "u2:d0", "regra gravada")
        Path(self.pagina, "pedidos.jsonl").write_text(json.dumps(dict(id="m-01057e002e", tipo="estado", estado="feito")) + "\n")
        estado = self.rodar(self.conversa())["saidas"][0]["summary"]
        self.assertNotIn("Nunca publique", estado)
        self.assertNotIn("Quero o link público", estado)
        self.assertIn(RESPOSTA, estado)
        self.assertIn("a nota dois está errada", estado)

    def abertas(self, entradas, *estados):
        self.ligar()
        Path(self.pagina, "pedidos.jsonl").write_text("".join(json.dumps(dict(id=i, tipo="estado", estado="feito", hora=hora)) + "\n" for i, hora in estados))
        estado = self.rodar(entradas)["saidas"][0]["summary"]
        return estado.split("## Falas do dono")[1].split("## Últimas perguntas")[0]

    def test_pedido_novo_com_o_texto_de_um_ja_feito_continua_aberto(self):
        ditos = {"t-v1": dict(texto="Sim, pode"), "t-v2": dict(texto="Sim, pode")}
        Path(self.pagina, "terminal.json").write_text(json.dumps(dict(ditos=ditos)))
        duas = [usuario("v1", "Sim, pode"), chief("p", "Posso apagar a capa?"), usuario("v2", "Sim, pode")]
        for feita, aberta in (("v1", "v2"), ("v2", "v1")):
            abertas = self.abertas(duas, ("t-" + feita, "2100-01-01T00:00:00-03:00"))
            self.assertIn("[%s:d0]" % aberta, abertas)
            self.assertNotIn("[%s:d0]" % feita, abertas)

    def test_citar_o_codigo_de_um_pedido_feito_nao_fecha_a_fala(self):
        feito = ("m-01", "2100-01-01T00:00:00-03:00")
        self.assertIn("refaça a capa", self.abertas([usuario("u1", "Sobre (m-01): agora refaça a capa em azul")], feito))
        self.assertIn("refaça a capa", self.abertas([aviso("m1", "[mesa] o dono escreveu na página dele (m-02): sobre (m-01), refaça a capa")], feito))
        self.assertIn("o dono encerrou", self.abertas([aviso("m2", "[mesa] o dono encerrou a revisão: sobre (m-01), refaça a capa")], feito))

    def test_segunda_resposta_ao_mesmo_codigo_so_fecha_com_feito_depois_dela(self):
        sim, nao = (aviso(i, "[mesa] (r-02) o dono respondeu «Troco a capa?»: " + t) for i, t in (("m1", "Sim"), ("m2", "Não, mudei de ideia")))
        abertas = self.abertas([sim, dict(sim, id="m3"), nao], ("r-02", "2099-12-24T21:01:30-03:00"))
        self.assertIn("mudei de ideia", abertas)
        self.assertNotIn(": Sim", abertas)
        self.assertIn("nenhuma", self.abertas([sim, nao], ("r-02", "2099-12-24T21:05:00-03:00")))

    def test_primeira_troca_guarda_o_pedido_velho_de_antes_do_ultimo_resumo(self):
        velho = dict(usuario("v1", "Compre o domínio novo"), timestamp="2020-01-01T00:00:00.000Z")
        resumo = dict(type="compaction", id="c", summary="resumo que esqueceu", firstKeptEntryId="a1", timestamp="2020-01-02T00:00:00.000Z")
        self.assertIn("Compre o domínio novo", self.abertas([velho, resumo, *self.conversa()]))

    def test_a_segunda_troca_guarda_a_fala_que_veio_depois_da_primeira(self):
        self.abertas(self.conversa())
        self.assertIn("Agora apague a capa velha", self.abertas([*self.conversa(), usuario("u9", "Agora apague a capa velha")]))

    def test_notas_pedidas_antes_de_uma_troca_nao_valem_depois_dela(self):
        self.ligar()
        dados = self.rodar(self.conversa(), corrida=True, ocupado=True, ponte=True, meio=1, volta=0)
        self.assertEqual(dados["saidas"], [None])
        self.assertIn("notas novas 2", (self.pasta / "chief.notas.md").read_text())

    def test_resumo_antigo_entra_nas_notas_e_fica_guardado(self):
        self.ligar()
        antiga = dict(type="compaction", id="c", summary="RESUMO ANTIGO: limite de R$ 77", firstKeptEntryId="a1")
        dados = self.rodar([antiga, *self.conversa()])
        self.assertIn("limite de R$ 77", dados["pedidos"][0])
        self.assertIn("limite de R$ 77", (self.pasta / "chief.resumo-antigo.md").read_text())

    def test_nao_troca_quando_nao_deve(self):
        self.assertEqual(self.rodar(self.conversa())["saidas"], [None])
        self.ligar()
        self.assertEqual(self.rodar(self.conversa(), tokens=59000)["saidas"], [None])
        self.assertEqual(self.rodar(self.conversa(), sessao="outra")["saidas"], [None])
        self.assertEqual(self.rodar(self.conversa(), ocupado=True)["saidas"], [None])

    def test_troca_na_volta_seguinte_se_o_chief_estava_ocupado(self):
        self.ligar()
        dados = self.rodar(self.conversa(), ocupado=True, volta=2)
        self.assertIsNone(dados["saidas"][0])
        self.confere(dados["saidas"][1]["summary"])
        self.assertEqual(len(dados["pedidos"]), 1)

    def test_troca_no_meio_da_volta_sem_parar_o_chief(self):
        self.ligar()
        dados = self.rodar(self.conversa(), ocupado=True, volta=0, meio=3, ponte=True)
        self.assertEqual([bool(saida) for saida in dados["saidas"]], [False, True, False])
        self.assertEqual(dados["saidas"][1]["type"], "compaction")
        self.confere(dados["saidas"][1]["summary"])
        self.assertEqual((dados["avisadas"], dados["compactou"], len(dados["pedidos"])), (["chief"], False, 1))
        medidas = [json.loads(linha) for linha in (self.pasta / "chief.trocas.jsonl").read_text().splitlines()]
        self.assertEqual([m["tipo"] for m in medidas], ["notas", "troca", "depois"])

    def test_sem_a_ponte_nao_mexe_na_conversa_no_meio_da_volta(self):
        self.ligar()
        self.assertEqual(self.rodar(self.conversa(), ocupado=True, volta=0, meio=3)["saidas"], [None] * 3)

    def test_desligar_volta_ao_de_antes(self):
        self.ligar()
        self.rodar(self.conversa())
        self.crew("desligar")
        self.assertEqual(self.rodar(self.conversa())["saidas"], [None])
        self.assertFalse((self.pasta / "chief.notas.md").exists())

    def test_limite_baixo_demais_e_recusado(self):
        self.assertIn("trocaria a cada resposta", self.crew("ligar", "20000"))

    def test_fala_no_meio_da_troca_so_espera_se_a_troca_esta_ligada(self):
        for fim, ligada in (("session_compact", False), ("session_compact", True), ("session_compact_failed", True)):
            self.ligar() if ligada else self.crew("desligar")
            feito = subprocess.run(["node", "--input-type=module", "-e", CAIXA, str(ROOT), str(self.pasta / "chief.inbox"), fim], capture_output=True, text=True,
                                   env=dict(self.env, CREW_AVISO_MS="20"), timeout=60)
            self.assertEqual(feito.returncode, 0, feito.stderr)
            dados = json.loads(feito.stdout)
            self.assertEqual(dados["durante"], 0 if ligada else 1)
            self.assertEqual(dados["enviadas"], ["[mesa] o dono escreveu na página dele (m-1): no meio da troca"])
