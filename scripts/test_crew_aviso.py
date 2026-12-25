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

    def test_dono_entra_no_passo_seguinte_e_o_urgente_do_time_espera_a_volta(self):
        dono = self.entregar("crew-aviso.ts", ["comum", "[mesa] dono"], respondidas=-1)["sent"][0]
        self.assertEqual((dono[0]["content"], dono[1]), ("[mesa] dono", dict(deliverAs="steer", triggerTurn=True)))
        urgente = '[time] aviso automático: [{"worker":"w","kind":"gone","texto":"fechou"}]'
        time = self.entregar("crew-aviso.ts", ["comum", urgente], respondidas=-1)["sent"][0]
        self.assertEqual((time[0]["content"], time[1]["deliverAs"]), ("[time] aviso automático: fechou", "followUp"))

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

    def passar(self, linhas, **opcoes):
        saida = self.entregar("crew-aviso.ts", linhas, **opcoes)
        self.assertFalse((saida["left"] or "").strip())
        self.assertTrue(all(o["triggerTurn"] for _, o in saida["sent"]))
        return [m["content"] for m, _ in saida["sent"]]

    def esperando(self):
        caixa = Path(self.inbox + ".espera")
        return [json.loads(linha) for linha in caixa.read_text(encoding="utf-8").splitlines()] if caixa.exists() else []

    def envelhecer(self):
        velhas = [dict(item, at="2020-01-01T00:00:00Z") for item in self.esperando()]
        Path(self.inbox + ".espera").write_text("".join(json.dumps(item) + "\n" for item in velhas), encoding="utf-8")

    def test_rotina_espera_em_disco_e_sai_num_lote_so_depois_de_reiniciar(self):
        self.assertEqual(self.passar([self.auto(kind="merged", texto="um")]), [])
        self.assertEqual(self.passar([self.auto(kind="handoff", worker="v", texto="dois")]), [])
        self.assertEqual(len(self.esperando()), 2)
        self.envelhecer()
        texto, = self.passar([])
        auto = "[time] aviso automático: "
        self.assertEqual(texto.split("\n"), ["[rotina] 2 avisos em lote, sem pedido nem falha:", auto + "um", auto + "dois"])
        self.assertEqual((self.esperando(), self.passar([])), ([], []))
        guardado = [json.loads(linha)["texto"] for linha in Path(self.inbox).with_name("rotina.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(guardado, [auto + "um", auto + "dois"])

    def test_o_que_acorda_sai_na_hora_e_leva_a_rotina(self):
        self.passar([self.auto(kind="merged", texto="entrou")])
        texto, = self.passar(["[time] w avisa o chief: sem pressa: a suíte ficou vermelha"])
        self.assertLess(texto.index("vermelha"), texto.index("[rotina] 1 aviso em lote"))
        self.assertIn("entrou", texto)
        self.assertEqual(self.esperando(), [])

    def test_recados_do_chief_que_deram_certo_esperam(self):
        log = Path(self.tmp, "a.log")
        log.write_text('{"ok": true}', encoding="utf-8")
        self.assertEqual(self.passar(["[time] recados 471: acabou, deu certo. Log: %s" % log]), [])
        self.assertEqual(len(self.esperando()), 1)

    def test_queda_depois_de_guardar_nao_repete_a_linha(self):
        for _ in range(2):
            self.passar([self.auto(kind="merged", texto="entrou")])
        self.assertEqual(len(self.esperando()), 1)

    def test_resposta_do_dono_nao_espera_a_rotina(self):
        self.assertEqual(self.passar([self.auto(kind="merged"), "[mesa] dono"]), ["[mesa] dono"])
        self.assertEqual(len(self.esperando()), 1)

    def test_rotina_sem_conferencia_acorda(self):
        texto, = self.passar([self.auto(kind="merged", texto="entrou")], sem_python="1")
        self.assertIn("entrou", texto)

    def test_lote_que_nao_foi_entregue_continua_no_disco(self):
        self.passar([self.auto(kind="merged", texto="entrou")])
        self.envelhecer()
        self.assertEqual(self.entregar("crew-aviso.ts", [], falha=True)["sent"], [])
        self.assertIn("entrou", self.passar([])[0])

    def test_linha_estragada_na_espera_nao_prende_a_caixa(self):
        self.passar([self.auto(kind="merged", texto="entrou")])
        with open(self.inbox + ".espera", "a", encoding="utf-8") as caixa:
            caixa.write('{"at": "20')
        texto, = self.passar(["[time] w avisa o chief: oi"])
        for parte in ("oi", "entrou", '{"at": "20'):
            self.assertIn(parte, texto)

    def test_linha_estragada_sozinha_acorda(self):
        os.makedirs(os.path.dirname(self.inbox))
        Path(self.inbox + ".espera").write_text('{"at": "20\n', encoding="utf-8")
        self.assertEqual(self.passar([]), ['{"at": "20'])

    def test_o_guarda_do_fim_de_turno_nao_digita_mais_na_caixa(self):
        saida = self.entregar("crew-turnend-guard.ts", ["[crew] erro: a"])
        self.assertEqual(saida["users"], [])
        self.assertEqual(saida["sent"], [])
        self.assertIn("[crew] erro: a", saida["left"])


if __name__ == "__main__":
    unittest.main()
