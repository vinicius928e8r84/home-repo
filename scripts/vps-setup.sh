#!/usr/bin/env bash
set -euo pipefail
HERDR_VERSION="${HERDR_VERSION:-0.9.5}"
PI_VERSION="${PI_VERSION:-1.10.0}"
SESSION="${TIME_REMOTE_SESSION:-${CREW_REMOTE_SESSION:-time}}"
CREW_HOME="${TIME_HOME:-${CREW_HOME:-$HOME/.local/share/crew}}"
HERDR="$CREW_HOME/bin/herdr"
PI="$CREW_HOME/bin/pi"
PI_AGENT_DIR="$CREW_HOME/pi-agent"
STATE_DIR="${TIME_REMOTE_DIR:-${CREW_REMOTE_DIR:-$HOME/crew-state}}"
GH_OWNER="${GH_OWNER:?passe GH_OWNER=<dono dos repos no GitHub>}"
MODEL="${MODEL:-claude-bridge/claude-sonnet-5-6}"
NODE_MAJOR="${NODE_MAJOR:-24}"
PLAYWRIGHT_VERSION="${PLAYWRIGHT_VERSION:-1.63.0}"
UV_VERSION="${UV_VERSION:-0.13.13}"
UV_SHA256_X86_64="f5721ccf97321af0b405ca7d615a830a332848e3dfb293bcd93e95c829ab37a9"
UV_SHA256_AARCH64="0fde2c32458c8679c6abfd391a99a3c313527d777859ac2331aa9882bff0aa9e"
CLAUDE_CODE_VERSION="${CLAUDE_CODE_VERSION:-2.1.340}"
QUOTA_AXI_VERSION="${QUOTA_AXI_VERSION:-0.1.69}"
RUFF_VERSION="${RUFF_VERSION:-0.17.6}"
APT_PACKAGES="${APT_PACKAGES:-ca-certificates curl wget git jq ripgrep fd-find tmux ffmpeg unzip zip htop lsof rsync make build-essential cron python3 python3-pip python3-venv xvfb fonts-dejavu-core}"
export PATH="$CREW_HOME/bin:$HOME/.local/bin:/opt/factory/toolchain/bin:$PATH"

step() { printf '\n== %s\n' "$*"; }

step "base packages (apt, sudo)"
sudo -n true || { echo "FAILED: sudo without a password is needed for the apt steps" >&2; exit 1; }
missing=""
for pkg in $APT_PACKAGES; do dpkg -s "$pkg" >/dev/null 2>&1 || missing="$missing $pkg"; done
if [ -n "$missing" ]; then
  sudo -n apt-get update -qq </dev/null
  read -ra wanted <<< "$missing"
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq "${wanted[@]}" </dev/null
else
  echo "already there"
fi
[ -e /usr/local/bin/fd ] || [ ! -x /usr/bin/fdfind ] || sudo -n ln -s /usr/bin/fdfind /usr/local/bin/fd

step "Node $NODE_MAJOR (nodesource; every CI workflow of the repos uses Node 24)"
if [ "$(node -p 'process.versions.node.split(".")[0]' 2>/dev/null || true)" = "$NODE_MAJOR" ]; then
  echo "already there"
else
  if [ -f /etc/apt/sources.list.d/nodesource.sources ]; then
    sudo -n sed -i "s#node_[0-9]*\.x#node_$NODE_MAJOR.x#" /etc/apt/sources.list.d/nodesource.sources
    sudo -n apt-get update -qq </dev/null
  else
    curl -fsSL "https://deb.nodesource.com/setup_$NODE_MAJOR.x" | sudo -n -E bash -
  fi
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq nodejs </dev/null
fi
node -v

step "uv $UV_VERSION (release tarball, sha256 checked), GitHub CLI and Tailscale (signed apt repositories), Claude Code $CLAUDE_CODE_VERSION (npm, version pinned); each installed only when missing, an existing install is kept as it is"
if ! command -v uv >/dev/null; then
  case "$(uname -m)" in
    x86_64) uv_target=x86_64-unknown-linux-gnu; uv_sum="$UV_SHA256_X86_64" ;;
    aarch64) uv_target=aarch64-unknown-linux-gnu; uv_sum="$UV_SHA256_AARCH64" ;;
    *) echo "no uv build for $(uname -m)" >&2; exit 1 ;;
  esac
  tmp="$(mktemp -d)"
  curl -fsSL "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-$uv_target.tar.gz" -o "$tmp/uv.tar.gz"
  echo "$uv_sum  $tmp/uv.tar.gz" | sha256sum -c -
  tar -xzf "$tmp/uv.tar.gz" -C "$tmp"
  mkdir -p "$HOME/.local/bin"
  install -m 755 "$tmp/uv-$uv_target/uv" "$tmp/uv-$uv_target/uvx" "$HOME/.local/bin/"
  rm -rf "$tmp"
fi
if ! command -v gh >/dev/null; then
  sudo -n mkdir -p -m 755 /etc/apt/keyrings
  curl -fsSL https://cli.github.com/packages/githubcli-archive-keyring.gpg | sudo -n tee /etc/apt/keyrings/githubcli-archive-keyring.gpg >/dev/null
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/githubcli-archive-keyring.gpg] https://cli.github.com/packages stable main" | sudo -n tee /etc/apt/sources.list.d/github-cli.list >/dev/null
  sudo -n apt-get update -qq </dev/null
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq gh </dev/null
fi
if ! command -v tailscale >/dev/null; then
  ts_id="$(. /etc/os-release && echo "$ID")"
  ts_codename="$(. /etc/os-release && echo "$VERSION_CODENAME")"
  curl -fsSL "https://pkgs.tailscale.com/stable/$ts_id/$ts_codename.noarmor.gpg" | sudo -n tee /usr/share/keyrings/tailscale-archive-keyring.gpg >/dev/null
  echo "deb [signed-by=/usr/share/keyrings/tailscale-archive-keyring.gpg] https://pkgs.tailscale.com/stable/$ts_id $ts_codename main" | sudo -n tee /etc/apt/sources.list.d/tailscale.list >/dev/null
  sudo -n apt-get update -qq </dev/null
  sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y -qq tailscale </dev/null
fi
if ! command -v claude >/dev/null; then
  mkdir -p "$HOME/.local"
  npm install -g --silent --no-audit --no-fund --prefix "$HOME/.local" "@anthropic-ai/claude-code@$CLAUDE_CODE_VERSION" </dev/null
fi
command -v uv gh tailscale claude
uv --version
claude --version

step "directories"
mkdir -p "$CREW_HOME/bin" "$PI_AGENT_DIR" "$STATE_DIR" "$HOME/worktrees" "$HOME/.config/systemd/user"

step "herdr $HERDR_VERSION in $HERDR"
if [ "$("$HERDR" --version 2>/dev/null || true)" = "herdr $HERDR_VERSION" ]; then
  echo "already there"
else
  case "$(uname -m)" in x86_64) asset=linux-x86_64 ;; aarch64) asset=linux-aarch64 ;; *) echo "no herdr build for $(uname -m)" >&2; exit 1 ;; esac
  tmp="$(mktemp -d)"
  curl -fsSL https://herdr.dev/latest.json -o "$tmp/latest.json"
  read -r url sum < <(python3 - "$tmp/latest.json" "$HERDR_VERSION" "$asset" <<'PY'
import json, sys
data = json.load(open(sys.argv[1]))
rel = data["releases"][sys.argv[2]]
print(rel["assets"][sys.argv[3]], rel.get("sha256", {}).get(sys.argv[3]) or data["sha256"][sys.argv[3]])
PY
)
  curl -fsSL "$url" -o "$tmp/herdr"
  echo "$sum  $tmp/herdr" | sha256sum -c -
  chmod +x "$tmp/herdr"
  mv -f "$tmp/herdr" "$HERDR.new" && mv -f "$HERDR.new" "$HERDR"
  rm -rf "$tmp"
fi
"$HERDR" --version

step "herdr does not restore agents (the spawn command is the one way back; this holds for every herdr session here)"
python3 - "${HERDR_CONFIG_PATH:-$HOME/.config/herdr/config.toml}" <<'PY'
import os, re, sys
path = sys.argv[1]
text = open(path, encoding="utf-8").read() if os.path.exists(path) else ""
line = "resume_agents_on_restore = false"
if re.search(r"(?m)^resume_agents_on_restore\s*=", text):
    text = re.sub(r"(?m)^resume_agents_on_restore\s*=.*$", line, text)
elif re.search(r"(?m)^\[session\]\s*$", text):
    text = re.sub(r"(?m)^\[session\]\s*$", "[session]\n" + line, text, count=1)
else:
    text = text.rstrip("\n") + ("\n\n" if text.strip() else "") + "[session]\n" + line + "\n"
os.makedirs(os.path.dirname(path), exist_ok=True)
with open(path, "w", encoding="utf-8") as f:
    f.write(text)
PY
"$HERDR" config check

step "systemd user service time-herdr (session $SESSION), in place of crew-herdr"
cat > "$CREW_HOME/bin/crew-herdr-run" <<'EOF'
#!/usr/bin/env bash
herdr="$1"
session="$2"
told=0
while "$herdr" --session "$session" status server 2>/dev/null | grep -q 'status: running'; do
  [ "$told" = 1 ] || echo "herdr session $session is served from outside this unit; waiting for it to stop"
  told=1
  sleep 5
done
exec "$herdr" --session "$session" server
EOF
chmod +x "$CREW_HOME/bin/crew-herdr-run"
cat > "$HOME/.config/systemd/user/time-herdr.service" <<EOF
[Unit]
Description=Herdr headless server for the Time workers (session $SESSION)

[Service]
Type=simple
Environment=PATH=$CREW_HOME/bin:$HOME/.local/bin:/opt/factory/toolchain/bin:/usr/local/bin:/usr/bin:/bin
Environment=HERDR_SESSION=$SESSION
WorkingDirectory=$HOME
ExecStart=$CREW_HOME/bin/crew-herdr-run $HERDR $SESSION
Restart=on-failure
RestartSec=5
OOMPolicy=continue

[Install]
WantedBy=default.target
EOF
systemctl --user daemon-reload
if [ -f "$HOME/.config/systemd/user/crew-herdr.service" ]; then
  systemctl --user disable --now crew-herdr.service
fi
systemctl --user enable time-herdr.service
if [ "$(loginctl show-user "$USER" -p Linger --value 2>/dev/null)" != "yes" ]; then
  loginctl enable-linger "$USER" || echo "WARNING: could not enable linger; the server will stop when the last login ends" >&2
fi
systemctl --user start time-herdr.service
for _ in $(seq 1 20); do
  "$HERDR" --session "$SESSION" status server 2>/dev/null | grep -q 'status: running' && break
  sleep 1
done
"$HERDR" --session "$SESSION" status server

step "pi $PI_VERSION for crew, agent directory $PI_AGENT_DIR"
if [ "$("$CREW_HOME/pi/node_modules/.bin/pi" --version 2>/dev/null | tail -1 || true)" = "$PI_VERSION" ]; then
  echo "already there"
else
  mkdir -p "$CREW_HOME/pi"
  npm install --silent --no-audit --no-fund --prefix "$CREW_HOME/pi" "@earendil-works/pi-coding-agent@$PI_VERSION" </dev/null
fi
printf '%s\n' '#!/usr/bin/env bash' \
  "export PI_CODING_AGENT_DIR=\"$PI_AGENT_DIR\"" \
  "export PATH=\"$CREW_HOME/bin:$HOME/.local/bin:/opt/factory/toolchain/bin:\$PATH\"" \
  "exec \"$CREW_HOME/pi/node_modules/.bin/pi\" \"\$@\"" > "$PI"
chmod +x "$PI"
"$PI" --version | tail -1

step "herdr integration for pi (in $PI_AGENT_DIR/extensions)"
PI_CODING_AGENT_DIR="$PI_AGENT_DIR" "$HERDR" integration install pi
PI_CODING_AGENT_DIR="$PI_AGENT_DIR" "$HERDR" integration status | grep -E '^pi:'

step "repos from repos.json"
clone_or_fetch() {
  local dir="$1" name="$2"
  if [ -d "$dir/.git" ]; then
    git -C "$dir" fetch --quiet origin && echo "$dir: already cloned, fetched"
  else
    git clone --quiet "https://github.com/$GH_OWNER/$name" "$dir" </dev/null && echo "$dir: cloned"
  fi
}
clone_or_fetch "$HOME/home-repo" home-repo
clone_or_fetch "$HOME/Nova-AI" Nova-AI
clone_or_fetch "$HOME/PerpetualMiner" PerpetualMiner
if [ -n "${PESSOAL_REPO:-}" ]; then
  clone_or_fetch "$HOME/pessoal" "$PESSOAL_REPO"
else
  echo "private folder NOT cloned: pass PESSOAL_REPO=<name> (gh repo list --visibility private shows which)"
fi

step "pi-claude-bridge"
if grep -q 'pi-claude-bridge' "$PI_AGENT_DIR/settings.json" 2>/dev/null; then
  echo "already in settings"
else
  "$PI" install npm:pi-claude-bridge </dev/null
fi
git -C "$HOME/home-repo" show origin/main:scripts/pi_modelos_novos.py | python3 - --pi-ai "$CREW_HOME/pi/node_modules/@earendil-works/pi-ai" "$PI_AGENT_DIR"
"$PI" list </dev/null

step "lavish-axi for the Mesa (global, in $HOME/.local/bin, so the vigia does not pay for npx on every round; keep in step with VERSAO_DO_LAVISH in scripts/crew_mesa.py)"
LAVISH_VERSION="${LAVISH_VERSION:-0.1.99}"
if [ "$(lavish-axi --version 2>/dev/null | tail -1 || true)" = "$LAVISH_VERSION" ]; then
  echo "already there"
else
  npm install -g --silent --no-audit --no-fund --prefix "$HOME/.local" "lavish-axi@$LAVISH_VERSION" </dev/null
fi
lavish-axi --version | tail -1

step "pods: rented machines on demand (docs/pods.md)"
ln -sfn "$HOME/home-repo/scripts/pods/pods.py" "$HOME/.local/bin/pods"

step "compaction override in $PI_AGENT_DIR/settings.json for every model of model_routing.json (scripts/crew_compactacao.py from origin/main)"
routing="$(mktemp)"
git -C "$HOME/home-repo" show origin/main:model_routing.json > "$routing"
git -C "$HOME/home-repo" show origin/main:scripts/crew_compactacao.py | python3 - --pi "$PI" "$PI_AGENT_DIR" --roteamento "$routing"
rm -f "$routing"

step "herdr bridge for the PC machine (scripts/vps-ponte.sh from origin/main)"
git -C "$HOME/home-repo" show origin/main:scripts/vps-ponte.sh | CREW_HOME="$CREW_HOME" bash

step "ceifador de sessões sshd paradas (crontab de $USER, a cada 5 minutos; scripts/ceifador-ssh.sh from origin/main)"
mkdir -p "$HOME/.cache/ceifador-ssh"
git -C "$HOME/home-repo" show origin/main:scripts/ceifador-ssh.sh > "$CREW_HOME/bin/ceifador-ssh.new"
chmod +x "$CREW_HOME/bin/ceifador-ssh.new"
mv -f "$CREW_HOME/bin/ceifador-ssh.new" "$CREW_HOME/bin/ceifador-ssh"
{ crontab -l 2>/dev/null | grep -v 'ceifador-ssh' || true; echo "*/5 * * * * $CREW_HOME/bin/ceifador-ssh >> $HOME/.cache/ceifador-ssh/log 2>&1"; } | crontab -
crontab -l | grep 'ceifador-ssh'

step "quota-axi $QUOTA_AXI_VERSION (reads the Claude quota for scripts/crew_cota.py) and ruff $RUFF_VERSION (freios; ruff is linked into /usr/local/bin)"
if [ "$(quota-axi --version 2>/dev/null || true)" = "$QUOTA_AXI_VERSION" ]; then
  echo "quota-axi already there"
else
  npm install -g --silent --no-audit --no-fund --prefix "$HOME/.local" "quota-axi@$QUOTA_AXI_VERSION" </dev/null
fi
quota-axi --version
uv tool install "ruff==$RUFF_VERSION" >/dev/null
[ "$(readlink /usr/local/bin/ruff 2>/dev/null || true)" = "$HOME/.local/bin/ruff" ] || sudo -n ln -sf "$HOME/.local/bin/ruff" /usr/local/bin/ruff
env -i PATH=/usr/local/bin:/usr/bin:/bin ruff --version

step "Chromium $PLAYWRIGHT_VERSION for the proofs (Playwright, system libraries, Xvfb) and the PerpetualMiner e2e"
e2e="$HOME/PerpetualMiner/e2e"
[ -x "$e2e/node_modules/.bin/playwright" ] || (cd "$e2e" && npm ci --silent --no-audit --no-fund </dev/null)
(cd "$e2e" && npm run setup </dev/null >/dev/null)
chromium_starts() { (cd "$e2e" && node -e "require('@playwright/test').chromium.launch().then(b => b.close())") >/dev/null 2>&1; }
chromium_starts || (cd "$e2e" && sudo -n env "PATH=$PATH" npx playwright install-deps chromium </dev/null >/dev/null)
chromium_starts
[ "$(cd "$e2e" && npx playwright --version)" = "Version $PLAYWRIGHT_VERSION" ] || { echo "FAILED: $e2e locks another Playwright than $PLAYWRIGHT_VERSION" >&2; exit 1; }
echo "playwright $PLAYWRIGHT_VERSION"
command -v xvfb-run Xvfb

step "Anki of the PerpetualMiner proofs (Qt offscreen, ~/.cache/pm-anki-de-teste)"
(cd "$HOME/PerpetualMiner" && python3 .agents/skills/verify-perpetualminer/scripts/anki-de-teste.py preparar </dev/null 2>&1 | tail -1)

step "credentials the repos expect (paths and modes only, never values)"
mkdir -p "$HOME/.config/perpetualminer" "$HOME/.config/aapanel/servers" "$HOME/.config/aapanel/credentials" "$HOME/.config/firstmate-secrets" "$HOME/.config/freios"
chmod 700 "$HOME/.config/freios" "$HOME/.config/perpetualminer" "$HOME/.config/aapanel" "$HOME/.config/aapanel/servers" "$HOME/.config/aapanel/credentials" "$HOME/.config/firstmate-secrets"
for rel in .claude/.credentials.json .config/gh/hosts.yml .config/perpetualminer/firebase-adminsdk.json .config/perpetualminer/openai-test.env \
  .config/firstmate-secrets/cloudflare.env .config/aapanel/servers/prod.json .config/aapanel/credentials/prod.password .config/freios/nomes.txt .ssh/id_ed25519 .ssh/id_ed25519_iphone8; do
  if [ -s "$HOME/$rel" ]; then
    chmod 600 "$HOME/$rel"
    echo "ok       ~/$rel ($(stat -c %a "$HOME/$rel"))"
  else
    echo "MISSING  ~/$rel (the owner provides it)"
  fi
done

for alias in windows-pc fm-mac iphone8 vps; do
  if grep -Eq "^[[:space:]]*Host([[:space:]]+[^#]*)?[[:space:]]$alias([[:space:]]|\$)" "$HOME/.ssh/config" 2>/dev/null; then echo "ok       ssh alias $alias"; else echo "MISSING  ssh alias $alias in ~/.ssh/config (the owner provides it)"; fi
done

step "pi answers through $MODEL"
reply="$(cd "$HOME" && timeout 180 "$PI" --model "$MODEL" -p 'Reply with exactly the word: pong' </dev/null 2>&1 | tail -5)"
echo "$reply"
if ! printf '%s' "$reply" | grep -qi pong; then
  echo "FAILED: pi did not answer through $MODEL" >&2
  exit 1
fi

step "done"
echo "time session: $HERDR --session $SESSION"
