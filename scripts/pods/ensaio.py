import http.server
import json
import os
import re
import subprocess
import sys
import threading

DOCKER = ["sudo", "-n", "docker"]
CONTAINER = "ensaio-pods"
PORTA_SSH = 22922


def resposta_da_ia(pedido):
    usuario = json.dumps([m for m in pedido["messages"] if m["role"] == "user"])
    brief = re.search(r"(/[\w./-]+)/brief\.md", usuario)
    if brief and not any(m["role"] == "tool" for m in pedido["messages"]):
        comando = ("sleep 5; date > ENSAIO.txt && git add ENSAIO.txt && git commit -q --no-verify -m 'ensaio do pod' && echo sobra > SOBRA.txt && "
                   "printf '**Resultado**: feito, ensaio\\n' > %s/report.md" % brief.group(1))
        chamada = dict(index=0, id="c1", type="function", function=dict(name="bash", arguments=json.dumps(dict(command=comando))))
        return dict(role="assistant", tool_calls=[chamada]), "tool_calls"
    return dict(role="assistant", content="pronto"), "stop"


class IaFalsa(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        delta, motivo = resposta_da_ia(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for escolha in (dict(index=0, delta=delta, finish_reason=None), dict(index=0, delta={}, finish_reason=motivo)):
            self.wfile.write(("data: %s\n\n" % json.dumps(dict(id="x", object="chat.completion.chunk", created=1, model="ia", choices=[escolha]))).encode())
        self.wfile.write(b"data: [DONE]\n\n")

    def log_message(self, *_):
        pass


class RunpodFalsa(http.server.BaseHTTPRequestHandler):
    pods, pedidos = {}, []

    def responder(self, status, corpo=None):
        self.send_response(status)
        self.end_headers()
        self.wfile.write(json.dumps(corpo).encode() if corpo is not None else b"")

    def do_GET(self):
        if "catalog" in self.path:
            return self.responder(200, dict(cpus=[dict(id="cpu3c", price=dict(securePerVcpu=0.03))]))
        if "balance" in self.path:
            return self.responder(200, dict(balanceAmount=10))
        if self.path == "/v2/pods":
            return self.responder(200, dict(pods=list(self.pods.values())))
        pod = self.pods.get(self.path.rsplit("/", 1)[1])
        return self.responder(200, pod) if pod else self.responder(404, {})

    def do_POST(self):
        corpo = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        unica = self.headers["Idempotency-Key"]
        if unica not in self.pods:
            self.pedidos.append(corpo)
            subir_container(corpo)
            self.pods[unica] = dict(id=unica, name=corpo["name"], status="RUNNING", ssh=dict(direct=dict(host="127.0.0.1", port=PORTA_SSH)))
        self.responder(201, self.pods[unica])

    def do_DELETE(self):
        self.pods.pop(self.path.rsplit("/", 1)[1], None)
        derrubar_container()
        self.responder(204)

    def log_message(self, *_):
        pass


def subir_container(corpo):
    ambiente = [x for chave, valor in corpo["env"].items() for x in ("-e", "%s=%s" % (chave, valor))]
    subprocess.run(DOCKER + ["run", "-d", "--name", CONTAINER, "--cpus", "2", "--memory", "2500m", "-p", "127.0.0.1:%d:22" % PORTA_SSH, *ambiente,
                             "--entrypoint", corpo["entrypoint"][0], corpo["image"], *corpo["entrypoint"][1:], *corpo["cmd"]], check=True, stdout=subprocess.DEVNULL)


def derrubar_container():
    subprocess.run(DOCKER + ["rm", "-f", CONTAINER], check=False, capture_output=True)


def servir(classe, porta):
    servidor = http.server.ThreadingHTTPServer(("127.0.0.1", porta), classe)
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    return servidor


if __name__ == "__main__":
    servir(IaFalsa if sys.argv[1] == "ia" else RunpodFalsa, int(sys.argv[2]))
    print("no ar", os.getpid(), flush=True)
    threading.Event().wait()
