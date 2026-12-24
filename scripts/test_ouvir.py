import json
import os
import subprocess
import unittest

EXT = os.path.join(os.path.dirname(__file__), "..", ".pi", "extensions", "ouvir.ts")

JS = """
import { troca } from %s;
const p = { input: [{ type: "function_call_output", call_id: "c", output: "[[ouvir:/x.wav]]" }] };
const b64 = () => "QUJD";
console.log(JSON.stringify([troca(p, "user", b64), troca(p, "output", b64), troca({ input: [{ type: "message" }] }, "user", b64)]));
"""

QUEM_OUVE = """
const { default: extensao } = await import(%s);
let ferramenta;
extensao({ registerTool: (f) => { ferramenta = f; }, on: () => {} });
const saida = [];
for (const model of JSON.parse(process.argv[1])) {
  try { await ferramenta.execute("c", { caminho: "/nao-existe.wav", inicio_s: 0, fim_s: 0 }, undefined, undefined, { model }); saida.push("ok"); }
  catch (e) { saida.push(e.message); }
}
console.log(JSON.stringify(saida));
"""
CLAUDE = dict(provider="claude-bridge", id="claude-opus-5-6", api="claude-bridge")
SEM_AUDIO = [CLAUDE, dict(provider="openai-codex", id="gpt-6.2-astra", api="openai-codex-responses"), dict(provider="deepseek", id="d"), None]
COM_AUDIO = [dict(provider="openai-codex", id="gpt-6.3-astra", api="openai-codex-responses")]


class OuvirTest(unittest.TestCase):
    def pedir(self, modelos):
        r = subprocess.run(["node", "--input-type=module", "-e", QUEM_OUVE % json.dumps(os.path.abspath(EXT)), json.dumps(modelos)],
                           capture_output=True, text=True, check=True)
        return json.loads(r.stdout)

    def test_modelo_que_nao_recebe_audio_da_erro_antes_de_cortar(self):
        for erro in self.pedir(SEM_AUDIO):
            self.assertIn("nada foi ouvido", erro)
            self.assertIn("Quem ouve é openai-codex/gpt-6.3-astra", erro)
        self.assertIn("claude-bridge/claude-opus-5-6", self.pedir([CLAUDE])[0])

    def test_quem_ouve_segue_para_o_corte(self):
        for erro in self.pedir(COM_AUDIO):
            self.assertEqual(erro, "fim_s deve ser maior que inicio_s")

    def test_troca(self):
        r = subprocess.run(["node", "--input-type=module", "-e", JS % json.dumps(os.path.abspath(EXT))],
                           capture_output=True, text=True, check=True)
        user, output, nada = json.loads(r.stdout)
        self.assertEqual(user["input"][1]["content"][1], {"type": "input_audio", "audio_url": "data:audio/wav;base64,QUJD"})
        self.assertEqual(output["input"][0]["output"][1]["type"], "input_audio")
        self.assertIsNone(nada)


if __name__ == "__main__":
    unittest.main()
