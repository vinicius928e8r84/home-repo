import re

LABEL = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")


def check_domain(name):
    lowered = name.lower()
    labels = lowered.split(".")
    if not name.isascii() or len(name) > 253 or len(labels) < 2 or not all(LABEL.fullmatch(label) for label in labels):
        raise ValueError("not a domain name: %r" % name)
    return lowered
