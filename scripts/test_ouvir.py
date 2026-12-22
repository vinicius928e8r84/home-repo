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


class OuvirTest(unittest.TestCase):
    def test_troca(self):
        r = subprocess.run(["node", "--input-type=module", "-e", JS % json.dumps(os.path.abspath(EXT))],
                           capture_output=True, text=True, check=True)
        user, output, nada = json.loads(r.stdout)
        self.assertEqual(user["input"][1]["content"][1], {"type": "input_audio", "audio_url": "data:audio/wav;base64,QUJD"})
        self.assertEqual(output["input"][0]["output"][1]["type"], "input_audio")
        self.assertIsNone(nada)


if __name__ == "__main__":
    unittest.main()
