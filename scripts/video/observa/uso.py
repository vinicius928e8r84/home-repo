import os
import sys

from scripts.video.observa import cota, dono, linhas, painel, precos, sessoes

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


COMANDOS = {"sessoes": comando_sessoes, "dono": comando_dono, "painel": comando_painel}


def comando(args, escrever):
    return COMANDOS[args.observar](args, escrever)
