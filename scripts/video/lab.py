import argparse
import html
import json
import os
import subprocess
import sys

from scripts.video.conferir import solta
from scripts.video.conferir.base import ErroDeConferencia, mmss

FOLGA_S = 0.3
USO = "python -m scripts.video.lab"
ESTILO = (
    "body{font:16px system-ui;margin:0;background:#111;color:#eee}main{max-width:760px;margin:0 auto;padding:16px 20px}"
    ".fala{background:#1b1b1b;border-radius:8px;padding:12px 16px;margin:12px 0}.texto{font-size:20px;margin:8px 0}"
    "audio{width:100%}button{font:inherit;padding:10px 16px;margin:4px 6px 4px 0;border-radius:6px;border:0;cursor:pointer}"
    ".volta{background:#2a7}.fora{background:#555;color:#eee}.nav{background:#222;color:#bbb}textarea{width:100%;height:60vh;font:14px monospace}"
)
SCRIPT = """const ids = JSON.parse(document.querySelector('[data-voto-itens]').dataset.votoItens);
const votos = {};
let atual = 0;
const el = id => document.getElementById(id);
function mostrar() {
  document.querySelectorAll('.fala').forEach((f, i) => { f.hidden = i !== atual; });
  el('progresso').textContent = `Fala ${atual + 1} de ${ids.length}`;
  el('voto-atual').textContent = votos[ids[atual]] ? `Voto: ${votos[ids[atual]]}` : 'Sem voto ainda';
  el('anterior').disabled = atual === 0;
  el('proxima').disabled = atual === ids.length - 1;
}
function resumo() {
  el('fim').hidden = false;
  el('fim').querySelector('textarea').value = ids.map(id => `${id}: ${votos[id] || 'sem voto'}`).join('\\n');
}
document.querySelectorAll('[data-voto-opcao]').forEach(b => b.onclick = () => {
  votos[ids[atual]] = b.dataset.votoOpcao;
  if (Object.keys(votos).length === ids.length) resumo();
  if (atual < ids.length - 1) atual += 1;
  mostrar();
});
el('anterior').onclick = () => { atual -= 1; mostrar(); };
el('proxima').onclick = () => { atual += 1; mostrar(); };
el('concluir').onclick = resumo;
mostrar();
"""


def identificador(d):
    return d.get("id") or f"{d['fonte'].rsplit('_', 1)[-1]}-{int(d['de'] * 10)}"


def cena_da(d):
    return f"cena {d['cena']}" if d.get("cena") else "cena a decidir"


def ficha(d, ident):
    nota = f"<p>Na edição, no lugar: {html.escape(d['nota'])}</p>" if d.get("nota") else ""
    return (
        f'<section class="fala" hidden><h3>{html.escape(ident)} · {mmss(d["de"])}–{mmss(d["ate"])} no original · {cena_da(d)}</h3>'
        f'<audio controls preload="none" src="audio/{html.escape(ident)}.mp3"></audio>'
        f'<p class="texto">{html.escape(d["texto"])}</p>'
        f"<p>Saiu porque ({html.escape(d['quem'])} decidiu): {html.escape(d['motivo'])}</p>{nota}</section>"
    )


def pagina(titulo, decisoes):
    ids = [identificador(d) for d in decisoes]
    itens = html.escape(json.dumps(ids, ensure_ascii=False), quote=True)
    fichas = "".join(ficha(d, i) for d, i in zip(decisoes, ids))
    return (
        f'<!doctype html><html lang="pt-BR"><meta charset="utf-8"><meta name="viewport" content="width=device-width">'
        f"<title>{html.escape(titulo)}</title><style>{ESTILO}</style><main>"
        f"<h1>{html.escape(titulo)}</h1><p>Falas que ficaram de fora. Ouça, e puxe de volta a que quiser; quem não puxa fica fora.</p>"
        f'<p id="progresso"></p><div id="voto" data-voto-itens="{itens}">{fichas}'
        '<p id="voto-atual"></p><button class="volta" data-voto-opcao="volta">Puxar de volta</button>'
        '<button class="fora" data-voto-opcao="fora">Continua fora</button></div>'
        '<p><button class="nav" id="anterior">← Anterior</button><button class="nav" id="proxima">Próxima →</button>'
        '<button class="nav" id="concluir" data-voto-concluir>Ver o resumo</button></p>'
        '<section id="fim" hidden><h2>Resumo para copiar e mandar</h2><textarea data-voto-resumo readonly></textarea></section>'
        f"</main><script>{SCRIPT}</script></html>\n"
    )


def comando_de_corte(origem, de, ate, destino):
    inicio = max(0.0, de - FOLGA_S)
    return [
        "nice", "-n", "19", "ffmpeg", "-hide_banner", "-loglevel", "error", "-nostdin", "-y", "-threads", "2",
        "-ss", f"{inicio:.3f}", "-t", f"{ate + FOLGA_S - inicio:.3f}", "-i", str(origem),
        "-vn", "-ac", "1", "-c:a", "libmp3lame", "-q:a", "4", str(destino),
    ]


def origem_do_som(raiz, d):
    return os.path.join(raiz, "trabalho", "fontes", d["fonte"], "mic48k.wav")


def cortar_falas(raiz, decisoes, pasta):
    os.makedirs(pasta, exist_ok=True)
    for d in decisoes:
        origem = origem_do_som(raiz, d)
        if not os.path.isfile(origem):
            raise ErroDeConferencia(f"não achei o som {origem} da fala {identificador(d)}")
        subprocess.run(comando_de_corte(origem, d["de"], d["ate"], os.path.join(pasta, f"{identificador(d)}.mp3")), check=True)


def falas_que_saem(decisoes):
    defeitos = solta.defeitos_das_decisoes(decisoes)
    if defeitos:
        raise ErroDeConferencia("decisão incompleta, a fala não entra no lab sem motivo registrado:\n" + "\n".join(defeitos))
    saem = [d for d in decisoes if d["decisao"] == "sai"]
    ids = [identificador(d) for d in saem]
    if len(set(ids)) != len(ids):
        raise ErroDeConferencia("duas falas com o mesmo id no lab")
    return saem


def gerar(arquivo_de_decisoes, raiz, saida, titulo):
    saem = falas_que_saem(solta.ler_decisoes(arquivo_de_decisoes))
    if not saem:
        raise ErroDeConferencia("nenhuma fala saiu: o lab fica vazio")
    cortar_falas(raiz, saem, os.path.join(saida, "audio"))
    destino = os.path.join(saida, "index.html")
    with open(destino, "w", encoding="utf-8") as arquivo:
        arquivo.write(pagina(titulo, saem))
    return destino, len(saem)


def main(argv=None):
    p = argparse.ArgumentParser(prog=USO, description="gera o lab: página estática com as falas que ficaram de fora, para ouvir e puxar de volta")
    p.add_argument("decisoes", help="JSON das decisões das falas soltas (as marcadas sai entram no lab)")
    p.add_argument("--raiz", default=".", help="pasta de trabalho do montar (trabalho/fontes/<gravação>/mic48k.wav)")
    p.add_argument("--saida", required=True, help="pasta onde escrever index.html e audio/")
    p.add_argument("--titulo", default="Lab das falas que ficaram de fora")
    args = p.parse_args(argv)
    try:
        destino, total = gerar(args.decisoes, args.raiz, args.saida, args.titulo)
    except (ErroDeConferencia, subprocess.CalledProcessError, OSError) as erro:
        sys.stderr.write(f"lab: {erro}\n")
        return 2
    sys.stdout.write(f"lab: {total} falas em {destino}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
