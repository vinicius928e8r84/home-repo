#!/usr/bin/env python3
import http.client, json, os, subprocess, sys, tempfile, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

AQUI = Path(__file__).resolve().parent
A, B = "chave-falsa-AAAAAAAAAAAAAAAA", "chave-falsa-BBBBBBBBBBBBBBBB"


def api(vistos, destino=None, espera=0.0):
    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            vistos.append(self.headers.get("Authorization"))
            time.sleep(espera)
            self.send_response(302 if destino else 200)
            if destino:
                self.send_header("Location", destino + self.path)
            self.end_headers()
            self.wfile.write(b"[]")

        def log_message(self, *args):
            pass

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % s.server_port


def subir(env, base, *extra):
    ambiente = dict(os.environ, HOSTINGER_ENV=str(env), HOSTINGER_API_BASE=base)
    p = subprocess.Popen([sys.executable, "-I", str(AQUI / "ligar_hostinger.py"), "--host", "127.0.0.1", "--porta", "0", *extra], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env=ambiente)
    _, _, host, caminho = p.stdout.readline().strip().split("/")
    return p, host, caminho


def postar(host, caminho, chave, **cabecalhos):
    c = http.client.HTTPConnection(host, timeout=15)
    try:
        c.request("POST", "/" + caminho + "/ligar", json.dumps({"chave": chave}), {k.replace("_", "-"): v for k, v in cabecalhos.items()})
        r = c.getresponse()
        return r.status, r.read().decode()
    except (OSError, http.client.HTTPException) as erro:
        return type(erro).__name__, ""


def duas_gravacoes(pasta):
    env, res = pasta / "a" / "h.env", {}
    p, host, cam = subir(env, api([], espera=0.1))
    fios = [threading.Thread(target=lambda k=k: res.update({k: postar(host, cam, k, Origin="http://" + host)})) for k in (A, B)]
    for f in fios:
        f.start()
        time.sleep(0.05)
    for f in fios:
        f.join()
    p.wait(10)
    print("1 duas chaves quase juntas:", res[A], res[B], "| ficou gravada a", "segunda" if B in env.read_text() else "primeira")


def quem_grava(pasta):
    env = pasta / "b" / "h.env"
    p, host, cam = subir(env, api([]), "--https")
    print("2 sem caminho:", postar(host, "errado", A, Origin="http://" + host)[0], "| sem Origin:", postar(host, cam, A)[0], "| outro site:", postar(host, cam, A, Origin="http://evil.example")[0],
          "| Origin null:", postar(host, cam, A, Origin="null")[0], "| cross-site:", postar(host, cam, A, Origin="http://" + host, Sec_Fetch_Site="cross-site")[0], "| gravou:", env.exists())
    print("2 cliente que nao e navegador, com o link e Host/Origin inventados:", postar(host, cam, A, Host="qualquer.example", Origin="https://qualquer.example"), "| gravou:", env.exists())
    p.wait(10)
    print("2 saida do servidor contem a chave:", A in p.stdout.read())


def redireciona(pasta):
    alheio = []
    codigo = "import sys; sys.path.insert(0, %r); import hostinger_token as h; h.ler(%r, '/x')" % (str(AQUI), A)
    subprocess.run([sys.executable, "-I", "-c", codigo], env=dict(os.environ, HOSTINGER_API_BASE=api([], api(alheio)), HOSTINGER_ENV=str(pasta / "x")), check=False)
    print("3 script de terminal, outro servidor recebeu a chave no redirecionamento:", alheio == ["Bearer " + A])


def modo(pasta):
    env = pasta / "c" / "h.env"
    env.parent.mkdir()
    sobra = Path(str(env) + ".novo")
    sobra.write_text("")
    sobra.chmod(0o644)
    p, host, cam = subir(env, api([]))
    postar(host, cam, A, Origin="http://" + host)
    p.wait(10)
    print("4 com sobra .novo em 644, o arquivo final fica em:", oct(env.stat().st_mode)[-3:])


def sem_permissao(pasta):
    (pasta / "d").write_text("")
    p, host, cam = subir(pasta / "d" / "h.env", api([]))
    print("5 pasta impossivel de gravar, resposta:", postar(host, cam, A, Origin="http://" + host))
    p.kill()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        for prova in (duas_gravacoes, quem_grava, redireciona, modo, sem_permissao):
            prova(Path(t))
    sys.stdout.flush()
    os._exit(0)
