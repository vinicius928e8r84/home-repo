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

LANCADOS = (
    "timed out after 5 seconds", "aborted", "terminated without an exit code",
    "timed out after 5 seconds. The shell exited with code 0 after 1 seconds, but background processes it started kept writing output until the timeout.")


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

    def cortada_pelo_pi(self, estado="", guardou=True):
        inteira = "ERRO_NO_COMECO\n" + "\n".join("linha %05d" % i for i in range(50000))
        log = Path(self.tmp, "pi-bash-abc.log")
        if guardou:
            log.write_text(inteira, encoding="utf-8")
        onde = "Full output: %s" % log if guardou else "Could not save the full output: ENOSPC"
        texto = "\n".join(inteira.split("\n")[-2000:]) + "\n\n[Showing lines 48002-50001 of 50001. %s]" % onde + estado
        return str(log), texto

    def test_cortada_pelo_pi_aponta_para_a_inteira_e_mostra_o_comeco_dela(self):
        log, texto = self.cortada_pelo_pi()
        com_erro = self.cortada_pelo_pi("\n\nCommand exited with code 3")[1]
        lancados = {fim: dict(texto=self.cortada_pelo_pi("\n\nCommand " + fim)[1], isError=True) for fim in LANCADOS}
        detalhes = dict(truncation=dict(truncated=True), fullOutputPath=log)
        for nome, caso in dict(certa=dict(texto=texto, details=detalhes), erro=dict(texto=com_erro, details=detalhes), outro_rodape=dict(texto=texto.replace("[Showing", "[Mostrando"), details=detalhes), **lancados).items():
            with self.subTest(nome):
                curto = self.rodar(**caso)["primeiro"]["content"][0]["text"]
                self.assertTrue(curto.startswith("ERRO_NO_COMECO\nlinha 00000\n"))
                self.assertTrue(curto.endswith(caso["texto"][-200:]))
                self.assertIn("Inteira em %s:" % log, curto)
                self.assertNotIn("faltam aqui", curto)
                self.assertLess(len(curto), 8500)
        self.assertEqual(self.saidas(), [])

    def test_rodape_de_outro_comando_nao_troca_a_saida(self):
        rodape = "\n\n[Showing lines 1-9 of 99. Full output: %s]" % self.cortada_pelo_pi()[0]
        prazo = rodape + "\n\nCommand timed out after 5 seconds"
        for fim, erro in ((rodape, False), (rodape, True), (rodape + "\n\nCommand exited with code 3", True), (prazo, False)):
            with self.subTest(fim=fim[-30:], erro=erro):
                antes = set(self.saidas())
                texto = "MEU_COMECO\n" + LONGA + "\nERRO_DAQUI\n" + LONGA + fim
                curto = self.rodar(texto, isError=erro)["primeiro"]["content"][0]["text"]
                self.assertTrue(curto.startswith("MEU_COMECO\n"))
                self.assertNotIn("ERRO_NO_COMECO", curto)
                guardada, = set(self.saidas()) - antes
                self.assertEqual(guardada.read_text(encoding="utf-8"), texto)
                self.assertIn(str(guardada), curto)

    def test_cortada_pelo_pi_sem_a_inteira_no_disco_nao_e_cortada_de_novo(self):
        prazo = "\n\nCommand timed out after 5 seconds"
        _, texto = self.cortada_pelo_pi(prazo, guardou=False)
        sumiu = self.cortada_pelo_pi(prazo)[1].replace("abc.log", "outro.log")
        detalhes = dict(truncation=dict(truncated=True), fullOutputError="ENOSPC")
        for caso in (dict(texto=texto, details=detalhes), dict(texto=texto, isError=True), dict(texto=sumiu, isError=True)):
            self.assertIsNone(self.rodar(**caso)["primeiro"])
        self.assertEqual(self.saidas(), [])

    @unittest.skipIf(os.name == "nt", "permissão de arquivo é do Unix")
    def test_pasta_aberta_e_fechada_antes_de_guardar(self):
        self.rodar(LONGA)
        pasta = self.saidas()[0].parent
        pasta.chmod(0o777)
        self.rodar(LONGA)
        self.assertEqual(stat.S_IMODE(pasta.stat().st_mode), 0o700)

    def test_subpasta_velha_nao_para_a_limpeza(self):
        self.rodar(LONGA)
        velha, = self.saidas()
        subpasta = velha.parent / "0-antes"
        subpasta.mkdir()
        for caminho in (velha, subpasta):
            os.utime(caminho, (1, 1))
        self.rodar("curta")
        self.assertEqual(self.saidas(), [subpasta])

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
