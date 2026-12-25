import argparse
import json
import os
import re
import sys

from scripts import pessoal
from scripts.video import comentarios_lavish, regras

USO = "python -m scripts.video.comentarios"
CANDIDATAS = "videos/comentarios"
POR_ARQUIVO = 8
ESTADOS = ("candidata", "promovida", "decisao-de-conteudo")
FONTE = ("sessao", "uid", "hora")
LETRAS_DO_TRECHO = 140
LETRAS_DO_TEXTO = 800
MENSAGEM_LIVRE = "mensagem-livre"
CONTEXTO = re.compile(r"\n\s*Context data:.*$", re.S)


def nome_da_sessao(pagina, caminho):
    base = pagina or caminho
    return re.sub(r"[^a-z0-9]+", "-", os.path.splitext(os.path.basename(base))[0].lower()).strip("-")


def texto_do_dono(prompt):
    return CONTEXTO.sub("", prompt).strip()[:LETRAS_DO_TEXTO]


def candidata(sessao, etapa, ordem, comentario):
    return {
        "id": f"{sessao}-{ordem:02d}",
        "etapa": etapa,
        "estado": "candidata",
        "texto": texto_do_dono(comentario["prompt"]),
        "trecho": comentario["text"][:LETRAS_DO_TRECHO],
        "fonte": {"sessao": sessao, "uid": comentario["uid"] or MENSAGEM_LIVRE, "hora": comentario["hora"]},
    }


def candidatas_da_sessao(texto, caminho, etapa):
    pagina, comentarios = comentarios_lavish.ler_sessao(texto)
    sessao = nome_da_sessao(pagina, caminho)
    return sessao, [candidata(sessao, etapa, n, c) for n, c in enumerate(comentarios, 1) if texto_do_dono(c["prompt"])]


def erros_da_candidata(item, regras_existentes):
    onde = item.get("id", "?")
    fonte = item.get("fonte")
    erros = []
    if not isinstance(fonte, dict) or any(not str(fonte.get(c, "")).strip() for c in FONTE):
        erros.append(f"{onde}: sem fonte (precisa de {', '.join(FONTE)}): o comentário não se acha na sessão")
    if not re.search(r"-\d+$", str(item.get("id"))):
        erros.append(f"{onde}: id sem o número do comentário no fim (<sessão>-<nn>)")
    if not isinstance(item.get("texto"), str) or not item["texto"].strip():
        erros.append(f"{onde}: sem o texto do dono")
    if item.get("etapa") not in regras.ETAPAS:
        erros.append(f"{onde}: etapa {item.get('etapa')!r} fora de {', '.join(regras.ETAPAS)}")
    if item.get("estado") not in ESTADOS:
        erros.append(f"{onde}: estado {item.get('estado')!r} fora de {', '.join(ESTADOS)}")
    if item.get("estado") == "promovida" and item.get("regra") not in regras_existentes:
        erros.append(f"{onde}: promovida para a regra {item.get('regra')!r}, que não está em docs/video/regras")
    return erros


def erros_do_registro(itens, regras_existentes):
    erros = [e for item in itens for e in erros_da_candidata(item, regras_existentes)]
    ids = [item.get("id") for item in itens]
    return erros + [f"{i}: id repetido" for i in sorted({i for i in ids if ids.count(i) > 1}, key=str)]


def comentarios_sem_candidata(candidatas, esperadas):
    feitas = {c["id"] for c in candidatas if not erros_da_candidata(c, {c.get("regra")})}
    return [c["id"] for c in esperadas if c["id"] not in feitas]


def ler_registro(pasta):
    if not os.path.isdir(pasta):
        return []
    itens = []
    for nome in sorted(os.listdir(pasta)):
        if nome.endswith(".json"):
            with open(os.path.join(pasta, nome), encoding="utf-8") as arquivo:
                itens += json.load(arquivo)["candidatas"]
    return itens


def juntar(existentes, novas):
    por_id = {c["id"]: c for c in existentes}
    for nova in novas:
        por_id[nova["id"]] = {**nova, **{k: v for k, v in por_id.get(nova["id"], {}).items() if k in ("estado", "regra", "nota")}}
    return sorted(por_id.values(), key=lambda c: (c["fonte"]["sessao"], c["id"]))


def arquivo_da_candidata(item):
    ordem = int(item["id"].rsplit("-", 1)[1])
    return f"{item['fonte']['sessao']}-{(ordem - 1) // POR_ARQUIVO + 1}.json"


def escrever(pasta, itens):
    arquivos = {}
    for item in itens:
        arquivos.setdefault(arquivo_da_candidata(item), []).append(item)
    os.makedirs(pasta, exist_ok=True)
    for nome, grupo in arquivos.items():
        linhas = ",\n".join(" " + json.dumps(item, ensure_ascii=False) for item in grupo)
        with open(os.path.join(pasta, nome), "w", encoding="utf-8") as arquivo:
            arquivo.write('{"candidatas": [\n' + linhas + "\n]}\n")


def ids_das_regras():
    registro, _ = regras.carregar()
    return {r["id"] for r in registro["regras"]}


def pasta_das_candidatas():
    if not pessoal.pasta().is_dir():
        raise pessoal.Falta(f"falta a pasta pessoal {pessoal.pasta()}: os comentários do dono moram lá, fora deste repo")
    return str(pessoal.pasta() / CANDIDATAS)


def construir_parser():
    parser = argparse.ArgumentParser(prog=USO, description="Comentário do dono numa página de roteiro vira regra candidata (docs/video/travas/antes-tldraw-e-laco.md)")
    parser.add_argument("sessao", nargs="?", help="log da sessão do Lavish (~/.lavish-axi/ponte-<página>.log)")
    parser.add_argument("--etapa", default="roteiro", help="etapa da candidata (padrão: roteiro)")
    parser.add_argument("--saida", help=f"pasta das candidatas, um arquivo por sessão e por {POR_ARQUIVO} comentários (padrão: {CANDIDATAS} na pasta pessoal)")
    parser.add_argument("--conferir", action="store_true", help="não grava: reprova se algum comentário da sessão está sem candidata com fonte")
    parser.add_argument("--validar", action="store_true", help="confere o registro inteiro (fonte, etapa, estado, regra promovida)")
    return parser


def comando_validar(caminho):
    erros = erros_do_registro(ler_registro(caminho), ids_das_regras())
    for erro in erros:
        sys.stderr.write(f"comentarios: {erro}\n")
    sys.stdout.write(f"comentarios: registro {'reprovado' if erros else 'aprovado'} ({caminho})\n")
    return 1 if erros else 0


def comando_sessao(args):
    with open(args.sessao, encoding="utf-8") as arquivo:
        sessao, novas = candidatas_da_sessao(arquivo.read(), args.sessao, args.etapa)
    if args.conferir:
        faltam = comentarios_sem_candidata(ler_registro(args.saida), novas)
        for falta in faltam:
            sys.stderr.write(f"comentarios: {falta} sem candidata com fonte em {args.saida}\n")
        sys.stdout.write(f"comentarios: {len(novas) - len(faltam)} de {len(novas)} comentários de {sessao} têm candidata\n")
        return 1 if faltam else 0
    itens = juntar(ler_registro(args.saida), novas)
    erros = erros_do_registro(itens, ids_das_regras())
    for erro in erros:
        sys.stderr.write(f"comentarios: {erro}\n")
    if erros:
        return 1
    escrever(args.saida, itens)
    sys.stdout.write(f"comentarios: {len(novas)} candidatas de {sessao} em {args.saida} (total {len(itens)})\n")
    return 0


def main(argv):
    args = construir_parser().parse_args(argv)
    try:
        args.saida = args.saida or pasta_das_candidatas()
    except pessoal.Falta as erro:
        sys.stderr.write(f"comentarios: {erro}\n")
        return 2
    if args.validar:
        return comando_validar(args.saida)
    if not args.sessao or not os.path.isfile(args.sessao):
        sys.stderr.write(f"comentarios: diga o log da sessão ({USO} <sessão>)\n")
        return 2
    try:
        return comando_sessao(args)
    except comentarios_lavish.ErroDeSessao as erro:
        sys.stderr.write(f"comentarios: {erro}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
