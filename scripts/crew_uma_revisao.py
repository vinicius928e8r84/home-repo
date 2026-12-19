import datetime
import json
import os
import re
import subprocess

Fail = None
crew = None

REGRA = "regra 87 do dono (uma revisão independente e uma prova por PR)"
DEPOIS = "Depois do conserto, quem confere é o chief: worktree, os achados do revisor reconferidos, os mutantes dele, a suíte e a prova; ele registra CLEAN e mescla. Não existe segundo revisor."
FLAG = "--outra-revisao-do-dono"
REGISTRO = re.compile(r"^\s*Registro de revisão independente\s*$", re.I | re.M)
REVISOR = re.compile(r"^\s*Revisor:\s*(.+?)\s*$", re.I | re.M)
LINK = re.compile(r"github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)", re.I)
CURTA = re.compile(r"(?<![\w/#])PR\s*#(\d+)", re.I)
DO_REPO = re.compile(r"github\.com[/:]([\w.-]+/[\w.-]+?)(?:\.git)?/?$", re.I)
TIPO_REVISAO = re.compile(r"(?:^|[-_])review(?:$|[-_])")
SOLTAS = (
    r"re-?review", r"re-?revis(?:ão|ao|ar)",
    r"(?:nova|outra|segunda|terceira)\s+(?:rodada\s+de\s+)?revis(?:ão|ao)",
    r"(?:another|new|second)\s+(?:independent\s+)?review",
    r"revis(?:ão|ao|ar|e)\s+(?:de\s+novo|novamente)",
)
AMBIGUAS = (r"revis(?:ão|ao)\s+independente\s+do\s+head", r"\brev[-_ ]?\d*[bc]\b", r"revis(?:ão|ao)\s+[bc]\b")
VERBOS = (
    r"fa[çc]a|fazer|fa[çc]am|rode|rodar|execute|executar|abra|abrir|pe[çc]a|pedir|dispare|disparar|solicite|solicitar|mande|mandar"
    r"|agende|agendar|quero|queremos|preciso|precisamos|chame|convoque|repita|repetir|refa[çc]a|refazer|run|do|request|ask|start"
    r"|launch|schedule|need|want|please|perform"
)
ARTIGOS = r"a|o|as|os|um|uma|the|an|one|mais|full|completa|mesma|another"
NEGACAO = re.compile(r"\b(?:n[ãa]o|nunca|jamais|sem|nem|don'?t|do not|never|not|without|evite|proibid\w+)\b", re.I)
SOLTA = re.compile(r"^\W*(?:%s)" % "|".join(SOLTAS), re.I)
COM_VERBO = re.compile(r"\b(?:%s)\W+(?:(?:%s)\W+){0,2}(?:%s)" % (VERBOS, ARTIGOS, "|".join(SOLTAS + AMBIGUAS)), re.I)


def e_revisao(tipo):
    return bool(TIPO_REVISAO.search((tipo or "").lower()))


def pede_nova_revisao(texto):
    for frase in re.split(r"[.!?;\n]+", texto or ""):
        if NEGACAO.search(frase):
            continue
        if SOLTA.search(frase) or COM_VERBO.search(frase):
            return True
    return False


def repositorio(remote):
    achou = DO_REPO.search(remote or "")
    return achou.group(1) if achou else None


def prs_do_pedido(texto, remote):
    achadas = [(slug.lower(), int(n)) for slug, n in LINK.findall(texto)]
    slug = repositorio(remote)
    if slug:
        achadas += [(slug.lower(), int(n)) for n in CURTA.findall(texto)]
    return list(dict.fromkeys(achadas))


def caminho_do_livro():
    return os.path.join(crew.STATE, "_revisoes.json")


def ler_livro():
    try:
        with open(caminho_do_livro(), encoding="utf-8") as f:
            livro = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Fail("revisao", "não consegui ler %s (%s): por precaução o spawn de revisão fica recusado até alguém arrumar o arquivo" % (caminho_do_livro(), e))
    if not isinstance(livro, dict):
        raise Fail("revisao", "%s não é um objeto JSON: arrume antes de abrir revisão" % caminho_do_livro())
    return livro


def gravar_livro(livro):
    os.makedirs(crew.STATE, exist_ok=True)
    temporario = caminho_do_livro() + ".tmp"
    with open(temporario, "w", encoding="utf-8") as f:
        json.dump(livro, f, ensure_ascii=False, indent=2, sort_keys=True)
    os.replace(temporario, caminho_do_livro())


def chamar_gh(argumentos):
    try:
        saida = subprocess.run(["gh", "api", *argumentos], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=60, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Fail("revisao", "o gh não respondeu (%s)" % e)
    if saida.returncode != 0:
        raise Fail("revisao", (saida.stderr or saida.stdout).strip() or "o gh saiu com código %d" % saida.returncode)
    return saida.stdout


def textos_da_pr(slug, numero):
    textos = []
    for parte in ("pulls/%d/reviews", "issues/%d/comments"):
        bruto = chamar_gh(["--paginate", "repos/%s/%s" % (slug, parte % numero), "--jq", ".[].body | @json"])
        try:
            textos += [json.loads(linha) for linha in bruto.splitlines() if linha.strip()]
        except ValueError as e:
            raise Fail("revisao", "resposta do gh ilegível (%s)" % e)
    return [texto for texto in textos if isinstance(texto, str)]


def e_do_chief(revisor):
    return re.sub(r"^(?:worker|o)\s+", "", revisor.strip().lower()) == "chief"


def revisao_no_github(slug, numero):
    try:
        textos = textos_da_pr(slug, numero)
    except Fail as e:
        raise Fail("revisao", "não consegui ler as revisões da PR %s#%d no GitHub (%s); sem poder conferir, o pedido é recusado (%s)" % (slug, numero, e.error, REGRA))
    for texto in textos:
        if REGISTRO.search(texto):
            achou = REVISOR.search(texto)
            revisor = achou.group(1) if achou else "?"
            if not e_do_chief(revisor):
                return revisor
    return None


def head_da_pr(slug, numero):
    try:
        return chamar_gh(["repos/%s/pulls/%d" % (slug, numero), "--jq", ".head.sha"]).strip()
    except Fail as e:
        raise Fail("revisao", "não consegui ler o head da PR %s#%d (%s)" % (slug, numero, e.error))


def recusa(chave, quem, onde):
    return Fail("revisao", "a PR %s já teve revisão independente (%s): %s. É a %s. %s Só o dono libera outra: repita com %s \"<palavras do dono>\"; o chief nunca usa isso por conta própria." % (chave, quem, onde, REGRA, DEPOIS, FLAG))


def conferir_uma(chave, entrada, nome, da_fila, slug, numero):
    if entrada.get("worker") and not (da_fila and entrada["worker"] == nome):
        raise recusa(chave, "worker %s, head %s, em %s" % (entrada["worker"], entrada.get("head") or "?", entrada.get("at") or "?"), "consta no livro state/crew/_revisoes.json")
    if any(item.get("worker") == nome for item in entrada.get("autorizadas", [])):
        return
    revisor = revisao_no_github(slug, numero)
    if revisor is not None:
        raise recusa(chave, "revisor %s" % revisor, "o registro \"Registro de revisão independente\" está na PR no GitHub")


def agora():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def reservar(livro, chave, slug, numero, nome, revisando, palavras):
    entrada = livro.setdefault(chave, {})
    if revisando:
        if entrada.get("worker") and entrada["worker"] != nome:
            entrada.setdefault("antes", []).append({k: entrada.get(k) for k in ("worker", "head", "at")})
        entrada.update(worker=nome, head=head_da_pr(slug, numero), at=agora())
    if palavras:
        entrada.setdefault("autorizadas", []).append(dict(worker=nome, palavras=palavras.strip(), at=agora()))


def conferir(a, nome, tipo, pedido, contexto, remote):
    revisando = e_revisao(tipo)
    texto = "\n".join([pedido or "", *(contexto or [])])
    if not (revisando or pede_nova_revisao(pedido)):
        return
    prs = prs_do_pedido(texto, remote)
    palavras = getattr(a, "outra_revisao_do_dono", None)
    if palavras is not None and not palavras.strip():
        raise Fail("revisao", "%s veio vazio: ponha entre aspas as palavras do dono que liberam outra revisão" % FLAG)
    livro = ler_livro()
    da_fila = bool(getattr(a, "da_fila", False))
    for slug, numero in prs:
        if not palavras:
            conferir_uma("%s#%d" % (slug, numero), livro.get("%s#%d" % (slug, numero), {}), nome, da_fila, slug, numero)
    if getattr(a, "dry_run", False) or not prs:
        return
    for slug, numero in prs:
        reservar(livro, "%s#%d" % (slug, numero), slug, numero, nome, revisando, palavras)
    gravar_livro(livro)
    a.reserva_de_revisao = ["%s#%d" % par for par in prs]


def liberar(a, nome):
    chaves = getattr(a, "reserva_de_revisao", None)
    if not chaves:
        return
    livro = ler_livro()
    for chave in chaves:
        entrada = livro.get(chave, {})
        if entrada.get("worker") == nome:
            antes = entrada.get("antes") or [{}]
            entrada.update(antes.pop() or dict(worker=None, head=None, at=None))
            if not entrada.get("antes"):
                entrada.pop("antes", None)
        if not entrada.get("worker") and not entrada.get("autorizadas"):
            livro.pop(chave, None)
    gravar_livro(livro)
