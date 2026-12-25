---
name: buy-domain
description: Buy a domain and put the site live on our VPS in one run. Say the domain; it checks, buys, points and publishes.
disable-model-invocation: true
---

The captain names a domain; one command does the rest and stops where a person is needed, first of all at the price. The scripts hold every mechanical step; you hold judgment: alternatives when a name is taken, and the conversation when the run stops. Run with `python3 -I`.

```
scripts/go.py <domain> [--site-dir DIR] [--profile P] [--ip IP] [--confirm-price USD]
scripts/go.py <domain> --site-only [--site-dir DIR] [--ip IP]
```

A `.shop` never goes to Cloudflare or aaPanel: `go.py` buys it and sets its DNS through Hostinger, then publishes it on this VPS with nginx (sections below). `--site-only` is for any domain already bought, by hand or in another account: it skips the purchase and the DNS, prints the IP that `@` and `www` must point to, and only publishes on this VPS.

It is resumable: after any stop, fix the cause and rerun the same command. It never repeats a purchase (a zone already on our Cloudflare account skips the buy).

## Price first, then the captain's yes

Every purchase waits for his explicit yes to the live price: the first run prints "available: US$X to register, US$Y to renew" and stops (exit 4); tell him both numbers and the renewal month, and only after his yes rerun with `--confirm-price X`. The run refuses when the live price differs from the confirmed one. A "yes" to another name or an older price does not count. Auto-renew stays off and WHOIS privacy on. A purchase is never retried while `in_progress`.

## What it does (every domain except `.shop`)

1. **zone**: skips the purchase when the domain is already ours.
2. **buy**: live check, then registration through the Cloudflare Registrar API once `--confirm-price` matches.
3. **vps**: the single registered aaPanel profile; its public IP feeds the DNS. This run uses that profile without asking, as the captain asked for autonomy; with several profiles it stops (exit 6) so you ask which.
4. **site**: creates the site in aaPanel, publishes `--site-dir` (zipped and unpacked into the webroot), or writes a placeholder page when the site is empty so it is ready for the files.
5. **dns**: proxied A records for `@` and `www`.
6. **cert**: Let's Encrypt, retried while DNS spreads; skipped when the origin already serves a valid one. The certificate is what keeps visitors from seeing another site on the same VPS.
7. **verify**: HTTPS 200 with a valid certificate on `@` and `www`.

Done when the last line reads `[done] live: https://<domain>/`. Afterwards, check that the other sites on that VPS still answer.

## When it stops

- **2, not registrable**: run `scripts/cf_domain.py search <words>` and offer three close alternatives with their live prices.
- **3, buy on Hostinger** (TLDs Cloudflare cannot sell, never `.shop`): the captain buys it there, since it is cheaper, adds the domain to Cloudflare as a free zone and sets the two Cloudflare nameservers at Hostinger. Walk him through it, then rerun `go.py`.
- **4, price to confirm**: see "Price first".
- **5, no VPS registered**: run `~/.agents/skills/aapanel/scripts/open-register-vps.sh` and set the VPS up with the person (the `aapanel` skill owns that wizard), then rerun.
- **6, several VPS**: ask which, rerun with `--profile`.
- **7, a step failed**: the line before it names the step. A 525 on verify means the Cloudflare SSL mode must be Full; set it in the dashboard.
- **10, certbot failed** (site on this VPS): it was called once and its reason is printed. Fix that cause before rerunning, since Let's Encrypt limits failed tries.

A purchase step that ends with any other code stops everything, with its whole message, and is not tried again. A domain that is already the captain's in another account goes through `--site-only`.

## After it is live

Tell the captain the domain, the price paid, and the expiry date (auto-renew is off, so a reminder is on you). The Cloudflare token needs Registrar Domains (Admin) and Zone DNS (Edit); a missing permission shows as "Authentication error", so ask for that exact one. Revoke or narrow the token when the work ends.

Individual steps run alone through `scripts/cf_domain.py` (`search`, `check`, `buy`, `status`, `dns`, `txt`, `verify`) and `scripts/aa_site.py <profile> ensure|cert|remove <domain>`.

## Hostinger token (for `.shop`)

The owner pastes the token once, hidden, with `python3 -I scripts/hostinger_token.py`. Create it in hPanel > API (https://hpanel.hostinger.com/profile/api, from Hostinger's own API README). The script saves `~/.config/firstmate-secrets/hostinger.env` (mode 600) only after read-only calls accept it, never prints it, and reports how many payment methods and WHOIS profiles the account has. 

`scripts/hostinger.py buy <domain> [--confirm-price X.XX]` buys through the Hostinger API: the first run prints the first-year price, the renewal and the currency (without VAT) and stops (exit 4); it buys only when X.XX equals the live price, after checking a usable payment method and a WHOIS profile for the TLD (exit 8 says which is missing). It then turns privacy on and auto-renewal off and reads both back. A purchase is sent once: a 202, an error or a timeout after sending stop with "never repeat, run `status`". `status <domain>` reads the portfolio, privacy and auto-renewal; `dns <domain> <ip>` sets A for `@` and `www` and keeps the other records (mail).

## This VPS with nginx (any domain, bought by hand or by the script)

`scripts/vps_site.py <domain> [--site-dir DIR]` needs only the name. It writes `/var/www/<domain>` (DIR, or a placeholder page), an HTTP vhost in `/etc/nginx/sites-enabled/<domain>`, `nginx -t`, reload, then certbot (webroot) once `@` and `www` resolve to this VPS's public IP, the HTTPS vhost, `nginx -t`, reload, and checks the new site. After every reload it also checks `perpetualminer.com` and the page Tailscale serves on this machine, and puts the config back if either changes its answer. The vhost listens only on the addresses the current nginx config already uses for ports 80 and 443, never on every address: a bare `listen 443` takes the port from the Tailscale page. With no such address it stops before writing. certbot only issues the certificate and never edits nginx. A config that did not come from this script is never touched. Any nginx failure, or a new site that does not answer 200, puts the previous config back. A rerun with the certificate already there goes straight to the HTTPS vhost. A name that is not a plain domain, or a `--site-dir` that is not a folder, is refused before anything is written. certbot runs once, with a deploy hook that reloads nginx at every renewal; if it fails the script stops with exit 10 and the reason, and the HTTP site stays. If DNS does not point here yet it stops with exit 3 after the site is ready: add one A record for `@` and one for `www` to this VPS's public IP (the script prints it; or `hostinger.py dns <domain> <ip>`) and rerun. Needs `sudo`; overrides for tests are the `BUY_*` variables in the script.
