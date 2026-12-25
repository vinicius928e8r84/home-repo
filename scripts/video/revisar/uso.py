import argparse
import os
import subprocess
import sys
from pathlib import Path

from scripts.video.montar import previa
from scripts.video.revisar import conferencia, entrada, feedback, gerar, ia, levar, medidas, notas, padrao

USO = "python -m scripts.video revisar"
LAVISH = ["npx", "-y", "lavish-axi"]
SERVIDOR_DO_CHIEF = {
    "LAVISH_AXI_PORT": "4388",
    "LAVISH_AXI_STATE_DIR": os.path.expanduser("~/home-repo/state/crew/_mesa/lavish"),
    "LAVISH_AXI_NO_OPEN": "1",
    "LAVISH_AXI_IDLE_TIMEOUT_MS": "off",
    "LAVISH_AXI_DISCONNECT_GRACE_MS": "off",
    "LAVISH_AXI_TELEMETRY": "0",
}
OUVIDOS = ("ouvido-conferir.json", "ouvido.json")


def construir_parser():
    p = argparse.ArgumentParser(prog=USO, description="Escreve a página de revisão de um vídeo (notas no segundo e no quadro exatos) e a abre no Lavish")
    p.add_argument("video", help="o mp4 a rever")
    p.add_argument("--antes", help="a versão anterior do mesmo vídeo, para o botão antigo/novo no mesmo tempo")
    p.add_argument("--notas", help="notas já escritas: o JSON que a página exporta, ou um .md com itens numerados ('3. 1:07–1:09 texto')")
    p.add_argument("--ia", help="as notas do revisor por IA (JSON com t, o_que, conserto, gravidade, tipo): entram as 20 mais graves, marcadas IA, para o dono confirmar ou apagar")
    p.add_argument("--medidas", help="o JSON das checagens que mediram notas herdadas como consertadas ([{tipo: folga|aceleracao|visual|gosto, t: segundos na versão nova, consertada: true, medida: \"pausa 0,11 s, alvo 0,15\"}]): essas notas vão para a caixa fechada 'consertadas (medido)' e não contam; sem o arquivo, todas ficam abertas")
    p.add_argument("--palavras", help="a transcrição por palavra do vídeo: o JSON do conferir --ouvido, ou a lista {s, e, w} (padrão: trabalho/<nome>/ouvido-conferir.json)")
    p.add_argument("--conferir", nargs="+", help="o JSON do conferir --saida deste vídeo (um ou mais, um por grupo); as falhas saem no resumo do terminal, para o chief; a página do dono não as mostra (pedido do dono, 21/12) (padrão: trabalho/<nome>/conferir*.json)")
    p.add_argument("--legendas", help="o legendas.ass do montar: dá as cenas (padrão: trabalho/<nome>/legendas.ass ao lado do vídeo)")
    p.add_argument("--pasta", help="onde escrever a página, ou onde ela está para o --guardar (padrão: .lavish/revisar-<nome>/)")
    p.add_argument("--guardar", action="store_true", help="não gera página: guarda as notas que o dono mandou (estado do Lavish) em retro-respostas/feedback-dono-<parte>-<versão>-<data>.md")
    p.add_argument("--guardar-de", help="como --guardar, mas lê o texto das notas deste arquivo ('-' é a entrada padrão), para quando o Lavish não estava ligado")
    p.add_argument("--sem-abrir", action="store_true", help="só escreve a página; não chama o lavish-axi")
    return p


def trabalho_de(video):
    return Path(video).parent / "trabalho" / Path(video).stem


def legendas_de(args):
    if args.legendas:
        return args.legendas
    vizinha = trabalho_de(previa.sem_sufixo(args.video)) / "legendas.ass"
    return str(vizinha) if vizinha.is_file() else None


def palavras_de(args):
    if args.palavras:
        return args.palavras
    achadas = [trabalho_de(args.video) / nome for nome in OUVIDOS if (trabalho_de(args.video) / nome).is_file()]
    return str(achadas[0]) if achadas else None


def conferir_de(args):
    return args.conferir or conferencia.achar(trabalho_de(args.video))


def herdadas_de(args):
    if not args.antes:
        return None
    _, n = padrao.versao_de(args.antes)
    return f"v{n}" if n is not None else Path(args.antes).stem


def notas_de(args, duracao, palavras, cenas):
    lidas, sem_lugar = [], []
    if args.notas and not args.antes:
        lidas = notas.ler(args.notas, duracao, palavras, cenas)
    elif args.notas:
        antes = entrada.sondar(args.antes)["duracao"]
        velhas = notas.ler(args.notas, antes, (), ())
        lidas, sem_lugar = levar.levar(velhas, levar.lista_de(args.antes, antes), levar.lista_de(args.video, duracao), herdadas_de(args))
    return lidas + (ia.ler(args.ia, duracao) if args.ia else []), sem_lugar


def conteudo_de(args, duracao):
    legendas, ouvido = legendas_de(args), palavras_de(args)
    blocos = entrada.ler_legendas(legendas) if legendas else []
    if not ouvido and not blocos:
        raise entrada.ErroDeRevisao("revisar precisa de --palavras (o JSON do conferir --ouvido) ou de --legendas (o legendas.ass do montar)")
    palavras = entrada.ler_palavras(ouvido) if ouvido else entrada.palavras_das_legendas(blocos)
    palavras = [p for p in palavras if p["s"] <= duracao]
    cenas = entrada.cenas_das_legendas(blocos)
    lidas, sem_lugar = notas_de(args, duracao, palavras, cenas)
    lidas = medidas.anotar(lidas, medidas.ler(args.medidas) if args.medidas else ())
    return {
        "cenas": cenas,
        "palavras": palavras,
        "fonte_das_palavras": "conferir" if ouvido else "legendas",
        "notas": lidas,
        "sem_lugar": sem_lugar,
        "notas_arquivo": Path(args.notas).name if args.notas else None,
        "conferir": conferencia.ler(conferir_de(args), args.video),
        "rascunho": previa.e_rascunho(args.video),
    }


def gerar_pagina(args):
    ausentes = [a for a in (args.video, args.antes, args.notas, args.ia, args.palavras, args.legendas, args.medidas, *(args.conferir or ())) if a and not os.path.isfile(a)]
    if ausentes:
        raise entrada.ErroDeRevisao(f"o arquivo {ausentes[0]} não existe")
    video = {"arquivo": args.video, **entrada.sondar(args.video)}
    dados = gerar.montar_dados(video, args.antes, conteudo_de(args, video["duracao"]))
    pasta = args.pasta or os.path.join(".lavish", f"revisar-{dados['nome']}")
    html, feitos = gerar.escrever(pasta, dados, args.video, args.antes)
    return html, dados, feitos


def resumo(html, dados, feitos):
    video = dados["video"]
    sem_hora = sum(1 for n in dados["notas"] if n["t"] is None)
    linhas = [f"página: {html}",
              f"vídeo: {dados['arquivo']}, {video['duracao']:.1f} s, {video['quadros']} quadros a {video['fps']:g} por segundo",
              f"{len(dados['palavras'])} palavras (do {dados['fonte_das_palavras']}), {len(dados['cenas'])} cenas",
              f"{len(dados['notas'])} notas de partida, {sem_hora} sem hora (valem para o vídeo inteiro), {sum(1 for n in dados['notas'] if n['ia'])} da IA, {len(dados['sem_lugar'])} sem lugar na versão nova",
              resumo_das_medidas(dados["notas"]),
              resumo_do_conferir(dados.get("conferir"))]
    linhas += [f"{nome}: {como}" for nome, como in feitos.items()]
    return "\n".join(linhas)


def resumo_das_medidas(notas):
    abertas = [n for n in notas if not medidas.fechada(n)]
    por_tipo = ", ".join(f"{sum(1 for n in abertas if n['tipo'] == t)} {t}" for t in medidas.TIPOS)
    return f"{len(abertas)} abertas no topo ({por_tipo}; {sum(1 for n in abertas if n['origem'] == 'nova')} novas), {len(notas) - len(abertas)} consertadas (medido) na caixa fechada"


def resumo_do_conferir(conferir):
    if conferir is None:
        return "conferir: nenhum relatório (passe --conferir; a entrega recusa sem ele)"
    linhas = [f"conferir: {len(conferir['falhas'])} reprovadas de {conferir['medidos']} ({', '.join(conferir['arquivos'])}); só as do rascunho vão para a página do dono"]
    return "\n".join(linhas + [f"  - {f['grupo']} · {f['nome']}: {f['texto']}" for f in conferir["falhas"]])


def ambiente_do_lavish():
    ambiente = dict(os.environ)
    for chave, valor in SERVIDOR_DO_CHIEF.items():
        ambiente.setdefault(chave, valor)
    return ambiente


def abrir(html):
    try:
        return subprocess.run([*LAVISH, str(Path(html).resolve())], check=False, env=ambiente_do_lavish()).returncode
    except OSError as erro:
        sys.stderr.write(f"revisar: não consegui chamar o lavish-axi ({erro}); a página está em {html}\n")
        return 2


def guardar_notas(args):
    if args.guardar_de:
        texto = sys.stdin.read() if args.guardar_de == "-" else Path(args.guardar_de).read_text(encoding="utf-8")
        return feedback.guardar_texto(args.video, texto)
    return feedback.guardar(args.video, pasta=args.pasta)


def guardar_as_da_versao_anterior(args):
    if padrao.notas_da_versao(*padrao.versao_de(args.antes)) is not None:
        return
    try:
        alvo = feedback.guardar(args.antes)
    except entrada.ErroDeRevisao:
        return
    sys.stdout.write(f"notas da versão anterior guardadas em {alvo}\n")


def main(argv):
    args = construir_parser().parse_args(argv)
    try:
        if args.guardar or args.guardar_de:
            sys.stdout.write(f"notas guardadas em {guardar_notas(args)}\n")
            return 0
        if args.antes:
            guardar_as_da_versao_anterior(args)
        html, dados, feitos = gerar_pagina(args)
    except entrada.ErroDeRevisao as erro:
        sys.stderr.write(f"revisar: {erro}\n")
        return 2
    sys.stdout.write(resumo(html, dados, feitos) + "\n")
    sys.stdout.flush()
    return 0 if args.sem_abrir else abrir(html)
