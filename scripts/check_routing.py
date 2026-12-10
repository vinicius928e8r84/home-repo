import importlib.util
import json
import os
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEVELS = {"off", "minimal", "low", "medium", "high", "xhigh", "max"}
USO = """Check model_routing.json against the models this machine's Pi can reach.

Usage: python -I scripts/check_routing.py
Exit 0 when every route names a model Pi lists and a valid thinking level, and the Pi
settings.json the workers use here has a compaction override for each of them; 1 otherwise.
"""


def pi_models():
    pi = shutil.which("pi")
    if not pi:
        sys.exit("error: `pi` is not on PATH")
    out = subprocess.run([pi, "--list-models"], capture_output=True, text=True, timeout=120)
    if out.returncode != 0:
        sys.exit("error: `pi --list-models` failed: " + out.stderr.strip())
    models = {}
    for line in out.stdout.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 3:
            models[parts[0] + "/" + parts[1]] = parts[2]
    return models


def route_problems(routes, models):
    bad = []
    for task, route in routes.items():
        model, level = route.get("model"), route.get("thinking")
        if model not in models:
            bad.append("%s: model %r is not in `pi --list-models`" % (task, model))
        if level not in LEVELS:
            bad.append("%s: thinking %r is not one of %s" % (task, level, sorted(LEVELS)))
        if not bad or not bad[-1].startswith(task + ":"):
            print("ok    %-18s %s:%s (context %s)" % (task, model, level, models.get(model)))
    return bad


def settings_problems(pi_settings, routes):
    bad = []
    chief = "%s/%s" % (pi_settings.get("defaultProvider"), pi_settings.get("defaultModel"))
    want = routes.get("orchestrate", {})
    if (chief, pi_settings.get("defaultThinkingLevel")) != (want.get("model"), want.get("thinking")):
        bad.append(".pi/settings.json starts the chief on %s:%s, but the orchestrate route says %s:%s" % (chief, pi_settings.get("defaultThinkingLevel"), want.get("model"), want.get("thinking")))
    if chief not in pi_settings.get("compaction", {}).get("modelOverrides", {}):
        bad.append(".pi/settings.json has no compaction override for the chief's model %s" % chief)
    return bad


def compaction_problems(routing):
    path = os.path.join(ROOT, "scripts", "time_compactacao.py")
    spec = importlib.util.spec_from_file_location("time_compactacao", path)
    compactacao = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(compactacao)
    return compactacao.problemas(compactacao.pastas_do_pi(), compactacao.modelos_do_roteamento(routing))


def main():
    if sys.argv[1:] and sys.argv[1] in ("-h", "--help"):
        print(USO, end="")
        return
    cfg = json.load(open(os.path.join(ROOT, "model_routing.json"), encoding="utf-8"))
    routes = cfg.get("routes", {})
    models = pi_models()
    bad = []
    if cfg.get("default") not in routes:
        bad.append("default %r is not a route" % cfg.get("default"))
    routes = dict(routes, **{"on_request:" + k: v for k, v in cfg.get("on_request", {}).items()})
    bad += route_problems(routes, models)
    pi_settings = json.load(open(os.path.join(ROOT, ".pi", "settings.json"), encoding="utf-8"))
    bad += settings_problems(pi_settings, routes)
    bad += compaction_problems(cfg)
    for line in bad:
        print("FAIL  " + line)
    sys.exit(1 if bad else 0)


main()
