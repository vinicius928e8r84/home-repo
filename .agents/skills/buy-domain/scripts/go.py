#!/usr/bin/env python3
import glob, ipaddress, json, os, socket, subprocess, sys, tempfile, time, urllib.parse, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from domain_name import check_domain

cf = aa = None


def load_cloudflare():
    global cf, aa
    import cf_domain
    import aa_site
    cf, aa = cf_domain, aa_site

PLACEHOLDER = "<!doctype html><meta charset=utf-8><title>%s</title><p>%s</p>"

USO = """One command from a domain name to a live site: go.py <domain> [--site-dir DIR] [--profile P] [--ip IP] [--confirm-price USD]
       or, for a domain already bought anywhere: go.py <domain> --site-only [--site-dir DIR] [--ip IP]

Resumable and idempotent: rerun after any stop. Steps, each printed as one line:
  1 zone   a zone already on our Cloudflare account skips the purchase (a domain bought elsewhere and added as a zone lands here)
  2 buy    live check, then purchase only when registrable AND --confirm-price equals the live price (otherwise print the price and stop)
  3 vps    the one registered aaPanel profile (or --profile); its host is the A-record IP unless --ip is given
  4 site   create the site, publish --site-dir (or a placeholder page when the site is empty)
  5 dns    proxied A records for @ and www
  6 cert   Let's Encrypt, retried while DNS spreads
  7 verify HTTPS from outside
A .shop name skips Cloudflare and aaPanel: hostinger.py buy (same --confirm-price rule), hostinger.py dns <this VPS ip>, then vps_site.py (nginx and certificate on this VPS, retried while DNS spreads).
--site-only (any domain, bought by hand or in another account) skips the purchase and the DNS: it prints the IP that @ and www must point to and runs only vps_site.py.
Exit codes: 0 live, 2 not registrable, 3 buy it on Hostinger (not on Cloudflare), 4 price shown, confirmation needed, 5 no VPS registered, 6 several VPS (pass --profile), 7 a step failed or DNS never arrived, 10 certbot failed (called once, reason printed); a failed purchase keeps the code of hostinger.py.
"""


def say(step, msg):
    print("[%s] %s" % (step, msg), flush=True)


def stop(code, msg):
    print("STOP %d: %s" % (code, msg))
    sys.exit(code)


def has_zone(domain):
    s, d = cf.call("GET", "/zones?name=" + domain)
    return s == 200 and bool(d.get("result"))


def public_ip(host):
    try:
        ip = socket.gethostbyname(host)
    except OSError:
        return None
    return None if ipaddress.ip_address(ip).is_private or ip.startswith("100.") else ip


def cert_ok(domain, ip):
    cmd = "echo | openssl s_client -connect %s:443 -servername %s 2>/dev/null | openssl x509 -noout -subject -checkend 1728000" % (ip, domain)
    out = subprocess.run(cmd, shell=True, capture_output=True, text=True).stdout
    return ("CN = " + domain) in out and "will not expire" in out


def pick_profile(want):
    names = sorted(os.path.basename(f)[:-5] for f in glob.glob(os.path.expanduser("~/.config/aapanel/servers/*.json")))
    if want:
        if want not in names:
            stop(5, "no aaPanel profile %r; registered: %s" % (want, names or "none"))
        return want
    if not names:
        stop(5, "no VPS registered. Run ~/.agents/skills/aapanel/scripts/open-register-vps.sh and walk the person through it, then rerun.")
    if len(names) > 1:
        stop(6, "several VPS registered (%s): ask which one, then pass --profile" % ", ".join(names))
    return names[0]


def require_buyable(domain, it, confirmed):
    price = (it.get("pricing") or {}).get("registration_cost")
    if not it.get("registrable"):
        reason = it.get("reason", "unknown")
        if reason.startswith("extension_not_supported"):
            stop(3, "%s is not sold through our Cloudflare API: the captain buys it on Hostinger, adds it to Cloudflare as a zone and sets the nameservers, then rerun." % domain)
        stop(2, "%s not registrable (%s). Try: cf_domain.py search <words>" % (domain, reason))
    if domain.endswith(".shop"):
        stop(3, "%s: the captain buys .shop on Hostinger (cheaper; Cloudflare asks US$%s), adds it to Cloudflare as a zone and sets the nameservers, then rerun." % (domain, price))
    if confirmed is None or float(price) != float(confirmed):
        stop(4, "%s is available: US$%s to register, US$%s per year to renew. Tell the captain the price and wait for his yes, then rerun with --confirm-price %s." % (domain, price, it["pricing"]["renewal_cost"], price))
    return price


def wait_registration(domain):
    for _ in range(30):
        s, d = cf.call("GET", "/accounts/%s/registrar/registrations/%s/registration-status" % (cf.account(), domain))
        r = d.get("result") or {}
        if r.get("completed"):
            if r.get("state") != "succeeded":
                stop(7, "registration ended %s: %s" % (r.get("state"), json.dumps(r.get("error"))))
            return
        time.sleep(6)
    stop(7, "registration still in progress; never buy again, run: cf_domain.py status %s" % domain)


def buy(domain, confirmed):
    it = cf.live_price(domain)
    price = require_buyable(domain, it, confirmed)
    s, d = cf.call("POST", "/accounts/%s/registrar/registrations" % cf.account(), {"domain_name": domain}, {"Prefer": "respond-async"})
    if s not in (200, 201, 202):
        stop(7, "purchase refused: %s" % json.dumps(d.get("errors")))
    say("buy", "ordered %s for US$%s (renews US$%s)" % (domain, price, it["pricing"]["renewal_cost"]))
    wait_registration(domain)


def zip_site(site_dir, zp):
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_DEFLATED) as z:
        for base, _, files in os.walk(site_dir):
            for f in files:
                full = os.path.join(base, f)
                z.write(full, os.path.relpath(full, site_dir))


def publish(p, h, domain, site_dir):
    root = "/www/wwwroot/" + domain
    if site_dir:
        zp = os.path.join(tempfile.mkdtemp(prefix="bd-"), "site.zip")
        zip_site(site_dir, zp)
        p.upload_unzip(root, zp)
        say("site", "published %s" % site_dir)
    else:
        names = [i.split(";")[0] for i in (p.listdir(root).get("FILES") or [])]
        if "index.html" not in names:
            p.save_file(root + "/index.html", PLACEHOLDER % (domain, domain))
            say("site", "placeholder page written (ready for the real files)")


def ensure_zone(domain, confirmed):
    if has_zone(domain):
        say("zone", "%s already on our Cloudflare account, no purchase" % domain)
        return
    buy(domain, confirmed)
    for _ in range(20):
        if has_zone(domain):
            break
        time.sleep(6)
    else:
        stop(7, "zone not visible yet; rerun in a minute")
    say("buy", "zone ready")


def find_vps(opt):
    profile = pick_profile(opt.get("--profile"))
    prof = json.load(open(os.path.expanduser("~/.config/aapanel/servers/%s.json" % profile)))
    ip = opt.get("--ip") or public_ip(urllib.parse.urlparse(prof["url"]).hostname)
    if not ip:
        stop(7, "cannot tell the VPS public IP from profile %s: pass --ip" % profile)
    say("vps", "profile %s, ip %s" % (profile, ip))
    return profile, ip


def point_dns(domain, ip):
    for line in subprocess.run([sys.executable, "-I", os.path.join(HERE, "cf_domain.py"), "dns", domain, ip],
                               capture_output=True, text=True).stdout.splitlines():
        say("dns", line)


def ensure_cert(profile, domain, ip):
    for attempt in range(0 if cert_ok(domain, ip) else 6):
        r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "aa_site.py"), profile, "cert", domain],
                           capture_output=True, text=True)
        out = (r.stdout + r.stderr).strip()
        if "certificate installed" in out:
            say("cert", "installed")
            break
        say("cert", "try %d: %s" % (attempt + 1, out[:140]))
        time.sleep(20)
    else:
        if not cert_ok(domain, ip):
            stop(7, "certificate not issued; check the DNS records and rerun")
        say("cert", "already valid, kept")


def verify_live(domain):
    bad = 0
    for host in (domain, "www." + domain):
        r = subprocess.run(["curl", "-s", "-m", "25", "-L", "-o", "/dev/null", "-w", "%{http_code} %{ssl_verify_result}", "https://%s/" % host],
                           capture_output=True, text=True).stdout.strip()
        say("verify", "https://%s/ -> %s" % (host, r))
        bad += not r.startswith("200 0")
    if bad:
        stop(7, "verify not green (a 525 means set the Cloudflare SSL mode to Full); rerun to retry")


def run_step(name, script, args, **env):
    r = subprocess.run([sys.executable, "-I", os.environ.get(name, os.path.join(HERE, script)), *args], capture_output=True, text=True, env=dict(os.environ, **env))
    for line in r.stdout.splitlines() + r.stderr.splitlines():
        say(script.split(".")[0], line)
    return r.returncode


def this_vps_ip(opt):
    ip = opt.get("--ip") or os.environ.get("GO_IP", "")
    if ip:
        return ip
    out = subprocess.run(["ip", "-4", "route", "get", "192.0.2.1"], capture_output=True, text=True).stdout.split()
    return out[out.index("src") + 1] if "src" in out else stop(7, "cannot tell this VPS public IP: pass --ip")


def shop(domain, opt):
    ip = this_vps_ip(opt)
    buy_args = ["buy", domain] + (["--confirm-price", opt["--confirm-price"]] if "--confirm-price" in opt else [])
    code = run_step("GO_HOSTINGER", "hostinger.py", buy_args)
    if code:
        stop(code, "the purchase step stopped, its message is above. Nothing ran after it and nothing was tried again. If %s is already yours in another account, rerun with --site-only." % domain)
    if run_step("GO_HOSTINGER", "hostinger.py", ["dns", domain, ip]):
        stop(7, "DNS not set on Hostinger; rerun")
    site_here(domain, opt, ip)


def site_only(domain, opt):
    ip = this_vps_ip(opt)
    say("dns", "not touched: the A records for %s and www.%s must point to %s" % (domain, domain, ip))
    site_here(domain, opt, ip)


def site_here(domain, opt, ip):
    site = ["--site-dir", opt["--site-dir"]] if "--site-dir" in opt else []
    for _ in range(int(os.environ.get("GO_TRIES", "10"))):
        code = run_step("GO_VPS_SITE", "vps_site.py", [domain, *site], BUY_IP=ip)
        if code != 3:
            break
        time.sleep(float(os.environ.get("GO_WAIT", "30")))
    if code == 3:
        stop(7, "the site is not live yet (DNS may still be spreading); rerun")
    if code:
        stop(code, "the site step failed, its message is above; it was not tried again")
    say("done", "live: https://%s/" % domain)


def main(a):
    if not a or a[0].startswith("-"):
        sys.exit(USO)
    try:
        domain = check_domain(a[0])
    except ValueError as error:
        stop(7, str(error))
    rest = [x for x in a[1:] if x != "--site-only"]
    opt = dict(zip(rest[::2], rest[1::2]))
    if "--site-dir" in opt and not os.path.isdir(opt["--site-dir"]):
        stop(7, "--site-dir %s is not a folder; nothing was bought or changed" % opt["--site-dir"])
    if "--site-only" in a:
        return site_only(domain, opt)
    if domain.endswith(".shop"):
        return shop(domain, opt)
    load_cloudflare()

    ensure_zone(domain, opt.get("--confirm-price"))
    profile, ip = find_vps(opt)

    p, h = aa.login(profile)
    aa.main([profile, "ensure", domain])
    publish(p, h, domain, opt.get("--site-dir"))

    point_dns(domain, ip)
    ensure_cert(profile, domain, ip)
    verify_live(domain)
    say("done", "live: https://%s/" % domain)


if __name__ == "__main__":
    main(sys.argv[1:])
