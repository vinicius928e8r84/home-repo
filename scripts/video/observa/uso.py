import json
import os
import sys
from datetime import datetime

from scripts.video.observa import ciclo, cota, dono, fluxo, gravacao, linhas, painel, precos, sessoes

USO = "observar"


def adicionar(comandos):
    p = comandos.add_parser("observar", help="tempo, tokens e custo por etapa e por parte: grava as sessões no registro e gera o painel")
    sub = p.add_subparsers(dest="observar", required=True)
    s = sub.add_parser("sessoes", help="grava uma linha de sessão por worker de vídeo no registro.jsonl da parte dele")
    s.add_argument("dados", help="pasta video-dados (onde ficam <serie>/parte-<n>/registro.jsonl)")
    s.add_argument("--estado", default=os.environ.get("CREW_STATE_DIR", "state/crew"), help="pasta do crew com metricas.jsonl, _cota.json e os meta.json")
    s.add_argument("--serie", help="a série (padrão: a de atribuicoes.json)")
    s.add_argument("--simular", action="store_true", help="só confere e conta; não grava")
    d = sub.add_parser("dono", help="grava o tempo do dono numa etapa: sessões de treino (marcas de horário) ou gravações (originais.json)")
    d.add_argument("parte", help="pasta da parte: video-dados/<serie>/parte-<n>")
    d.add_argument("--etapa", required=True, choices=sessoes.ETAPAS)
    d.add_argument("--pontos", help="arquivo .jsonl com um horário por linha (ex.: eventos do treino)")
    d.add_argument("--campo", default="quando", help="o campo do horário em --pontos")
    d.add_argument("--originais", help="originais.json do inventario: cada gravação conta do nome à duração")
    d.add_argument("--fuso", type=int, default=-3, help="fuso do nome dos arquivos em --originais, em horas")
    q = sub.add_parser("painel", help="gera o painel (página estática) de uma série")
    q.add_argument("serie", help="pasta da série: video-dados/<serie>")
    q.add_argument("--saida", required=True, help="o painel.html a escrever")
    q.add_argument("--estado", help="pasta do crew, para o bloco 'fora das partes'")
    g = sub.add_parser("gravacao", help="os números da gravação: tomadas por frase, %% usáveis, minutos gravados por minuto final, tropeços por minuto")
    g.add_argument("candidatas", nargs="+", help="a saída do candidatas --saida de cada gravação (rodado com --arquivo)")
    g.add_argument("--final", help="o mp4 do vídeo final da parte, para os minutos gravados por minuto final")
    g.add_argument("--saida", help="grava as medidas neste JSON")
    c = sub.add_parser("ciclo", help="o tempo das notas do dono à versão seguinte, por etapa, e as 3 maiores esperas")
    c.add_argument("ciclo", help='JSON {"versoes": [{versao, notas_em, pronta_em, cadeia: [workers na ordem]}]}')
    c.add_argument("--estado", default=os.environ.get("CREW_STATE_DIR", "state/crew"), help="pasta do crew com events.jsonl")
    c.add_argument("--agora", help="hora ISO que fecha a versão ainda em aberto (padrão: agora)")
    c.add_argument("--saida", help="grava as medidas neste JSON")
    f = sub.add_parser("fluxo", help="cada PR de vídeo nas etapas implementar, revisar, consertar, provar, consertar de novo e mesclar, com as esperas e os desvios")
    f.add_argument("prs", help="a saída de gh pr list --state all --json number,title,headRefName,createdAt,mergedAt,state")
    f.add_argument("--estado", default=os.environ.get("CREW_STATE_DIR", "state/crew"), help="pasta do crew com events.jsonl")
    f.add_argument("--agora", help="hora ISO que fecha as PRs ainda abertas (padrão: agora)")
    f.add_argument("--todas", action="store_true", help="mede todas as PRs, não só as de vídeo")
    f.add_argument("--saida", help="grava as medidas neste JSON")


def resumo_do_gravar(achadas, resultado, janela, sem_medida):
    por = {}
    for s in achadas:
        if s["destino"] == sessoes.PARTE:
            por[(s["parte"], s["etapa"])] = por.get((s["parte"], s["etapa"]), 0) + 1
    texto = [f"parte {p} · {e}: {n} sessões" for (p, e), n in sorted(por.items())]
    texto.append(f"gravadas {resultado['gravadas']}, já no registro {resultado['repetidas']}")
    texto.append("cota de 7 dias: " + (f"{janela['usado']}% usado, janela de {janela['inicio']:%Y-%m-%d %H:%M}Z a {janela['reset']:%Y-%m-%d %H:%M}Z" if janela else "sem leitura (_cota.json)"))
    if sem_medida:
        texto.append("sem medida no metricas.jsonl: " + ", ".join(sem_medida))
    return texto


def comando_sessoes(args, escrever):
    if not os.path.isfile(os.path.join(args.estado, "metricas.jsonl")):
        escrever(f"observar: {args.estado}/metricas.jsonl não existe (use --estado)", sys.stderr)
        return 2
    tabela, atribuicoes = precos.carregar(), sessoes.carregar_atribuicoes()
    achadas, sem_medida = sessoes.levantar(args.estado, atribuicoes, tabela)
    janela = cota.janela_semanal(os.path.join(args.estado, "_cota.json"))
    das_partes = [s for s in achadas if s["destino"] == sessoes.PARTE]
    divisao = cota.repartir(das_partes, sessoes.todas_as_sessoes(args.estado, tabela), janela)
    resultado = linhas.gravar(os.path.join(args.dados, args.serie or atribuicoes["serie"]), das_partes, divisao, args.simular)
    for texto in resumo_do_gravar(achadas, resultado, janela, sem_medida):
        escrever(texto, sys.stdout)
    for erro in resultado["erros"]:
        escrever(f"registro reprovado: {erro}", sys.stderr)
    return 1 if resultado["erros"] else 0


def comando_painel(args, escrever):
    try:
        texto = painel.gerar(args.serie, args.estado)
    except painel.ErroDoPainel as erro:
        for motivo in erro.motivos:
            escrever(f"painel reprovado: {motivo}", sys.stderr)
        return 1
    painel.gravar(texto, args.saida)
    escrever(f"painel: {args.saida} ({len(texto)} bytes)", sys.stdout)
    return 0


def comando_dono(args, escrever):
    if bool(args.pontos) == bool(args.originais):
        escrever("observar dono: use --pontos ou --originais, um dos dois", sys.stderr)
        return 2
    origem = args.pontos or args.originais
    if not os.path.isfile(origem):
        escrever(f"observar dono: o arquivo {origem} não existe", sys.stderr)
        return 2
    if args.pontos:
        intervalos = dono.intervalos_de_pontos(dono.pontos_do_arquivo(args.pontos, args.campo))
    else:
        intervalos = dono.intervalos_de_originais(sessoes.ler_json(args.originais), args.fuso)
    resultado = dono.gravar(args.parte, args.etapa, os.path.basename(origem), intervalos)
    escrever(f"{len(intervalos)} sessões do dono em {args.etapa}: gravadas {resultado['gravadas']}, já no registro {resultado['repetidas']}", sys.stdout)
    for erro in resultado["erros"]:
        escrever(f"registro reprovado: {erro}", sys.stderr)
    return 1 if resultado["erros"] else 0


def gravar_json(caminho, dados):
    with open(caminho, "w", encoding="utf-8") as arquivo:
        json.dump(dados, arquivo, ensure_ascii=False, indent=1)
        arquivo.write("\n")


def comando_gravacao(args, escrever):
    try:
        resultados = [gravacao.ler(c) for c in args.candidatas]
        segundos = sum(gravacao.segundos_da_gravacao(r) for r in resultados)
        finais = gravacao.segundos_da_gravacao({"arquivo": args.final}) if args.final else None
    except gravacao.ErroDaGravacao as erro:
        escrever(f"observar gravacao: {erro}", sys.stderr)
        return 2
    medida = gravacao.medir(resultados, segundos, finais)
    if args.saida:
        gravar_json(args.saida, medida)
    for texto in gravacao.linhas(medida):
        escrever(texto, sys.stdout)
    return 0


def comando_ciclo(args, escrever):
    try:
        agora = ciclo.hora(args.agora) if args.agora else datetime.now().astimezone()
        medidas = ciclo.medir(ciclo.ler_ciclo(args.ciclo), ciclo.ler_eventos(args.estado), agora)
    except ciclo.ErroDoCiclo as erro:
        escrever(f"observar ciclo: {erro}", sys.stderr)
        return 2
    if args.saida:
        gravar_json(args.saida, medidas)
    for texto in ciclo.linhas(medidas):
        escrever(texto, sys.stdout)
    return 0


def comando_fluxo(args, escrever):
    try:
        agora = ciclo.hora(args.agora) if args.agora else datetime.now().astimezone()
        medidas = fluxo.medir(fluxo.ler_prs(args.prs), ciclo.ler_eventos(args.estado), agora, so_video=not args.todas)
    except ciclo.ErroDoCiclo as erro:
        escrever(f"observar fluxo: {erro}", sys.stderr)
        return 2
    if args.saida:
        gravar_json(args.saida, medidas)
    for texto in fluxo.linhas(medidas):
        escrever(texto, sys.stdout)
    return 0


COMANDOS = {"sessoes": comando_sessoes, "dono": comando_dono, "painel": comando_painel, "gravacao": comando_gravacao, "ciclo": comando_ciclo, "fluxo": comando_fluxo}


def comando(args, escrever):
    return COMANDOS[args.observar](args, escrever)
