import json
import os
import shutil
import subprocess
import unittest
from pathlib import Path

from scripts.crew_pasta import pasta_temporaria, sem_o_time

ROOT = Path(__file__).resolve().parent.parent
PANE = "w3:p3"
HARNESS = """
const [file, inbox, lines, throwing, timeout, folder, session, volta] = process.argv.slice(1);
const fs = await import("node:fs");
const scenario = process.argv[11];
let first = true;
if (scenario === "read") {
  const read = fs.readFileSync;
  fs.default.readFileSync = (path, ...args) => {
    if (path === inbox && first) { first = false; throw new Error("EACCES"); }
    return read(path, ...args);
  };
}
if (scenario === "crash") {
  const child = await import("node:child_process");
  const run = child.execFile;
  child.default.execFile = (file, args, opts) => run(file, args, opts, (error, output) => {
    if (error) throw error;
    console.log(JSON.stringify({ output }));
    process.exit(0);
  });
}
(await import("node:module")).syncBuiltinESMExports();
const handlers = {};
const sent = [];
const users = [];
const pi = {
  on: (name, fn) => { handlers[name] = fn; },
  sendMessage: async (message, options) => {
    if (throwing === "1" || (scenario === "retry" && first)) { first = false; throw new Error("busy"); }
    sent.push([message, options]);
  },
  sendUserMessage: async (text, options) => { users.push([text, options]); },
};
const { default: extension } = await import(new URL("file:///" + file.replace(/\\\\/g, "/")).href);
extension(pi);
const deadline = setTimeout(() => { throw new Error("tempo de entrega esgotado"); }, Number(timeout));
const interval = globalThis.setInterval;
let nextPass = async () => {};
globalThis.setInterval = (poll, ms) => {
  let active = null;
  let notify;
  nextPass = async () => {
    if (active) await active;
    await new Promise(resolve => { notify = resolve; });
  };
  return interval(() => {
    if (active) return;
    const done = notify;
    notify = undefined;
    active = Promise.resolve(poll()).finally(() => {
      active = null;
      done?.();
    });
  }, ms);
};
const [answered, failCheck] = process.argv.slice(9);
let idle = !answered;
if (failCheck) process.env.PATH = "";
await handlers.session_start?.({}, { cwd: folder, isIdle: () => idle, sessionManager: { getSessionId: () => session } });
fs.mkdirSync(inbox.replace(/[^\\\\/]+$/, ""), { recursive: true });
fs.writeFileSync(inbox, JSON.parse(lines).join("\\n") + "\\n");
if (volta) fs.writeFileSync(inbox.replace(/inbox$/, "volta"), volta + "\\n");
if (!idle) {
  await nextPass();
  if (answered < 0 && !sent.length) await nextPass();
  if (sent.length !== Number(answered < 0)) throw new Error("entrega durante a corrida");
  fs.writeFileSync(process.env.CREW_STATE_DIR + "/decisions.jsonl", Array.from({length: Number(answered)},
    (_, i) => JSON.stringify({id: "P" + i, status: "answered"})).join("\\n"));
  idle = true;
}
await nextPass();
clearTimeout(deadline);
await handlers.session_shutdown?.();
const left = fs.existsSync(inbox) ? fs.readFileSync(inbox, "utf8") : null;
console.log(JSON.stringify({ sent, users, left }));
"""


@unittest.skipUnless(shutil.which("node"), "node não está instalado")
class ExtensaoDeAviso(unittest.TestCase):
    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-aviso-")
        self.inbox = os.path.join(self.tmp, "state", "_chief", "chief.inbox")

    def entregar(self, extensao, linhas, falha=False, **opcoes):
        worker, conversa, volta = opcoes.get("worker", False), opcoes.get("conversa", "chief"), opcoes.get("volta", "")
        self.inbox = os.path.join(self.tmp, "state", "_chief", opcoes.get("caixa", "chief.inbox"))
        env = {k: v for k, v in sem_o_time(os.environ).items() if k not in ("CREW_STATE_FILE", "HERDR_ENV", "HERDR_PANE_ID")}
        env.update(HERDR_ENV="1", HERDR_PANE_ID=opcoes.get("painel", PANE), CREW_STATE_DIR=os.path.join(self.tmp, "state"), CREW_AVISO_MS="30")
        if worker:
            env["CREW_STATE_FILE"] = os.path.join(self.tmp, "state.json")
        arquivo = str(ROOT / ".pi" / "extensions" / extensao)
        args = [arquivo, self.inbox, json.dumps(linhas), "1" if falha else "0", "20000", str(ROOT), conversa, volta]
        args.extend([str(opcoes.get("respondidas", "")), opcoes.get("sem_python", ""), opcoes.get("cenario", "")])
        feito = subprocess.run(["node", "--input-type=module", "-e", HARNESS, *args], capture_output=True, text=True, env=env,
                               encoding="utf-8", timeout=60, cwd=self.tmp)
        self.assertEqual(feito.returncode, 0, feito.stderr)
        return json.loads(feito.stdout.strip().splitlines()[-1])

    def lote(self, n, **args):
        itens = [dict(kind="question_for_chief", pedido=["P", str(i)], worker="w", texto="P%d" % i) for i in range(5)]
        if n < 0:
            itens.append(dict(kind="gone", worker="w", texto="fechou"))
        linha = "[time] aviso automático: " + json.dumps(itens)
        saida = self.entregar("crew-aviso.ts", [linha], respondidas=n, **args)
        self.assertIsNone(saida["left"])
        return [m["content"] for m, _ in saida["sent"]]

    def test_mesa_fura_a_fila(self):
        dados = self.entregar("crew-aviso.ts", ["comum", "[mesa] dono"], respondidas=-1)
        self.assertEqual([m["content"] for m, _ in dados["sent"]], ["[mesa] dono", "comum"])

    def test_queda_na_conferencia(self):
        linha = '[time] aviso automático: [{"worker":"w","kind":"handoff","texto":"antigo"}]'
        interrompido = self.entregar("crew-aviso.ts", [linha], volta="voltei", cenario="crash")
        self.assertIn("antigo", interrompido["output"])
        self.assertTrue(Path(self.inbox + ".taken").exists())
        dados = self.entregar("crew-aviso.ts", ["novo"])
        mensagem, = dados["sent"]
        for parte in ("voltei", "antigo", "novo"):
            self.assertIn(parte, mensagem[0]["content"])
        self.assertFalse(list(Path(self.inbox).parent.glob("*.taken")))

    def test_urgente_reenviado_durante_a_corrida(self):
        self.assertEqual(self.lote(-1, cenario="retry")[0], "[time] aviso automático: fechou")

    def test_erro_transitorio_de_leitura(self):
        self.assertEqual(self.lote(-1, cenario="read")[0], "[time] aviso automático: fechou")

    def test_tres_resolvidas(self):
        self.assertEqual(self.lote(3), ["[time] aviso automático: P3\n[time] aviso automático: P4"])

    def test_todas_resolvidas(self):
        self.assertEqual(self.lote(5), [])

    def test_falha_entrega_tudo(self):
        self.assertEqual(self.lote(5, sem_python="1"), ["\n".join("[time] aviso automático: P%d" % i for i in range(5))])

    def test_urgente_nao_arrasta_os_outros(self):
        urgente, resto = self.lote(-1)
        self.assertEqual(urgente, "[time] aviso automático: fechou")
        self.assertIn("P4", resto)

    def test_avisos_viram_uma_mensagem_invisivel_que_acorda(self):
        saida = self.entregar("crew-aviso.ts", ["[crew] erro: a", "[crew] parado: b"])
        self.assertEqual(len(saida["sent"]), 1)
        mensagem, opcoes = saida["sent"][0]
        self.assertEqual(mensagem, dict(customType="time", display=False, content="[crew] erro: a\n[crew] parado: b"))
        self.assertEqual(opcoes, dict(deliverAs="followUp", triggerTurn=True))
        self.assertEqual(saida["users"], [])
        self.assertIsNone(saida["left"])

    def test_resumo_entra_invisivel_sem_acordar(self):
        saida = self.entregar("crew-aviso.ts", ["[resumo] Resumo 14:00–14:30: 3 turnos"])
        self.assertEqual(len(saida["sent"]), 1)
        self.assertEqual(saida["sent"][0][1], dict(deliverAs="followUp", triggerTurn=False))
        self.assertFalse(saida["sent"][0][0]["display"])

    def test_resumo_e_avisos_vao_em_envios_separados(self):
        saida = self.entregar("crew-aviso.ts", ["[resumo] r", "[crew] erro: a"])
        self.assertEqual([envio[1]["triggerTurn"] for envio in saida["sent"]], [False, True])

    def test_falha_no_envio_devolve_as_linhas_para_a_caixa(self):
        saida = self.entregar("crew-aviso.ts", ["[crew] erro: a"], falha=True)
        self.assertEqual(saida["sent"], [])
        self.assertIn("[crew] erro: a", saida["left"])

    def test_a_mensagem_de_volta_chega_antes_dos_avisos_da_caixa(self):
        saida = self.entregar("crew-aviso.ts", ["[crew] erro: a"], volta="[crew] Retomada: voltou")
        self.assertEqual(saida["sent"][0][0]["content"], "[crew] Retomada: voltou\n[crew] erro: a")
        self.assertFalse(os.path.exists(self.inbox.replace("inbox", "volta")))

    def test_conversa_que_nao_e_a_do_chief_nao_recebe_nada(self):
        saida = self.entregar("crew-aviso.ts", ["[crew] erro: a"], conversa="teste-solto")
        self.assertEqual(saida["sent"], [])
        self.assertIn("[crew] erro: a", saida["left"])

    def test_chief_aberto_a_moda_antiga_recebe_a_caixa_do_seu_painel(self):
        saida = self.entregar("crew-aviso.ts", ["[crew] erro: a"], conversa="01a20882-antiga", caixa="w3_p3.inbox")
        self.assertEqual(saida["sent"][0][0]["content"], "[crew] erro: a")
        self.assertIsNone(saida["left"])

    def test_pi_de_teste_em_outro_painel_nao_recebe_a_caixa_do_chief_antigo(self):
        saida = self.entregar("crew-aviso.ts", ["[crew] erro: a"], conversa="teste-solto", caixa="w3_p3.inbox", painel="w5:p9")
        self.assertEqual(saida["sent"], [])
        self.assertIn("[crew] erro: a", saida["left"])

    def test_painel_de_worker_nao_recebe_nada(self):
        saida = self.entregar("crew-aviso.ts", ["[crew] erro: a"], worker=True)
        self.assertEqual(saida["sent"], [])
        self.assertIn("[crew] erro: a", saida["left"])

    def auto(self, **item):
        return "[time] aviso automático: " + json.dumps([dict(dict(worker="w", texto="t"), **item)])

    def acordou(self, linhas, **opcoes):
        saida = self.entregar("crew-aviso.ts", linhas, **opcoes)
        self.assertIsNone(saida["left"])
        return [(m["content"], o["triggerTurn"]) for m, o in saida["sent"]]

    def test_avisos_sem_pressa_vao_juntos_e_contados_sem_acordar(self):
        recado = "[time] w avisa o chief: sem pressa: metade dos quadros lida"
        (texto, acorda), = self.acordou([self.auto(kind="main_verde", texto="main verde"), recado])
        self.assertFalse(acorda)
        self.assertEqual(texto.split("\n"), ["[sem pressa] 2 avisos, sem ação sua:", "[time] aviso automático: main verde", recado])

    def test_um_aviso_que_acorda_leva_os_sem_pressa_junto(self):
        recado = "[time] w avisa o chief: sem pressa: metade lida"
        (texto, acorda), = self.acordou([recado, self.auto(kind="stalled", texto="parado")])
        self.assertTrue(acorda)
        self.assertIn("metade lida", texto)
        self.assertIn("parado", texto)

    def test_sem_pressa_nao_segura_dono_nem_retomada(self):
        recado = "[time] w avisa o chief: sem pressa: metade lida"
        self.assertEqual(self.acordou(["[mesa] dono", recado]), [("[mesa] dono", True), ("[sem pressa] 1 aviso, sem ação sua:\n" + recado, False)])
        (texto, acorda), = self.acordou([recado], volta="[time] Retomada: voltou")
        self.assertTrue(acorda)
        self.assertIn("metade lida", texto)

    def test_sem_a_conferencia_tudo_acorda(self):
        (_, acorda), = self.acordou(["[time] w avisa o chief: sem pressa: metade lida"], sem_python="1")
        self.assertTrue(acorda)

    def test_sem_pressa_sobrevive_a_queda_do_chief(self):
        antes, depois = ("[time] w avisa o chief: sem pressa: metade " + parte for parte in ("um", "dois"))
        self.entregar("crew-aviso.ts", [antes], cenario="crash")
        self.assertTrue(Path(self.inbox + ".taken").exists())
        (texto, acorda), = self.acordou([depois])
        self.assertFalse(acorda)
        for parte in ("2 avisos", antes, depois):
            self.assertIn(parte, texto)

    def test_sem_pressa_volta_para_a_caixa_se_o_envio_falhar(self):
        recado = "[time] w avisa o chief: sem pressa: metade lida"
        saida = self.entregar("crew-aviso.ts", [recado], falha=True)
        self.assertEqual((saida["sent"], saida["left"].strip()), ([], recado))

    def test_o_guarda_do_fim_de_turno_nao_digita_mais_na_caixa(self):
        saida = self.entregar("crew-turnend-guard.ts", ["[crew] erro: a"])
        self.assertEqual(saida["users"], [])
        self.assertEqual(saida["sent"], [])
        self.assertIn("[crew] erro: a", saida["left"])


if __name__ == "__main__":
    unittest.main()
