---
name: buy-domain
description: Buy a domain and put the site live on our VPS in one run. Say the domain; it checks, buys, points and publishes.
disable-model-invocation: true
---

## One command: `scripts/comprar.py <domain> [--pasta DIR]`

Use this one first. It needs no model in the middle and asks nothing: it quotes Hostinger and Cloudflare together, picks the cheaper first year, refuses anything above R$60, buys at most once, turns auto-renewal off, sets the DNS, and publishes with nginx and HTTPS on this VPS (`vps_site.py`). Running it is the captain's yes for any price up to R$60, so run it only when they asked to buy that exact name. `--so-preco` only shows the prices; `--fornecedor hostinger|cloudflare` forces one.

Judgment is needed only when it prints `PAROU <code>`: tell the captain the text, which says what happened and whether money moved.

- **0** live. **2** invalid or taken: suggest other names. **4** the price moved between the quote and the purchase: rerun. **12** above R$60, nothing bought.
- **3** bought, DNS still spreading: rerun the same command later. **7** a step failed. **8** Hostinger lacks a card or owner details. **10** certbot failed: fix the cause before rerunning.
- **9** a purchase was already sent and its result is unknown. **11** a provider gave no usable answer. In both, `COMPRA: INCERTA` or `PURCHASE: UNKNOWN` means never repeat: the captain checks both accounts and the card first.

Rerunning is safe: a domain already ours is not bought again, and one lock file per domain blocks a second purchase at either provider. Prices are without tax. Dollars become reais at the live rate plus 10% for card tax and spread; with no rate, Cloudflare is left out. A provider with no key is left out too.

Cloudflare needs, once, in `cloudflare.env`: `CF_API_TOKEN` with Registrar Domains Admin, Zone Read and DNS Write; and in the dashboard a default payment method, a default registrant contact and the accepted registration agreement. It sells through the API the extensions its live check accepts, never premium names. Its DNS records are created unproxied, because certbot and the check look for this VPS's own IP.

## The older command: `go.py`

It is the path for aaPanel servers and for `--site-only`. The captain names a domain; one command does the rest and stops where a person is needed, first of all at the price. The scripts hold every mechanical step; you hold judgment: alternatives when a name is taken, and the conversation when the run stops. Run with `python3 -I`.

```
scripts/go.py <domain> [--site-dir DIR] [--profile P] [--ip IP] [--confirm-price USD]
scripts/go.py <domain> --site-only [--site-dir DIR] [--ip IP]
```

A `.shop` never goes to Cloudflare or aaPanel: `go.py` buys it and sets its DNS through Hostinger, then publishes it on this VPS with nginx (sections below). `--site-only` is for any domain already bought, by hand or in another account: it skips the purchase and the DNS, prints the IP that `@` and `www` must point to, and only publishes on this VPS.

It is resumable: after a stop, fix the cause and rerun the same command, except once a purchase was sent and its result is unknown (the output says `PURCHASE: UNKNOWN`, whatever the exit code): then follow "Purchase sent, result unknown" below. It never repeats a purchase (a zone already on our Cloudflare account skips the buy).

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
- **9, purchase already sent**: see "Purchase sent, result unknown".
- **11, Hostinger gave no usable answer** (too slow, cut or not JSON): the `PURCHASE:` line says where the money stands; see "Where the purchase stands".
- **7, a step failed**: the line before it names the step. For a Hostinger step, read its `PURCHASE:` line first; see "Where the purchase stands". A 525 on verify means the Cloudflare SSL mode must be Full; set it in the dashboard.
- **10, certbot failed** (site on this VPS): it was called once and its reason is printed. Fix that cause before rerunning, since Let's Encrypt limits failed tries.

A purchase step that ends with any other code stops everything, with its whole message, and is not tried again. A domain that is already the captain's in another account goes through `--site-only`.

## After it is live

Tell the captain the domain, the price paid, and the expiry date (auto-renew is off, so a reminder is on you). The Cloudflare token needs Registrar Domains (Admin) and Zone DNS (Edit); a missing permission shows as "Authentication error", so ask for that exact one. Revoke or narrow the token when the work ends.

Individual steps run alone through `scripts/cf_domain.py` (`search`, `check`, `buy`, `status`, `dns`, `txt`, `verify`) and `scripts/aa_site.py <profile> ensure|cert|remove <domain>`.

## Hostinger token (for `.shop`)

The owner pastes the token once, hidden, with `python3 -I scripts/hostinger_token.py`. Create it in hPanel > API (https://hpanel.hostinger.com/profile/api, from Hostinger's own API README). The script saves `~/.config/firstmate-secrets/hostinger.env` (mode 600) only after read-only calls accept it, never prints it, and reports how many payment methods and WHOIS profiles the account has. 

`scripts/hostinger.py buy <domain> [--confirm-price X.XX]` buys through the Hostinger API: the first run prints the first-year price, the renewal and the currency (without VAT) and stops (exit 4); it buys only when X.XX equals the live price, after checking a usable payment method and a WHOIS profile for the TLD (exit 8 says which is missing). It then turns privacy on and auto-renewal off and reads both back. A purchase is sent at most once. `status <domain>` reads the portfolio, privacy and auto-renewal; `dns <domain> <ip>` sets A for `@` and `www` and keeps the other records (mail).

### Where the purchase stands

Every stop of `hostinger.py buy` ends with one of these lines. Tell the captain what it says; the exit code alone does not say whether money moved.

- `PURCHASE: NOT SENT`: this run sent nothing. Fix the cause, or wait if Hostinger was slow, and run `buy` again.
- `PURCHASE: NOT BOUGHT`: Hostinger refused it for certain, or was never reached. Fix the cause and run `buy` again.
- `PURCHASE: UNKNOWN`: nobody knows yet whether it was bought. Never repeat; follow "Purchase sent, result unknown".
- `PURCHASE: BOUGHT`: the domain is ours; only privacy and auto-renewal are left to confirm. Run `hostinger.py status <domain>`, which finishes them.

Exit 11 can come with `NOT SENT`, `UNKNOWN` or `BOUGHT`, depending on which call went unanswered. In `dns` it ends with `DNS: NOT CONFIRMED`, which is safe to repeat.

### Purchase sent, result unknown

Before sending, `hostinger.py buy` writes `hostinger-purchases/<domain>.json` next to the token file. While that record exists and the domain is not in the portfolio, every later `buy` refuses with exit 9 and sends nothing. Only two outcomes remove it by themselves, since nothing was bought: Hostinger refused with 401 or 422, or the connection was never opened. A 202, another HTTP error, a timeout, a cut answer or an order that is not `completed` keep it.

Ask the captain to check hPanel: the domain list, the orders and the card charges. If the order exists, is processing or was charged, finish it in hPanel and run `hostinger.py status <domain>`; once the domain is in the portfolio, rerunning `buy` only fixes privacy and auto-renewal. Only when the captain confirms there is no order and no charge, delete the record with the `rm` line the script printed and buy again. Never delete it on your own judgment.

If it stops with "no subscription was changed", the script could not tell which subscription is the domain's: the captain turns that auto-renewal off in hPanel. If `dns` stops with conflicting records, remove the ones it names in hPanel and rerun `dns`.

## This VPS with nginx (any domain, bought by hand or by the script)

`scripts/vps_site.py <domain> [--site-dir DIR]` needs only the name. It writes `/var/www/<domain>` (DIR, or a placeholder page), an HTTP vhost in `/etc/nginx/sites-enabled/<domain>`, `nginx -t`, reload, then certbot (webroot) once `@` and `www` resolve to this VPS's public IP, the HTTPS vhost, `nginx -t`, reload, and checks the new site. After every reload it also checks `perpetualminer.com` and the page Tailscale serves on this machine, and puts the config back if either changes its answer. The vhost listens only on the addresses the current nginx config already uses for ports 80 and 443, never on every address: a bare `listen 443` takes the port from the Tailscale page. With no such address it stops before writing. certbot only issues the certificate and never edits nginx. A config that did not come from this script is never touched. Any nginx failure, or a new site that does not answer 200, puts the previous config back. A rerun with the certificate already there goes straight to the HTTPS vhost. A name that is not a plain domain, or a `--site-dir` that is not a folder, is refused before anything is written. certbot runs once, with a deploy hook that reloads nginx at every renewal; if it fails the script stops with exit 10 and the reason, and the HTTP site stays. If DNS does not point here yet it stops with exit 3 after the site is ready: add one A record for `@` and one for `www` to this VPS's public IP (the script prints it; or `hostinger.py dns <domain> <ip>`) and rerun. Needs `sudo`; overrides for tests are the `BUY_*` variables in the script.
