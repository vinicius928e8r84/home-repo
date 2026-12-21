import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from scripts import crew_compactacao as compactacao
from scripts import pi_falso

SCRIPTS = os.path.dirname(os.path.abspath(__file__))
SEM_PATCH = """const GATED_MODELS: Record<string, { from: string; name: string }> = {
\t"claude-mythos-5-2": { from: "claude-fable-5-2", name: "Claude Mythos 5.2" },
};

const MEASURED_ONE_M = new Set([
\t"claude-opus-5-5",
\t"claude-sonnet-5-5",
]);
"""
NOVOS = ["claude-opus-5-6", "claude-sonnet-5-6"]


class Script(unittest.TestCase):
    def setUp(self):
        self.pasta = tempfile.mkdtemp(prefix="modelos-novos-")
        self.addCleanup(shutil.rmtree, self.pasta, True)
        self.models = os.path.join(self.pasta, "npm", "node_modules", "pi-claude-bridge", "src", "models.ts")
        os.makedirs(os.path.dirname(self.models))
        self.escrever(SEM_PATCH)
        self.catalogo("claude-opus-5-5")

    def escrever(self, texto):
        with open(self.models, "w", encoding="utf-8") as f:
            f.write(texto)

    def ler(self):
        with open(self.models, encoding="utf-8") as f:
            return f.read()

    def catalogo(self, *ids):
        pasta = os.path.join(self.pasta, "pi-ai", "dist", "providers", "data")
        os.makedirs(pasta, exist_ok=True)
        with open(os.path.join(pasta, "anthropic.json"), "w", encoding="utf-8") as f:
            json.dump({"anthropic-messages": {"chat:" + i: {"id": i} for i in ids}}, f)

    def rodar(self):
        argv = [sys.executable, "-X", "utf8", "-I", os.path.join(SCRIPTS, "pi_modelos_novos.py"), "--pi-ai", os.path.join(self.pasta, "pi-ai"), self.pasta]
        return subprocess.run(argv, capture_output=True, text=True, encoding="utf-8")

    def tabelas(self):
        gated, one_m = self.ler().split("const MEASURED_ONE_M")
        return re.findall(r'^\t"([^"]+)": \{', gated, re.M), re.findall(r'^\t"([^"]+)",', one_m, re.M)

    def pi_do_bridge(self):
        ids = ["claude-opus-5-5"] + self.tabelas()[0]
        return pi_falso.instalar(os.path.join(self.pasta, "bin"), {"claude-bridge/" + i: "1M" for i in ids})

    def test_a_compactacao_falha_sem_o_patch_e_passa_com_o_script(self):
        modelos = ["claude-bridge/" + i for i in NOVOS]
        with self.assertRaisesRegex(ValueError, "não lista"):
            compactacao.garantir(self.pasta, modelos, self.pi_do_bridge())
        self.assertEqual(self.rodar().returncode, 0)
        self.assertEqual(compactacao.garantir(self.pasta, modelos, self.pi_do_bridge()), modelos)

    def test_poe_nas_duas_tabelas_e_a_segunda_vez_nao_duplica(self):
        self.assertIn("aplicado em", self.rodar().stdout)
        gated, one_m = self.tabelas()
        for i in NOVOS:
            self.assertEqual((gated.count(i), one_m.count(i)), (1, 1), i)
        self.assertIn('"claude-sonnet-5-6": { from: "claude-sonnet-5-5", name: "Claude Sonnet 5.6" },', self.ler())
        antes = self.ler()
        self.assertIn("já aplicado", self.rodar().stdout)
        self.assertEqual(self.ler(), antes)

    def test_completa_so_a_tabela_que_falta(self):
        self.escrever(SEM_PATCH.replace('new Set([\n', 'new Set([\n\t"claude-opus-5-6",\n\t"claude-sonnet-5-6",\n'))
        self.assertEqual(self.rodar().returncode, 0)
        gated, one_m = self.tabelas()
        self.assertEqual([gated.count(i) for i in NOVOS] + [one_m.count(i) for i in NOVOS], [1, 1, 1, 1])

    def test_modelo_que_o_pi_ai_ja_lista_nao_e_clonado_mas_ganha_1m(self):
        self.catalogo("claude-opus-5-6")
        self.assertEqual(self.rodar().returncode, 0)
        self.assertEqual(self.tabelas()[0], ["claude-sonnet-5-6", "claude-mythos-5-2"])
        self.escrever(SEM_PATCH)
        self.catalogo(*NOVOS)
        self.assertEqual(self.rodar().returncode, 0)
        gated, one_m = self.tabelas()
        self.assertEqual(gated, ["claude-mythos-5-2"])
        self.assertEqual([one_m.count(i) for i in NOVOS], [1, 1])

    def test_entrada_dentro_de_comentario_de_bloco_nao_conta(self):
        self.assertEqual(self.rodar().returncode, 0)
        comentado = re.sub(r'(?m)^(\t"claude-(?:opus|sonnet)-5-6": \{.*)$', r"/*\n\1\n*/", self.ler())
        self.escrever(comentado)
        self.assertIn("aplicado em", self.rodar().stdout)
        vivo = re.sub(r"(?s)/\*.*?\*/", "", self.ler())
        for i in NOVOS:
            self.assertEqual(vivo.count('"%s": {' % i), 1, i)

    def test_bridge_que_mudou_de_forma_sai_com_erro_e_fica_como_esta(self):
        mudado = SEM_PATCH.replace("MEASURED_ONE_M", "OUTRO_NOME")
        self.escrever(mudado)
        saida = self.rodar()
        self.assertEqual(saida.returncode, 1)
        self.assertIn("erro:", saida.stderr)
        self.assertEqual(self.ler(), mudado)

    def test_o_vps_setup_aplica_logo_depois_de_instalar_o_bridge(self):
        with open(os.path.join(SCRIPTS, "vps-setup.sh"), encoding="utf-8") as f:
            texto = f.read()
        instala = texto.index('"$PI" install npm:pi-claude-bridge')
        aplica = texto.index("show origin/main:scripts/pi_modelos_novos.py")
        self.assertLess(texto.index('clone_or_fetch "$HOME/home-repo"'), instala)
        self.assertLess(instala, aplica)
        self.assertLess(aplica, texto.index('"$PI" list'))


if __name__ == "__main__":
    unittest.main()
