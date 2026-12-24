import argparse
import sys
from pathlib import Path

from scripts.video.revisar import uso as do_video
from scripts.video.revisar_roteiro import entregue, gerar, guarda, ler
from scripts.video.revisar_roteiro.ler import ErroDeRoteiro

USO = "python -m scripts.video revisar-roteiro"


def construir_parser():
    p = argparse.ArgumentParser(prog=USO, description="Escreve a página em que o dono lê o roteiro, seleciona qualquer trecho, deixa nota e aprova cena a cena, e a abre no Lavish")
    p.add_argument("roteiro", help="o roteiro em markdown (## bloco, ### cena, **Tela**, **Fala**, **Fazer**, **Pedido ao agente**, **Ponte**)")
    p.add_argument("--antes", help="a versão anterior do roteiro: a página mostra o que mudou, com o antes de cada cena")
    p.add_argument("--notas", help="o notas-<roteiro>.json que o --guardar escreveu na rodada anterior: cada nota aparece com o que foi feito dela")
    p.add_argument("--feitos", help="JSON do escritor, {\"número da nota\": \"o que fiz\"}")
    p.add_argument("--escolhidos", help="JSON {\"trechos\": [{\"nome\": ..., \"frases\": [...]}]} com os trechos que o dono já escolheu; reprova se algum não estiver igual no roteiro")
    p.add_argument("--pasta", help="onde escrever a página, ou onde ela está para o --guardar (padrão: .lavish/revisar-<nome>/)")
    p.add_argument("--guardar", action="store_true", help="não gera página: junta todos os envios do dono com o que está no guarda-notas e grava notas-<roteiro>.json e .md ao lado do roteiro")
    p.add_argument("--guardar-de", help="como --guardar, mas lê as notas deste arquivo ('-' é a entrada padrão): o texto copiado da página ou a saída do lavish-axi poll, que tira as notas do estado do Lavish")
    p.add_argument("--sem-abrir", action="store_true", help="só escreve a página; não liga o guarda-notas nem chama o lavish-axi")
    return p


def pasta_de(args):
    return Path(args.pasta) if args.pasta else Path(".lavish") / f"revisar-{Path(args.roteiro).stem}"


def guardar(args):
    if args.guardar_de:
        textos = entregue.do_texto(sys.stdin.read() if args.guardar_de == "-" else Path(args.guardar_de).read_text(encoding="utf-8"))
    else:
        textos = entregue.do_lavish(pasta_de(args) / "index.html")
    try:
        disco = guarda.ler(guarda.pasta_padrao(), gerar.chave(args.roteiro))
    except ValueError as erro:
        raise ErroDeRoteiro(f"o arquivo do guarda-notas em {guarda.pasta_padrao()} está estragado: {erro}") from erro
    alvo, contas = entregue.guardar(args.roteiro, textos, disco)
    return "\n".join([f"notas guardadas em {alvo}", *contas]) + "\n"


def avisos(args, dados):
    achados = []
    if args.antes:
        esquecidas = guarda.pendentes(guarda.ler(guarda.pasta_padrao(), gerar.chave(args.antes)))
        if esquecidas:
            achados.append(f"o dono tem {len(esquecidas)} nota(s) em {Path(args.antes).name} que ele não enviou")
    sem_resposta = [str(p["n"]) for p in dados["pedidos"] if not p["feito"]]
    if sem_resposta:
        achados.append(f"notas sem resposta do escritor (--feitos): {', '.join(sem_resposta)}")
    return achados


def resumo(html, dados):
    cenas = dados["cenas"]
    linhas = [f"página: {html}",
              f"{len(cenas)} cenas em {len(dados['blocos'])} blocos, {sum(c['segundos'] for c in cenas) / 60:.1f} min de fala, {sum(len(ler.brancos(c)) for c in cenas)} campos em branco"]
    if dados["comparado"]:
        contas = {e: sum(1 for c in cenas if c["estado"] == e) for e in ("mudou", "nova", "igual")}
        linhas.append(f"{contas['mudou']} cenas mudaram, {contas['nova']} novas, {contas['igual']} iguais, {len(dados['saiu'])} saíram")
    return "\n".join(linhas)


def main(argv):
    args = construir_parser().parse_args(argv)
    try:
        if args.guardar or args.guardar_de:
            sys.stdout.write(guardar(args))
            return 0
        dados = gerar.montar(args.roteiro, args.antes, (args.notas, args.feitos), args.escolhidos)
        html = gerar.escrever(pasta_de(args), dados)
    except (ErroDeRoteiro, OSError) as erro:
        sys.stderr.write(f"revisar-roteiro: {erro}\n")
        return 2
    sys.stdout.write(resumo(html, dados) + "\n")
    sys.stdout.flush()
    for aviso in avisos(args, dados):
        sys.stderr.write(f"revisar-roteiro: aviso: {aviso}\n")
    if args.sem_abrir:
        return 0
    if not guarda.ligar(dados["guarda"]):
        sys.stderr.write("revisar-roteiro: o guarda-notas não ligou: as notas sobrevivem a recarregar, mas não a fechar a aba\n")
    return do_video.abrir(html)
