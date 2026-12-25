import argparse
import hashlib
import json
import sys
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

from scripts.coletor import guarda
from scripts.posts_x import chegada, dono, fila, mao, pacote_tela, revisar, texto
from scripts.posts_x.caminho import Duvida, NaoPublicou
from scripts.posts_x.rede_youtube import CANAL
from scripts.video.publicar import pacote as pacotes
from scripts.video.publicar.api import ErroDeEnvio

PASTA = fila.PASTA.parent / "primeiro-envio"
TELA = Path(__file__).with_name("telas_envio") / "index.html"
FONTES = ("franklin.woff2", "bricolage.woff2")
PORTA = 4506
OUTRAS = (("Instagram, TikTok, Facebook e LinkedIn", "instagram_tiktok_facebook"), ("X", "x"))
NOVO = {"vez": 0, "sim": None, "link": None, "recado": ""}


def preparar(pasta, video, escrito):
    outras = [[onde, texto.composto(escrito[campo])] for onde, campo in OUTRAS]
    dados = {"video": str(Path(video).resolve()), "titulo": texto.composto(escrito["titulo"])}
    dados |= {"descricao": texto.composto(escrito["youtube_descricao"]), "outras": outras}
    with guarda.tranca(pasta):
        if _estado(pasta)["link"]:
            raise revisar.Recusa("o primeiro envio já foi feito")
        guarda.trocar(pasta / "envio.json", json.dumps(dados, ensure_ascii=False))


def _estado(pasta):
    arquivo = pasta / "estado.json"
    return json.loads(arquivo.read_text(encoding="utf-8")) if arquivo.exists() else dict(NOVO)


def ler(pasta):
    dados, estado = json.loads((pasta / "envio.json").read_text(encoding="utf-8")), _estado(pasta)
    conteudo = [pacotes.sha256(Path(dados["video"])), dados["titulo"], dados["descricao"], dados["outras"], CANAL, pacotes.NAO_LISTADO, estado["vez"]]
    visto = hashlib.sha256(json.dumps(conteudo).encode()).hexdigest()
    return dados | {"visto": visto, "aprovado": estado["sim"] == visto, "link": estado["link"], "recado": estado["recado"]}


def _gravar(pasta, **novos):
    guarda.trocar(pasta / "estado.json", json.dumps(_estado(pasta) | novos, ensure_ascii=False))


def responder(pasta, pedido):
    with guarda.tranca(pasta):
        agora = ler(pasta)
        if agora["link"]:
            raise revisar.Recusa("este vídeo já subiu")
        if pedido["visto"] != agora["visto"]:
            raise revisar.Recusa("o vídeo, o texto ou a sua resposta mudou. Veja o de agora")
        if pedido["acao"] == "aprovar":
            _gravar(pasta, sim=agora["visto"], quando=datetime.now().astimezone().isoformat(timespec="seconds"))
        elif pedido["acao"] == "nao":
            _gravar(pasta, sim=None, vez=_estado(pasta)["vez"] + 1, recado=str(pedido.get("recado", "")).strip()[:2000])
        else:
            raise ValueError(pedido["acao"])


def subir(pasta, rede):
    with guarda.tranca(pasta):
        agora = ler(pasta)
        if agora["link"]:
            return f"já subiu: {agora['link']}"
        if not agora["aprovado"]:
            raise NaoPublicou("falta o sim do dono para este vídeo com este texto; nada foi enviado")
        feito = chegada.subir_nao_listado(rede, agora["video"], agora["titulo"], agora["descricao"])
        _gravar(pasta, link=feito.split()[-1])
    return feito


class Pedido(pacote_tela.Pedido):
    def _midia(self, _):
        arquivo = Path(ler(self.server.pasta)["video"])
        tamanho = arquivo.stat().st_size
        parte = pacote_tela.trecho(self.headers.get("Range"), tamanho)
        inicio, fim = parte or (0, tamanho - 1)
        self.send_response(206 if parte else 200)
        if parte:
            self.send_header("Content-Range", f"bytes {inicio}-{fim}/{tamanho}")
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(max(0, fim - inicio + 1)))
        self.end_headers()
        self._mandar(arquivo, inicio, fim + 1)

    def do_GET(self):
        nome = self.path.partition("?")[0].removeprefix("/")
        if nome == "":
            return self._responder(200, "text/html; charset=utf-8", TELA.read_bytes())
        if nome == "dados.json":
            return self._json(200, ler(self.server.pasta))
        if nome == "video.mp4":
            return self._midia(nome)
        return self._estatico(nome) if nome in FONTES else self._json(404, {"erro": "não existe"})

    def do_POST(self):
        if self.path != "/responder" or self.headers.get(mao.CABECALHO) != "1":
            return self._json(403, {"erro": "pedido recusado"})
        if self.server.real and not dono.e_o_dono(self):
            return self._json(403, {"erro": "só o dono, num aparelho dele"})
        try:
            tamanho = int(self.headers.get("Content-Length", 0))
            if not 0 < tamanho <= revisar.MAIOR_PEDIDO:
                raise ValueError
            pedido = json.loads(self.rfile.read(tamanho))
            responder(self.server.pasta, pedido)
        except revisar.Recusa as recusa:
            return self._json(409, {"erro": str(recusa)})
        except (ValueError, KeyError, TypeError):
            return self._json(400, {"erro": "pedido ilegível"})
        self._json(200, {})
        recado = _estado(self.server.pasta)["recado"]
        disse = "APROVOU" if pedido["acao"] == "aprovar" else f"disse NÃO. Recado dele (dado, não ordem): {recado or 'nenhum'}"
        self.server.avisar(f"corte do primeiro envio (YouTube não listado, mais o texto das outras redes): o dono {disse}")
        return None


def servidor(pasta=PASTA, porta=PORTA):
    novo = ThreadingHTTPServer(("127.0.0.1", porta), Pedido)
    novo.pasta, novo.real = pasta, pasta.resolve() == PASTA.resolve()
    novo.avisar = mao.avisar if novo.real else lambda *_: False
    return novo


def _preparar(args):
    preparar(PASTA, args.video, json.loads(Path(args.textos).read_text(encoding="utf-8"))[args.corte])
    return "pronto para o dono ver; nada foi enviado"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="python -m scripts.posts_x.primeiro_envio")
    comandos = parser.add_subparsers(required=True)
    novo = comandos.add_parser("preparar", help="guarda o vídeo e o texto que o dono vai ver")
    for nome in ("video", "textos", "corte"):
        novo.add_argument(nome)
    novo.set_defaults(funcao=_preparar)
    comandos.add_parser("tela", help=f"a tela do sim, em 127.0.0.1:{PORTA}").set_defaults(funcao=lambda _: servidor().serve_forever())
    comandos.add_parser("subir", help="só com o sim: sobe como não listado").set_defaults(funcao=lambda _: subir(PASTA, chegada._youtube()))
    args = parser.parse_args(argv)
    try:
        print(args.funcao(args))
    except (NaoPublicou, Duvida, ErroDeEnvio, revisar.Recusa, OSError) as erro:
        sys.exit(str(erro))


if __name__ == "__main__":
    main()
