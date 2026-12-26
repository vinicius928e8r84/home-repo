import glob
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

Fail = None
crew = None

MODELO = "claude-bridge/claude-opus-5-6:low"
PEDIDO = ("Isto é um teste do drill da Retomada, não um trabalho. Responda apenas `pronto` e espere as mensagens do chief. "
          "Não crie arquivos, não escreva relatório e não rode comandos que o chief não mandou.")
PRONTO = "Você respondeu `pronto`."
COMANDO_LONGO = "Rode `sleep 90` com a ferramenta bash e só depois responda `feito`."
PERGUNTA = "Qual palavra pedi para você guardar? Responda só com a palavra."
ESPERA_DO_TURNO = 300
ESPERA_DO_SERVIDOR = 30
BATIDA_SEGUNDOS = 10
TEXTO_FIXO = """const systemPrompt = "Você é o Worker de teste do drill da Retomada. Siga as mensagens do chief e responda curto.";
export default (pi: any) => pi.on("before_agent_start", async () => ({ systemPrompt }));
"""


def ler(caminho):
    try:
        with open(caminho, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def cwd_do(caminho):
    try:
        return json.loads(ler(caminho)).get("cwd")
    except (ValueError, AttributeError):
        return None


def texto_da(mensagem):
    blocos = mensagem.get("content") or []
    return " ".join(bloco.get("text", "") for bloco in blocos if isinstance(bloco, dict))


def respostas_com_texto(arquivo):
    sessao = crew.module("crew_sessao")
    mensagens = [sessao.decodificar(linha).get("message") or {} for linha in sessao.linhas_de(arquivo)]
    return [mensagem for mensagem in mensagens if mensagem.get("role") == "assistant"]


class Drill:

    def __init__(self, modelo):
        self.sessao = "drill-%d-%d" % (os.getpid(), int(time.time()))
        self.pasta = tempfile.mkdtemp(prefix="crew-drill-")
        self.estado = os.path.join(self.pasta, "estado")
        self.modelo = modelo or MODELO
        self.tarefa = "drill-%d" % os.getpid()
        self.nome = "dr-" + self.tarefa
        self.palavra = "girassol-" + uuid.uuid4().hex[:6]
        self.passos = []
        self.servidor = None
        self.copia = None
        self.parar_batida = threading.Event()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("HERDR_", "CREW_", "TIME_"))}
        self.env.update(CREW_STATE_DIR=self.estado, CREW_REPOS=os.path.join(self.pasta, "repos.json"), CREW_HERDR_SESSION=self.sessao,
                        XDG_CONFIG_HOME=os.path.join(self.pasta, "xdg"), SHELL=os.path.join(self.pasta, "shell"))
        self.socket = os.path.join(self.env["XDG_CONFIG_HOME"], "herdr", "sessions", self.sessao, "herdr.sock")

    def pi_dos_paineis(self, pi):
        return pi

    def shell_dos_paineis(self):
        pi, bash = shutil.which("pi", path=self.env.get("PATH")), shutil.which("bash")
        if not pi or not bash:
            raise Fail("drill", "o drill precisa de `pi` e `bash` no PATH")
        volta = "export XDG_CONFIG_HOME=" + shlex.quote(os.environ["XDG_CONFIG_HOME"]) if "XDG_CONFIG_HOME" in os.environ else "unset XDG_CONFIG_HOME"
        rc = os.path.join(self.pasta, "bashrc")
        with open(rc, "w", encoding="utf-8") as f:
            f.write('[ -f ~/.bashrc ] && . ~/.bashrc\nexport PATH=%s:%s:"$PATH"\n' % (
                shlex.quote(os.path.dirname(self.pi_dos_paineis(pi))), shlex.quote(os.path.dirname(pi))))
        with open(self.env["SHELL"], "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\n%s\nexec %s --rcfile %s \"$@\"\n" % (volta, shlex.quote(bash), shlex.quote(rc)))
        os.chmod(self.env["SHELL"], 0o755)

    def rodar(self, argv):
        feito = subprocess.run(argv, env=self.env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=ESPERA_DO_TURNO)
        if feito.returncode != 0:
            raise Fail("drill", "%s: %s" % (" ".join(argv[:4]), (feito.stderr or feito.stdout).strip()[-400:]))
        return feito.stdout

    def herdr(self, *args):
        return self.rodar(["herdr", "--session", self.sessao, *args])

    def crew_py(self, *args):
        return json.loads(self.rodar([sys.executable, os.path.join(crew.ROOT, "scripts", "crew.py"), *args]))

    def esperar(self, condicao, limite, o_que):
        prazo = time.time() + limite
        while time.time() < prazo:
            if condicao():
                return
            time.sleep(2)
        raise Fail("drill", "esperei %ds por %s e não veio" % (limite, o_que))

    def servidor_responde(self):
        try:
            self.herdr("workspace", "list")
        except Fail:
            return False
        return True

    def subir_servidor(self):
        with open(os.path.join(self.pasta, "herdr.log"), "a", encoding="utf-8") as registro:
            self.servidor = subprocess.Popen(["herdr", "--session", self.sessao, "server"], env=self.env, stdout=registro, stderr=registro,
                                             stdin=subprocess.DEVNULL, start_new_session=True)
        self.esperar(self.servidor_responde, ESPERA_DO_SERVIDOR, "o Herdr descartável subir")
        if not os.path.exists(self.socket):
            raise Fail("drill", "o Herdr do drill não abriu o socket em %s; paro antes de falar com ele" % self.socket)

    def parar_servidor(self):
        try:
            self.herdr("server", "stop")
        except Fail:
            pass
        try:
            self.servidor.wait(ESPERA_DO_SERVIDOR)
        except subprocess.TimeoutExpired:
            self.servidor.kill()
            self.servidor.wait()

    def preparar_repo(self):
        origem, repo = os.path.join(self.pasta, "origem.git"), os.path.join(self.pasta, "Drill")
        self.rodar(["git", "init", "-q", "--bare", "-b", "main", origem])
        self.rodar(["git", "clone", "-q", origem, repo])
        with open(os.path.join(repo, "LEIAME.txt"), "w", encoding="utf-8") as f:
            f.write("repo de teste do drill\n")
        for comando in (["add", "."], ["-c", "user.name=drill", "-c", "user.email=drill@example.com", "commit", "-q", "-m", "inicio"], ["push", "-q", "origin", "HEAD:main"]):
            self.rodar(["git", "-C", repo, *comando])
        configuracao = dict(Drill=dict(path=repo, remote="none", short="dr", branch="pi/{task}", default_branch="main", host="local"))
        with open(self.env["CREW_REPOS"], "w", encoding="utf-8") as f:
            json.dump(configuracao, f)

    def bater(self):
        os.makedirs(self.estado, exist_ok=True)
        while not self.parar_batida.wait(BATIDA_SEGUNDOS):
            self.tocar_batida()

    def tocar_batida(self):
        with open(os.path.join(self.estado, "watch.heartbeat"), "w", encoding="utf-8") as f:
            json.dump(dict(chief=self.env["HERDR_PANE_ID"]), f)

    def preparar(self):
        self.shell_dos_paineis()
        self.preparar_repo()
        self.subir_servidor()
        aberta = json.loads(self.herdr("workspace", "create", "--label", "chief", "--cwd", self.pasta, "--no-focus"))
        self.env["HERDR_PANE_ID"] = crew.find(aberta, ("pane_id",))
        os.makedirs(self.estado, exist_ok=True)
        self.tocar_batida()
        threading.Thread(target=self.bater, daemon=True).start()
        return "sessão %s com socket %s, repo de teste e painel do chief em %s" % (self.sessao, self.socket, self.pasta)

    def meta(self):
        with open(os.path.join(self.estado, self.nome, "meta.json"), encoding="utf-8") as f:
            return json.load(f)

    def estado_do_worker(self):
        return crew.file_state(self.meta()["state_file"])

    def respostas(self):
        retomada = crew.module("crew_retomada")
        arquivo = retomada.arquivo_da_conversa(self.meta(), retomada.conversa_de(self.meta()))
        return respostas_com_texto(arquivo) if arquivo else []

    def folga(self, tem, motivo=None):
        maquina = crew.module("crew_recursos").aqui()
        leitura = dict(at=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), host=maquina, alcancavel=True, folga=tem, motivo=motivo)
        crew.write_text(os.path.join(self.estado, "_recursos-%s.json" % maquina), json.dumps(leitura))

    def abrir_pela_fila(self):
        self.folga(False, "memória: forçada pelo drill")
        pedido = self.crew_py("spawn", "Drill", self.tarefa, "--host", "local", "--model", self.modelo, "--request", PEDIDO, "--done", PRONTO,
                              "--triagem", "fazer: Worker de teste do drill")
        if not pedido.get("queued") or os.path.exists(os.path.join(self.estado, self.nome, "meta.json")):
            raise Fail("drill", "sem Folga o spawn devia pôr a Tarefa na Fila e abriu: %s" % pedido)
        self.crew_py("fila", "--andar")
        if [t["name"] for t in self.crew_py("fila")["fila"]] != [self.nome]:
            raise Fail("drill", "a Tarefa saiu da Fila com a Folga ainda forçada em falta")
        self.folga(True)
        self.crew_py("fila", "--andar")
        na_fila = self.crew_py("fila")["fila"]
        erro = na_fila[0]["espera"] if na_fila else self.meta().get("error")
        if erro:
            raise Fail("drill", "a Folga voltou e a Fila não abriu a Tarefa: %s" % erro)

    def abrir_worker(self):
        self.abrir_pela_fila()
        self.esperar(lambda: self.respostas() and self.estado_do_worker().get("state") == "idle", ESPERA_DO_TURNO, "o Worker de teste responder")
        return "Worker %s esperou na Fila sem Folga, abriu quando ela voltou e está na conversa %s" % (self.nome, self.nome)

    def perguntar(self, texto):
        antes = len(self.respostas())
        self.crew_py("tell", self.nome, texto)
        self.esperar(lambda: len(self.respostas()) > antes and self.estado_do_worker().get("state") == "idle", ESPERA_DO_TURNO, "a resposta do Worker")
        return texto_da(self.respostas()[-1])

    def lembra_da_palavra(self):
        resposta = self.perguntar(PERGUNTA)
        if self.palavra not in resposta:
            raise Fail("drill", "o Worker voltou sem lembrar a conversa: respondeu %r" % resposta[:120])

    def guardar_palavra(self):
        self.perguntar("Guarde a palavra %s. Responda apenas: ok" % self.palavra)
        return "o Worker guardou %s" % self.palavra

    def retomar_e_conferir(self, esperado=None):
        feito = self.crew_py("retomar", self.nome)
        if esperado and feito["causa"] != esperado:
            raise Fail("drill", "a causa da parada devia ser %r e veio %r" % (esperado, feito["causa"]))
        self.esperar(lambda: self.estado_do_worker().get("state") == "idle", ESPERA_DO_TURNO, "o Worker terminar o turno da volta")
        self.lembra_da_palavra()
        return "voltou na conversa %s (causa: %s) e lembrou a palavra" % (feito["conversa"], feito["causa"] or "nenhuma registrada")

    def filhos_do_pi(self, pid):
        achados = subprocess.run(["pgrep", "-P", str(pid)], capture_output=True, text=True, check=False)
        return [int(numero) for numero in achados.stdout.split()]

    def rodando_sleep(self, pid):
        return any(ler("/proc/%d/cmdline" % filho).split("\0")[0] == "sleep" for filho in self.filhos_do_pi(pid))

    def matar_pi(self):
        pid = self.estado_do_worker().get("pid")
        if os.path.realpath("/proc/%s/cwd" % pid) != os.path.realpath(self.meta()["worktree"]):
            raise Fail("drill", "o pid %s do estado do Worker não é o Pi dele; não mato" % pid)
        self.crew_py("tell", self.nome, COMANDO_LONGO)
        self.esperar(lambda: self.rodando_sleep(pid), ESPERA_DO_TURNO, "o Pi rodar o `sleep 90`")
        for alvo in self.filhos_do_pi(pid) + [pid]:
            os.kill(alvo, signal.SIGKILL)
        self.esperar(lambda: not crew.module("crew_causa").vivo(pid), ESPERA_DO_SERVIDOR, "o Pi morto sair da lista de processos")
        return self.retomar_e_conferir("Pi saiu")

    def fechar_painel(self):
        self.herdr("pane", "close", self.meta()["pane"])
        return self.retomar_e_conferir()

    def reiniciar_herdr(self):
        self.parar_servidor()
        self.subir_servidor()
        return self.retomar_e_conferir()

    def do_bridge(self):
        worktree, achados = self.meta()["worktree"], []
        for caminho in glob.glob(os.path.join(crew.module("crew_retomada").pi_dir(self.meta()), "claude-bridge", "sessions", "s-*.json")):
            with open(caminho, encoding="utf-8") as f:
                estado = json.load(f)
            if estado.get("cwd") == worktree:
                achados.append((caminho, os.path.join(self.projeto_do_claude(), str(estado.get("ccSessionId")) + ".jsonl")))
        return achados

    def projeto_do_claude(self):
        return os.path.join(os.path.expanduser("~"), ".claude", "projects", re.sub(r"[^A-Za-z0-9]", "-", self.meta()["worktree"]))

    def perder_a_ponta(self):
        achados = [par for par in self.do_bridge() if os.path.exists(par[1])]
        if not achados:
            raise Fail("drill", "não achei o transcript do bridge desta conversa")
        retomada = crew.module("crew_retomada")
        conversa = retomada.arquivo_da_conversa(self.meta(), retomada.conversa_de(self.meta()))
        with open(conversa, encoding="utf-8") as f:
            linhas = f.read().splitlines()
        perguntas = [i for i, linha in enumerate(linhas) if ((json.loads(linha).get("message") or {}).get("role")) == "user"]
        if not perguntas:
            raise Fail("drill", "a conversa do Pi em %s não tem mensagem do chief" % conversa)
        crew.write_text(conversa, "\n".join(linhas[:perguntas[-1]]) + "\n")
        open(max(achados, key=lambda par: os.path.getmtime(par[1]))[1], "w", encoding="utf-8").close()

    def fixar_o_texto_de_sistema(self):
        extensao = os.path.join(self.meta()["worktree"], ".pi", "extensions", "drill-texto-fixo.ts")
        os.makedirs(os.path.dirname(extensao), exist_ok=True)
        crew.write_text(extensao, TEXTO_FIXO)
        self.retomar_e_conferir()

    def erro_do_bridge(self, antes):
        self.esperar(lambda: len(self.respostas()) > antes and self.estado_do_worker().get("state") == "idle", ESPERA_DO_TURNO, "a primeira resposta depois de quebrar o bridge")
        primeira = self.respostas()[antes]
        if not crew.module("crew_retomada").quebrou_de_novo(primeira):
            raise Fail("drill", "o bridge não quebrou: o Worker respondeu %r (%s)" % (texto_da(primeira)[:120], primeira.get("errorMessage") or "sem erro"))
        return str(primeira["errorMessage"])[:160]

    def quebrar_bridge(self):
        self.fixar_o_texto_de_sistema()
        pid = self.estado_do_worker().get("pid")
        self.herdr("pane", "close", self.meta()["pane"])
        self.esperar(lambda: not crew.module("crew_causa").vivo(pid), ESPERA_DO_SERVIDOR, "o Pi sair com o painel fechado")
        self.perder_a_ponta()
        antes = len(self.respostas())
        self.crew_py("retomar", self.nome)
        erro = self.erro_do_bridge(antes)
        feito = self.crew_py("retomar", self.nome)
        if feito["causa"] != "conversa quebrada no bridge":
            raise Fail("drill", "o bridge falhou por %r, não por conversa quebrada" % feito["causa"])
        self.esperar(lambda: self.estado_do_worker().get("state") == "idle", ESPERA_DO_TURNO, "o Worker terminar o turno da volta")
        self.copia = feito["copia"]
        if feito["copia"] != "funcionou":
            raise Fail("drill", "o bridge quebrou, mas a cópia da conversa %s não serviu: %s" % (feito["conversa"], feito["copia"]))
        self.lembra_da_palavra()
        return "o bridge quebrou (%s); a cópia da conversa %s: %s" % (erro, feito["conversa"], feito["copia"])

    def apagar_conversas(self):
        try:
            estados = [estado for estado, _ in self.do_bridge()]
            retomada = crew.module("crew_retomada")
            conversas, pasta = retomada.conversas_do_worker(self.meta()), retomada.pasta_das_conversas(self.meta())
            projeto = self.projeto_do_claude()
        except (OSError, ValueError, KeyError):
            return
        for caminho in estados + conversas + self.processos_do_claude():
            os.remove(caminho)
        crew.module("crew_pasta").apagar(projeto, tolerante=True)
        try:
            os.rmdir(pasta)
        except OSError:
            return

    def processos_do_claude(self):
        achados = []
        for caminho in glob.glob(os.path.join(os.path.expanduser("~"), ".claude", "sessions", "*.json")):
            if cwd_do(caminho) == self.meta()["worktree"]:
                achados += [caminho] + glob.glob(caminho[:-len(".json")] + ".*.key")
        return achados

    def passo(self, nome, funcao):
        try:
            detalhe, ok = funcao(), True
        except (Fail, OSError, ValueError, KeyError, subprocess.SubprocessError) as erro:
            detalhe, ok = str(getattr(erro, "error", erro)), False
        self.passos.append(dict(nome=nome, ok=ok, detalhe=detalhe))
        return ok

    def limpar(self):
        self.parar_batida.set()
        try:
            self.crew_py("close", self.nome, "--force")
        except (Fail, OSError, ValueError):
            pass
        if self.servidor:
            self.parar_servidor()
        crew.module("crew_pasta").apagar(os.path.join(os.path.expanduser("~"), "worktrees", "Drill-" + self.tarefa), tolerante=True)
        self.apagar_conversas()
        crew.module("crew_pasta").apagar(self.pasta, tolerante=True)


SEQUENCIA = (
    ("preparar a sessão descartável", "preparar"),
    ("abrir o Worker de teste", "abrir_worker"),
    ("o Worker guarda uma palavra", "guardar_palavra"),
    ("matar o Pi no meio de um comando", "matar_pi"),
    ("fechar o painel", "fechar_painel"),
    ("reiniciar o Herdr", "reiniciar_herdr"),
    ("cópia da conversa depois do bridge quebrado", "quebrar_bridge"),
)


def drill(a):
    prova = Drill(a.model)
    try:
        for nome, metodo in SEQUENCIA:
            if not prova.passo(nome, getattr(prova, metodo)):
                break
    finally:
        prova.limpar()
    return dict(ok=len(prova.passos) == len(SEQUENCIA) and all(p["ok"] for p in prova.passos), sessao=prova.sessao, copia=prova.copia, passos=prova.passos)


def comando(a):
    relatorio = drill(a)
    if not relatorio["ok"]:
        raise Fail("drill", "; ".join("%s: %s" % (p["nome"], p["detalhe"] if not p["ok"] else "ok") for p in relatorio["passos"]))
    return relatorio


def registrar(sub):
    s = sub.add_parser("drill", help="prove the Retomada with real Herdr and Pi: in a disposable Herdr session, open a test worker, drop it every way and check it comes back")
    s.add_argument("--model", help="provider/id:thinking of the test worker (default: %s)" % MODELO)
    s.set_defaults(fn=comando)
