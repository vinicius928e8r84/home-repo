import json
import os
import re
import shutil
import stat
import subprocess
import unittest
from pathlib import Path

from scripts.crew_pasta import pasta_temporaria, sem_o_time

EXTENSAO = Path(__file__).resolve().parent.parent / ".pi" / "extensions" / "crew-state.ts"
HARNESS = """
const [arquivo, evento] = process.argv.slice(1);
const handlers = {};
const { default: extensao } = await import("file:///" + arquivo.replace(/\\\\/g, "/"));
extensao({ on: (nome, fn) => { handlers[nome] = fn; } });
await handlers.session_start({}, { cwd: "/", sessionManager: { getSessionId: () => "x" } });
const primeiro = await handlers.tool_result(JSON.parse(evento), {});
const segundo = primeiro && await handlers.tool_result({ ...JSON.parse(evento), ...primeiro }, {});
console.log(JSON.stringify({ primeiro: primeiro ?? null, segundo: segundo ?? null }));
process.exit(0);
"""
LONGA = "\n".join("linha %05d" % i for i in range(3000))


@unittest.skipUnless(shutil.which("node"), "node não está instalado")
class SaidaCurta(unittest.TestCase):
    def setUp(self):
        self.tmp = pasta_temporaria(self, "crew-saida-")

    def rodar(self, texto, worker=True, **evento):
        env = {k: v for k, v in sem_o_time(os.environ).items() if k not in ("CREW_STATE_FILE", "HERDR_ENV", "HERDR_PANE_ID")}
        env.update(TMPDIR=self.tmp, TEMP=self.tmp, TMP=self.tmp)
        if worker:
            env["CREW_STATE_FILE"] = os.path.join(self.tmp, "state.json")
        dados = dict(dict(toolName="bash", content=[dict(type="text", text=texto)]), **evento)
        feito = subprocess.run(["node", "--input-type=module", "-e", HARNESS, str(EXTENSAO), json.dumps(dados)],
                               capture_output=True, text=True, encoding="utf-8", env=env, timeout=60)
        self.assertEqual(feito.returncode, 0, feito.stderr)
        return json.loads(feito.stdout.strip().splitlines()[-1])

    def saidas(self):
        return sorted(Path(self.tmp).glob("crew-saidas-*/*"))

    def test_saida_longa_fica_curta_e_inteira_no_disco(self):
        dados = self.rodar(LONGA)
        texto = dados["primeiro"]["content"][0]["text"]
        self.assertLess(len(texto), 8500)
        self.assertTrue(texto.startswith("linha 00000\n"))
        self.assertTrue(texto.endswith("\nlinha 02999"))
        arquivo, = self.saidas()
        self.assertIn(str(arquivo), texto)
        self.assertEqual(arquivo.read_text(encoding="utf-8"), LONGA)
        comeco, fim = re.split(r"\n\n\[SAÍDA CORTADA[^\n]*\]\n\n", texto)
        self.assertIn("faltam aqui %d de %d letras" % (len(LONGA) - len(comeco) - len(fim), len(LONGA)), texto)
        self.assertTrue(all(re.fullmatch(r"linha \d{5}", linha) for linha in (comeco + "\n" + fim).split("\n")))

    def test_a_extensao_carregada_duas_vezes_corta_uma_so(self):
        self.assertIsNone(self.rodar(LONGA)["segundo"])
        self.assertEqual(len(self.saidas()), 1)

    @unittest.skipIf(os.name == "nt", "permissão de arquivo é do Unix")
    def test_so_o_dono_le_a_saida_guardada(self):
        self.rodar(LONGA)
        arquivo, = self.saidas()
        self.assertEqual([stat.S_IMODE(p.stat().st_mode) for p in (arquivo, arquivo.parent)], [0o600, 0o700])

    def test_nao_corta_o_que_nao_deve(self):
        casos = dict(curta=dict(texto="x" * 10000), leitura=dict(texto=LONGA, toolName="read"),
                     script=dict(texto=LONGA, parentToolCallId="pai"), fora_do_crew=dict(texto=LONGA, worker=False))
        for nome, caso in casos.items():
            with self.subTest(nome):
                self.assertIsNone(self.rodar(**caso)["primeiro"])
        self.assertEqual(self.saidas(), [])

    def test_sem_onde_guardar_a_saida_vai_inteira(self):
        usuario = subprocess.run(["node", "-p", "os.userInfo().username"], capture_output=True, text=True, check=True).stdout.strip()
        Path(self.tmp, "crew-saidas-" + usuario).write_text("ocupado")
        self.assertIsNone(self.rodar(LONGA)["primeiro"])

    def test_imagem_e_linha_unica(self):
        imagem = dict(type="image", data="AA", mimeType="image/png")
        partes = self.rodar("", content=[imagem, dict(type="text", text="a" + "😀" * 9000 + "a")])["primeiro"]["content"]
        self.assertEqual(partes[0], imagem)
        self.assertLess(len(partes[1]["text"]), 8500)
        partes[1]["text"].encode("utf-8")

    def test_guardadas_ha_mais_de_dois_dias_saem(self):
        self.rodar(LONGA)
        velha, = self.saidas()
        os.utime(velha, (1, 1))
        self.rodar(LONGA)
        nova, = self.saidas()
        self.assertNotEqual(velha, nova)
        self.rodar(LONGA)
        self.assertEqual(len(self.saidas()), 2)


if __name__ == "__main__":
    unittest.main()
