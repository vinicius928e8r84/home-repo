import datetime
import importlib.util
import json
import os
import re
import subprocess
import sys
import time

Fail = None
crew = None

OK, FALTA, NAO = "ok", "falta", "não conferido"
TTL = 3600
TTL_SEM_CONFERIR = 300
FRASE = re.compile(r"[.?!]+(?:\s+|$)|\n+")
CREDENCIAL = r"(?<![^\W_])(?:tokens?|chaves?|senhas?|logins?|logar|loga|logue|relogar|relogue|segredos?|credenciais|credencial|api\s*keys?|apikeys?)(?![^\W_])"
ARTIGO = r"(?:(?:[ao]s?|seus?|suas?|teus?|tuas?|nossos?|nossas?)\s+){1,2}"
VERBO_DE_PEDIDO = (
    r"\b(?:logar|loga|logue|relogar|relogue|passe|mande|envie|cole|entregue|forneça|informe|compartilhe|crie|gere|troque|atualize|renove|rotacione|consiga|ponha|coloque|guarde|cadastre|diga|mostre|digite|copie|encaminhe|disponibilize|providencie)\b"
    r"|\bfa(?:z|ça|çam|zer|zendo|ria)\s+(?:o\s+|um\s+)?login\b"
    r"|\b(?:(?:vou|vamos)\s+precisar|precis(?:o|amos)|necessit(?:o|amos)|quer(?:o|emos)|queria|gostaria)\s+(?:de|d[aeo]s?|que|uma?|uns|umas|[ao]s?)\b"
    r"|(?:^|\b(?:eu|nós|então|entao|mas|e|aí|ai|agora|também|tambem)\s+)(?:precisaria|necessitaria|precisar[ií]amos)\s+(?:de|d[aeo]s?|que|uma?|uns|umas|[ao]s?)\b"
    r"|\bfaltam?\s+(?:d[aeo]s?|uma?|[ao]s?)\b"
    r"|\bqua(?:l|is)\b(?:\s+(?:é|e|são|sao|era|eram|seria|seriam))?\s+" + ARTIGO + CREDENCIAL
    + r"|\b(?:cad[êe]|onde\s+(?:est[áa]|estão|estao|fica|ficam|ficou|ficaram|guardou|anotou|salvou|colocou))\s+" + ARTIGO + CREDENCIAL
    + r"|\b(?:você|voce|vc)\s+(?:ainda\s+|também\s+)?(?:tem|teria|possui|guarda)\s+" + ARTIGO + CREDENCIAL
    + r"|(?:^|\b(?:me|nos|você|voce|vc|pode|poderia|podem|queira|favor|então|entao|preciso|precisamos|quero|queria|gostaria|consegue|tem\s+como|d[aá]\s+(?:pra|para))\s+)"
    r"(?:passa|passar|manda|mandar|envia|enviar|cola|colar|entrega|entregar|dá|fornece|fornecer|informa|informar|compartilha|compartilhar"
    r"|cria|criar|gera|gerar|troca|trocar|atualiza|atualizar|renova|renovar|rotaciona|rotacionar|consegue|conseguir"
    r"|põe|pôr|coloca|colocar|guarda|guardar|cadastra|cadastrar"
    r"|diz|dizer|mostra|mostrar|digita|digitar|copia|copiar|encaminha|encaminhar|disponibiliza|disponibilizar|providencia|providenciar)\b"
    r"|[,:(\-–—]\s*(?:passa|passar|manda|mandar|envia|enviar|cola|colar|entrega|entregar|dá|fornece|fornecer|informa|informar|compartilha|compartilhar)\s+(?:" + ARTIGO + r")?" + CREDENCIAL
    + r"|\bme\s+d[aá]\b"
)
TRAVA_VELHA = 600
SESSAO_DO_PC = "no perfil Edge do chief no PC"

SCRIPT_DO_PC = '''import datetime, json, os, shutil, sqlite3, subprocess, sys, tempfile

arquivo, dominios = os.path.expandvars(sys.argv[1]), sys.argv[2:]
if not os.path.exists(arquivo):
    print(json.dumps(dict(arquivo=False)))
    sys.exit(0)
pasta = tempfile.mkdtemp()
copia = os.path.join(pasta, "c")


def dia(webkit):
    return (datetime.datetime(1601, 1, 1) + datetime.timedelta(microseconds=webkit)).date().isoformat()


def casa(host, dominio):
    host = host.lstrip(".")
    return dominio == host or dominio.endswith("." + host)


try:
    try:
        shutil.copyfile(arquivo, copia)
    except OSError:
        subprocess.run(["esentutl", "/y", arquivo, "/vss", "/d", copia], capture_output=True, check=True)
    ligacao = sqlite3.connect(copia)
    linhas = ligacao.execute("select host_key, creation_utc, expires_utc, has_expires from cookies").fetchall()
    ligacao.close()
    agora = (datetime.datetime.utcnow() - datetime.datetime(1601, 1, 1)).total_seconds() * 1000000
    saida = {}
    for dominio in dominios:
        dele = [l for l in linhas if casa(l[0], dominio)]
        vivos = [l for l in dele if not l[3] or l[2] > agora]
        saida[dominio] = dict(n=len(dele), vivos=len(vivos), criado=dia(max(l[1] for l in dele)) if dele else None,
                              expira=dia(max(l[2] for l in vivos if l[3])) if any(l[3] for l in vivos) else None)
    print(json.dumps(dict(arquivo=True, dominios=saida)))
except Exception as e:
    print(json.dumps(dict(erro=type(e).__name__)))
finally:
    shutil.rmtree(pasta, ignore_errors=True)
'''


class Indisponivel(Exception):
    pass


def itens():
    return crew.load("config/logins.json")["itens"]


def id_do_item(item):
    if item["tipo"] == "segredo":
        return "segredo:%s/%s/%s" % (item["repo"], item["environment"], item["nome"])
    return "sessao:" + item["dominio"]


def rotulo(item):
    return item["nome"] if item["tipo"] == "segredo" else "sessão " + item["dominio"]


def onde(item):
    if item["tipo"] == "segredo":
        return "segredo %s no Environment %s do repo %s" % (item["nome"], item["environment"], item["repo"])
    return "sessão de %s %s" % (item["dominio"], SESSAO_DO_PC)


def gh(argv):
    try:
        saida = subprocess.run(["gh", "api"] + argv, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=40)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Indisponivel("gh: %s" % e) from e
    return saida.returncode, saida.stdout, saida.stderr


def disparar():
    argv = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "logins.py"), "atualizar"]
    extra = dict(creationflags=0x08000000 | 0x00000200) if os.name == "nt" else dict(start_new_session=True)
    return subprocess.Popen(argv, cwd=crew.ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **extra)


def slug_do_repo(repo):
    try:
        return crew.load("repos.json")[repo]["remote"].split("github.com/")[-1]
    except KeyError as e:
        raise Indisponivel("o repo %s não está em repos.json" % repo) from e


def nomes_dos_segredos(repo, environment):
    slug = slug_do_repo(repo)
    codigo, saida, erro = gh(["repos/%s/environments/%s/secrets" % (slug, environment), "--jq", ".secrets[].name"])
    if codigo == 0:
        return saida.split()
    if "404" in erro and gh(["repos/" + slug, "--jq", ".full_name"])[0] == 0:
        return []
    raise Indisponivel("gh api %s/%s: %s" % (repo, environment, erro.strip() or "falhou"))


def cookies_do_pc(host, arquivo, dominios):
    comando = 'python -I - "%s" %s' % (arquivo, " ".join(dominios))
    try:
        texto = crew.module("crew_remote").ssh(host, comando, "logins", stdin=SCRIPT_DO_PC)
    except Fail as e:
        raise Indisponivel("ssh %s: %s" % (host, e.error)) from e
    linhas = [linha for linha in texto.splitlines() if linha.strip()]
    try:
        lido = json.loads(linhas[-1])
    except (IndexError, ValueError) as e:
        raise Indisponivel("resposta ilegível do PC") from e
    if not isinstance(lido, dict):
        raise Indisponivel("resposta ilegível do PC")
    if lido.get("erro"):
        raise Indisponivel("o PC não conseguiu ler os cookies (%s)" % lido["erro"])
    return lido


def sem_rede():
    def indisponivel(*_):
        raise Indisponivel("sem rede")

    global gh, cookies_do_pc, disparar
    gh = cookies_do_pc = indisponivel
    disparar = lambda: None


def resultado(estado, item, **extra):
    return dict(extra, estado=estado, rotulo=rotulo(item), onde=onde(item))


def conferir_segredos(lista):
    achado = {}
    for item in lista:
        chave = (item["repo"], item["environment"])
        if chave not in achado:
            try:
                achado[chave] = set(nomes_dos_segredos(*chave))
            except Indisponivel as e:
                achado[chave] = str(e)
    saida = {}
    for item in lista:
        nomes = achado[(item["repo"], item["environment"])]
        if isinstance(nomes, str):
            saida[id_do_item(item)] = resultado(NAO, item, detalhe=nomes)
        else:
            saida[id_do_item(item)] = resultado(OK if item["nome"] in nomes else FALTA, item)
    return saida


def sessao(item, lido):
    achada = (lido.get("dominios") or {}).get(item["dominio"]) or {}
    if not lido.get("arquivo") or not achada.get("n"):
        return resultado(FALTA, item, detalhe="sem cookie desse domínio")
    if not achada.get("vivos"):
        return resultado(FALTA, item, detalhe="só cookies vencidos")
    return resultado(OK, item, criado=achada["criado"], expira=achada["expira"])


def conferir_sessoes(lista, perfil):
    if not lista:
        return {}
    try:
        lido = cookies_do_pc(perfil["host"], perfil["cookies"], [i["dominio"] for i in lista])
    except Indisponivel as e:
        return {id_do_item(i): resultado(NAO, i, detalhe=str(e)) for i in lista}
    return {id_do_item(i): sessao(i, lido) for i in lista}


def conferir():
    config = crew.load("config/logins.json")
    todos = config["itens"]
    achado = conferir_segredos([i for i in todos if i["tipo"] == "segredo"])
    achado.update(conferir_sessoes([i for i in todos if i["tipo"] == "sessao"], config["perfil"]))
    return dict(em=crew.now(), itens=achado)


def arquivo_do_cache():
    return os.path.join(crew.STATE, "_logins.json")


def ler_cache():
    try:
        with open(arquivo_do_cache(), encoding="utf-8") as f:
            lido = json.load(f)
    except (OSError, ValueError):
        return None
    return lido if isinstance(lido, dict) and isinstance(lido.get("itens"), dict) else None


def gravar_cache(cache):
    os.makedirs(crew.STATE, exist_ok=True)
    provisorio = arquivo_do_cache() + ".tmp"
    with open(provisorio, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=1)
    os.replace(provisorio, arquivo_do_cache())


def idade(cache):
    try:
        return (datetime.datetime.now().astimezone() - datetime.datetime.fromisoformat(cache["em"])).total_seconds()
    except (KeyError, ValueError, TypeError):
        return float("inf")


def valido(cache):
    if not cache or any(id_do_item(i) not in cache["itens"] for i in itens()):
        return False
    sem_conferir = any(r.get("estado") == NAO for r in cache["itens"].values())
    return idade(cache) < (TTL_SEM_CONFERIR if sem_conferir else TTL)


def estado(forcar=False):
    cache = ler_cache()
    if forcar or not valido(cache):
        cache = conferir()
        gravar_cache(cache)
    return cache


def por_estado(cache):
    grupos = {OK: [], FALTA: [], NAO: []}
    for r in cache["itens"].values():
        grupos.setdefault(r.get("estado"), []).append(r["rotulo"])
    return grupos


def resumo(cache):
    grupos = por_estado(cache)
    partes = ["%s: %s" % (nome, ", ".join(grupos[nome])) for nome in (OK, FALTA, NAO) if grupos[nome]]
    return "Logins: " + " · ".join(partes)


def linha():
    try:
        cache = ler_cache()
        if not valido(cache):
            atualizar_em_segundo_plano()
        return resumo(cache) if cache else "Logins: ainda não conferido (conferindo em segundo plano)"
    except (Fail, OSError, ValueError, KeyError) as e:
        return "Logins: não conferido (%s)" % getattr(e, "error", e)


def arquivo_da_trava():
    return os.path.join(crew.STATE, "_logins.lock")


def pegar_a_trava():
    os.makedirs(crew.STATE, exist_ok=True)
    try:
        if time.time() - os.path.getmtime(arquivo_da_trava()) > TRAVA_VELHA:
            os.remove(arquivo_da_trava())
    except OSError:
        pass
    try:
        os.close(os.open(arquivo_da_trava(), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        return False
    return True


def soltar_a_trava():
    try:
        os.remove(arquivo_da_trava())
    except OSError:
        pass


def atualizar_em_segundo_plano():
    if not pegar_a_trava():
        return False
    try:
        disparar()
    except OSError:
        soltar_a_trava()
        return False
    return True


def linhas_do_estado(cache):
    out = []
    for r in cache["itens"].values():
        extra = " (cookie de %s)" % r["criado"] if r.get("criado") else ""
        extra += " [%s]" % r["detalhe"] if r.get("detalhe") else ""
        out.append("%s  %s: %s%s" % (r["estado"], r["rotulo"], r["onde"], extra))
    return out


def citado(item, texto):
    nome = (item["nome"] if item["tipo"] == "segredo" else item["dominio"]).lower()
    return nome in texto or nome.replace("_", " ") in texto


def servicos(cache, texto):
    por_servico = {}
    for item in itens():
        achado = cache["itens"].get(id_do_item(item)) or {}
        por_servico.setdefault(item["servico"], dict(palavras=set(), sessoes=[], segredos=[], falta_citada=False))
        dele = por_servico[item["servico"]]
        dele["palavras"].update(item.get("palavras", ()))
        dele["sessoes" if item["tipo"] == "sessao" else "segredos"].append(achado)
        dele["falta_citada"] = dele["falta_citada"] or (achado.get("estado") == FALTA and citado(item, texto))
    return por_servico


def onde_ja_existe(dele):
    sessoes = [r["onde"] for r in dele["sessoes"] if r.get("estado") == OK]
    if sessoes:
        return sessoes[0]
    if dele["segredos"] and all(r.get("estado") == OK for r in dele["segredos"]):
        return "; ".join(r["onde"] for r in dele["segredos"])
    return None


def palavra(p):
    return r"(?<![^\W_])%s(?![^\W_])" % re.escape(p)


def fala_do_servico(dele, texto):
    return any(re.search(palavra(p), texto) for p in dele["palavras"])


def pede_credencial(frase):
    frase = frase.strip()
    return bool(re.search(VERBO_DE_PEDIDO, frase) and re.search(CREDENCIAL, frase))


def pede_o_login(texto):
    return any(pede_credencial(frase) for frase in FRASE.split(texto))


def barrar(pergunta, login_mudou=None):
    if login_mudou is not None:
        if not login_mudou.strip():
            raise Fail("ask", "--login-mudou pede o motivo: o que mudou no login (expirou, foi revogado, trocou)")
        return
    texto = pergunta.lower()
    cache = ler_cache()
    if not cache or not pede_o_login(texto):
        return
    for nome, dele in servicos(cache, texto).items():
        if dele["falta_citada"] or not fala_do_servico(dele, texto):
            continue
        achado = onde_ja_existe(dele)
        if achado:
            raise Fail("ask", "já existe: %s. Se o login mudou (expirou, foi revogado, trocou), repita com --login-mudou 'motivo'. Se a credencial pedida é de outro sistema, repita com --login-mudou 'não é %s'" % (achado, nome))


def carregar():
    pasta = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location("crew", os.path.join(pasta, "crew.py"))
    todo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(todo)
    return todo


def atualizar():
    todo = carregar()
    try:
        todo.module("logins").estado()
        todo.module("crew_atraso").refresh()
    except (todo.Fail, OSError, ValueError, KeyError):
        pass
    finally:
        todo.module("logins").soltar_a_trava()
    return 0


def principal(argv):
    todo = carregar()
    modulo = todo.module("logins")
    forcar = "--forcar" in argv
    try:
        cache = modulo.estado(forcar)
    except todo.Fail as e:
        print("não conferido: %s" % e.error, file=sys.stderr)
        return 1
    print("\n".join(modulo.linhas_do_estado(cache)))
    print(modulo.resumo(cache))
    return 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["atualizar"]:
        sys.exit(atualizar())
    if sys.argv[1:2] != ["estado"]:
        sys.exit("uso: python scripts/logins.py estado [--forcar] | atualizar")
    sys.exit(principal(sys.argv[1:]))
