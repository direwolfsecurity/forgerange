#!/usr/bin/env bash
# deploy/classroom/install.sh — ForgeRange on ONE classroom server.
#
# Postgres, the backend and the web pages all on one Ubuntu 24.04 box, with
# nginx as the only door (ports 80/443). No Docker. Analytics (the LRS and
# Grafana) are left out.
#
# It only shows what it would do, unless you add --go.
#
#   sudo bash deploy/classroom/install.sh                    # dry run
#   sudo bash deploy/classroom/install.sh --go               # plain HTTP
#   sudo bash deploy/classroom/install.sh --go \
#        --cert /root/forgerange.crt --key /root/forgerange.key   # HTTPS
#   ... --single-org "Dire Wolf Security"    # one organization owns it all
#
# Run it from a checkout at /opt/forgerange. Running it again later is how
# you update: pull first (as the forgerange user), then --go again. It keeps
# the existing .env and database, applies new migrations, rebuilds the web
# pages and restarts the services.
#
# Secrets (database password, JWT and encryption keys) are made ON this
# server, written only to /opt/forgerange/.env (mode 600), and never printed.

set -euo pipefail

APP_DIR=/opt/forgerange
APP_USER=forgerange
APP_HOME=/var/lib/forgerange
NODE_DIR=/opt/node
NODE_MAJOR=22
DB_NAME=forgerange
DB_USER=forgerange

GO=0
CERT=""
KEY=""
CA_ROOT=""
FIREWALL=0
ORG_NAME=""
SSH_FROM="10.10.35.0/24 172.16.12.0/24"

usage() {
  sed -n '2,22p' "$0" | sed 's/^# \{0,1\}//'
  cat <<'EOF'
Options:
  --go              really do it (without it: dry run)
  --cert FILE       HTTPS certificate (PEM, full chain)
  --key FILE        its private key (PEM)
  --ca-root FILE    the range root certificate (root_ca.crt from ca.lab).
                    Published at http://THIS-SERVER/trust/ with install steps,
                    and linked from the login page. Kept on later runs.
  --single-org NAME one organization owns everything on this server (a
                    classroom). Without it: multi-org, as on a hosted range.
  --firewall        also turn on ufw: 80/443 from anywhere, SSH only from
                    --ssh-from (default: 10.10.35.0/24 172.16.12.0/24)
  --ssh-from "NETS" networks allowed to SSH in when --firewall is used
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    --go) GO=1 ;;
    --cert) CERT="${2:?--cert needs a file}"; shift ;;
    --key) KEY="${2:?--key needs a file}"; shift ;;
    --ca-root) CA_ROOT="${2:?--ca-root needs a file}"; shift ;;
    --firewall) FIREWALL=1 ;;
    --single-org) ORG_NAME="${2:?--single-org needs a name}"; shift ;;
    --ssh-from) SSH_FROM="${2:?--ssh-from needs networks}"; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
  shift
done

say()  { printf '\n== %s\n' "$*"; }
note() { printf '   %s\n' "$*"; }
fail() { printf 'STOP: %s\n' "$*" >&2; exit 1; }

# run CMD...: print it; run it only with --go.
run() {
  if [ "$GO" = 1 ]; then
    printf '   + %s\n' "$*"
    "$@"
  else
    printf '   would run: %s\n' "$*"
  fi
}

# Carry a web proxy and its CA through sudo, if this server needs one to
# reach the internet (school networks often do). Otherwise nothing is added.
PASS_ENV=()
for v in http_proxy https_proxy no_proxy HTTP_PROXY HTTPS_PROXY NO_PROXY \
         NODE_EXTRA_CA_CERTS PIP_CERT REQUESTS_CA_BUNDLE SSL_CERT_FILE; do
  [ -n "${!v:-}" ] && PASS_ENV+=("$v=${!v}")
done

as_app() {
  run sudo -u "$APP_USER" env HOME="$APP_HOME" PATH="$NODE_DIR/bin:/usr/bin:/bin" \
    ${PASS_ENV[@]+"${PASS_ENV[@]}"} "$@"
}

# ---------------------------------------------------------------- checks
say "Checks"
[ "$(id -u)" = 0 ] || fail "run it with sudo"
. /etc/os-release
[ "${ID:-}" = ubuntu ] && [ "${VERSION_ID:-}" = 24.04 ] \
  || fail "this installer is for Ubuntu 24.04 (found ${PRETTY_NAME:-unknown})"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
[ "$HERE" = "$APP_DIR" ] || fail "the checkout must be at $APP_DIR (this one is at $HERE)"
if [ -n "$CERT$KEY" ]; then
  [ -n "$CERT" ] && [ -n "$KEY" ] || fail "give both --cert and --key"
  [ -r "$CERT" ] || fail "cannot read $CERT"
  [ -r "$KEY" ] || fail "cannot read $KEY"
  HTTPS=1
  note "HTTPS with $CERT"
elif [ -r /etc/forgerange/tls/forgerange.crt ] && [ -r /etc/forgerange/tls/forgerange.key ]; then
  # An update: keep the certificate an earlier run installed, so a plain
  # "install.sh --go" never turns HTTPS off. Browsers remember HTTPS (HSTS)
  # for a year and would stop loading the site.
  CERT=/etc/forgerange/tls/forgerange.crt
  KEY=/etc/forgerange/tls/forgerange.key
  HTTPS=1
  note "HTTPS with the certificate already installed ($CERT)"
else
  HTTPS=0
  note "no certificate given: plain HTTP on port 80 (logins cross the network unencrypted)"
fi
if [ -n "$CA_ROOT" ]; then
  [ -r "$CA_ROOT" ] || fail "cannot read $CA_ROOT"
  openssl x509 -in "$CA_ROOT" -noout 2>/dev/null || fail "$CA_ROOT is not a PEM certificate"
  if [ "$HTTPS" = 1 ] && ! openssl verify -CAfile "$CA_ROOT" -untrusted "$CERT" "$CERT" >/dev/null 2>&1; then
    fail "$CERT was not issued under $CA_ROOT (is it the ca.lab root?)"
  fi
fi
case "$(dpkg --print-architecture)" in
  amd64) NODE_ARCH=x64 ;;
  arm64) NODE_ARCH=arm64 ;;
  *) fail "unsupported CPU architecture $(dpkg --print-architecture)" ;;
esac
[ "$GO" = 1 ] && note "mode: --go (making changes)" || note "mode: dry run (nothing changes; add --go)"

# ---------------------------------------------------------------- packages
say "Ubuntu packages"
run apt-get update -q
run env DEBIAN_FRONTEND=noninteractive apt-get install -y -q \
  postgresql nginx python3-venv python3-pip curl ca-certificates xz-utils git
run systemctl enable --now postgresql nginx

# ---------------------------------------------------------------- user
say "Service user $APP_USER"
if id "$APP_USER" >/dev/null 2>&1; then
  note "exists"
else
  run useradd --system --home-dir "$APP_HOME" --create-home --shell /usr/sbin/nologin "$APP_USER"
fi
run mkdir -p "$APP_DIR/uploads"
run chown -R "$APP_USER:$APP_USER" "$APP_DIR"

# ---------------------------------------------------------------- node
say "Node.js $NODE_MAJOR (for building and serving the web pages)"
have_major=""
if [ -x "$NODE_DIR/bin/node" ]; then
  have_major="$("$NODE_DIR/bin/node" -p 'process.versions.node.split(".")[0]')"
fi
if [ "$have_major" = "$NODE_MAJOR" ]; then
  note "already installed: $("$NODE_DIR/bin/node" --version)"
else
  base="https://nodejs.org/dist/latest-v${NODE_MAJOR}.x"
  if [ "$GO" = 1 ]; then
    tmp="$(mktemp -d)"
    curl -fsSL "$base/SHASUMS256.txt" -o "$tmp/SHASUMS256.txt"
    file="$(grep -o "node-v[0-9.]*-linux-${NODE_ARCH}\.tar\.xz" "$tmp/SHASUMS256.txt" | head -1)"
    [ -n "$file" ] || fail "no Linux $NODE_ARCH build listed at $base"
    note "downloading $file"
    curl -fsSL "$base/$file" -o "$tmp/$file"
    (cd "$tmp" && grep " $file\$" SHASUMS256.txt | sha256sum -c --quiet) || fail "checksum mismatch for $file"
    rm -rf "${NODE_DIR:?}.new" && mkdir -p "${NODE_DIR}.new"
    tar -xJf "$tmp/$file" -C "${NODE_DIR}.new" --strip-components=1
    rm -rf "$NODE_DIR" && mv "${NODE_DIR}.new" "$NODE_DIR"
    rm -rf "$tmp"
    note "installed $("$NODE_DIR/bin/node" --version) in $NODE_DIR"
  else
    note "would download the newest Node $NODE_MAJOR from $base (checksum checked) into $NODE_DIR"
  fi
fi

# ---------------------------------------------------------------- python
say "Python venv and packages"
if [ ! -x "$APP_DIR/venv/bin/python" ]; then
  as_app python3 -m venv "$APP_DIR/venv"
fi
as_app "$APP_DIR/venv/bin/pip" install -q --upgrade pip
as_app "$APP_DIR/venv/bin/pip" install -q -r "$APP_DIR/requirements.txt"

# ---------------------------------------------------------------- .env
say "Settings file $APP_DIR/.env"
ENV_FILE="$APP_DIR/.env"
DB_PASS=""
if [ -f "$ENV_FILE" ]; then
  note "exists: kept as it is"
  if [ "$GO" = 1 ]; then
    if grep -q '^FORGERANGE_COOKIE_SECURE=' "$ENV_FILE"; then
      sed -i "s/^FORGERANGE_COOKIE_SECURE=.*/FORGERANGE_COOKIE_SECURE=$([ $HTTPS = 1 ] && echo true || echo false)/" "$ENV_FILE"
    else
      echo "FORGERANGE_COOKIE_SECURE=$([ $HTTPS = 1 ] && echo true || echo false)" >> "$ENV_FILE"
    fi
  fi
else
  if [ "$GO" = 1 ]; then
    DB_PASS="$(openssl rand -hex 24)"
    NEW_ENV=1
    JWT="$(openssl rand -hex 32)"
    FERNET="$(sudo -u "$APP_USER" "$APP_DIR/venv/bin/python" -c \
      'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
    umask 077
    cat > "$ENV_FILE" <<EOF
# Made by deploy/classroom/install.sh. Secrets: never copy this file into git.
POSTGRES_URL=postgresql://$DB_USER:$DB_PASS@127.0.0.1:5432/$DB_NAME
MIGRATION_DATABASE_URL=postgresql://$DB_USER:$DB_PASS@127.0.0.1:5432/$DB_NAME
JWT_SECRET=$JWT
JWT_ALGORITHM=HS256
SERVICE_NAME=forgerange
ENVIRONMENT=classroom
FORGERANGE_FERNET_KEY=$FERNET
# Pages and API are one site behind nginx, so the browser never makes a
# cross-site call. Add an origin here only if another site must call the API.
FORGERANGE_CORS_ORIGINS=http://127.0.0.1
FORGERANGE_COOKIE_SECURE=$([ $HTTPS = 1 ] && echo true || echo false)
FORGERANGE_API_BASE_URL=http://127.0.0.1:8000
# Analytics (Yet Analytics LRS) is not installed in the classroom.
# FORGERANGE_LRS_BASE_URL=
EOF
    umask 022
    chown "$APP_USER:$APP_USER" "$ENV_FILE"
    chmod 600 "$ENV_FILE"
    note "written (secrets made on this server, not shown)"
  else
    note "would write it with a new database password, JWT secret and encryption key"
  fi
fi

# ---------------------------------------------------------------- database
say "PostgreSQL database $DB_NAME"
role_exists="$(sudo -u postgres psql -tAc "SELECT 1 FROM pg_roles WHERE rolname='$DB_USER'" 2>/dev/null || true)"
db_exists="$(sudo -u postgres psql -tAc "SELECT 1 FROM pg_database WHERE datname='$DB_NAME'" 2>/dev/null || true)"
if [ "$role_exists" != 1 ]; then
  if [ "$GO" = 1 ]; then
    if [ -z "$DB_PASS" ]; then
      # .env is from an earlier run that stopped before the role was made.
      DB_PASS="$(sed -n "s|^POSTGRES_URL=postgresql://$DB_USER:\([0-9a-f]*\)@.*|\1|p" "$ENV_FILE")"
      [ -n "$DB_PASS" ] || fail "the database role is missing and POSTGRES_URL in .env is not one this installer wrote"
    fi
    sudo -u postgres psql -v ON_ERROR_STOP=1 -q -c "CREATE ROLE $DB_USER LOGIN PASSWORD '$DB_PASS'"
    note "created role $DB_USER"
  else
    note "would create role $DB_USER (password from .env)"
  fi
elif [ "${NEW_ENV:-0}" = 1 ]; then
  # A new .env was just made for an existing role: give the role its password.
  sudo -u postgres psql -v ON_ERROR_STOP=1 -q -c "ALTER ROLE $DB_USER PASSWORD '$DB_PASS'"
  note "role $DB_USER exists: set its password to the one in the new .env"
fi
if [ "$db_exists" != 1 ]; then
  run sudo -u postgres createdb -O "$DB_USER" "$DB_NAME"
  FRESH=1
else
  has_schema="$(sudo -u postgres psql -d "$DB_NAME" -tAc \
    "SELECT 1 FROM information_schema.schemata WHERE schema_name='forgerange'" 2>/dev/null || true)"
  [ "$has_schema" = 1 ] && FRESH=0 || FRESH=1
fi
if [ "$FRESH" = 1 ]; then
  note "new database: load db/schema.sql, then newer migrations"
  as_app bash -c "set -a; . '$ENV_FILE'; set +a; '$APP_DIR/db/fresh_install.sh'"
else
  note "existing database: apply new migrations only"
  as_app bash -c "set -a; . '$ENV_FILE'; set +a; '$APP_DIR/db/apply.sh'"
fi

# ---------------------------------------------------------------- org mode
say "Organizations"
# set_env KEY VALUE: replace or add one line in .env.
set_env() {
  if grep -q "^$1=" "$ENV_FILE"; then
    sed -i "s|^$1=.*|$1=$2|" "$ENV_FILE"
  else
    echo "$1=$2" >> "$ENV_FILE"
  fi
}
if [ -n "$ORG_NAME" ]; then
  if [ "$GO" = 1 ]; then
    ORG_ID="$(sudo -u "$APP_USER" env HOME="$APP_HOME" bash -c \
      "cd '$APP_DIR' && venv/bin/python scripts/ensure_org.py \"\$0\"" "$ORG_NAME" | tail -1)"
    [[ "$ORG_ID" =~ ^[0-9a-f-]{36}$ ]] || fail "could not create the organization ($ORG_ID)"
    set_env FORGERANGE_ORG_MODE single
    set_env FORGERANGE_ORG_ID "$ORG_ID"
    note "single-org: \"$ORG_NAME\" ($ORG_ID)"
  else
    note "would make sure the organization \"$ORG_NAME\" exists and set single-org mode in .env"
  fi
else
  if [ -f "$ENV_FILE" ] && grep -q '^FORGERANGE_ORG_MODE=single' "$ENV_FILE"; then
    note "single-org (already set in .env; to change it, edit .env by hand)"
  else
    note "multi-org (add --single-org NAME for a classroom)"
  fi
fi

# ---------------------------------------------------------------- web pages
say "Web pages (build into frontend/.next)"
if [ "$GO" = 1 ]; then
  # Empty = same site: the pages call /api on the address they came from.
  echo "NEXT_PUBLIC_API_BASE_URL=" > "$APP_DIR/frontend/.env.local"
  chown "$APP_USER:$APP_USER" "$APP_DIR/frontend/.env.local"
else
  note "would write frontend/.env.local with NEXT_PUBLIC_API_BASE_URL= (same site)"
fi
as_app bash -c "cd '$APP_DIR/frontend' && NEXT_TELEMETRY_DISABLED=1 npm ci --no-audit --no-fund && NEXT_TELEMETRY_DISABLED=1 npm run build"

# ---------------------------------------------------------------- services
say "systemd services"
run install -m 644 "$APP_DIR/deploy/classroom/forgerange.service" /etc/systemd/system/forgerange.service
run install -m 644 "$APP_DIR/deploy/classroom/forgerange-frontend.service" /etc/systemd/system/forgerange-frontend.service
run install -m 644 "$APP_DIR/deploy/classroom/forgerange-practice.service" /etc/systemd/system/forgerange-practice.service
# Checks every Proxmox server each minute, so Admin > Proxmox shows what is online now.
run install -m 644 "$APP_DIR/deploy/systemd/forgerange-node-health.service" /etc/systemd/system/forgerange-node-health.service
SERVICES=(forgerange.service forgerange-frontend.service forgerange-practice.service forgerange-node-health.service)
run systemctl daemon-reload
run systemctl enable "${SERVICES[@]}"
run systemctl restart "${SERVICES[@]}"

# ---------------------------------------------------------------- trust page
# The range root and a page on how to install it, at /trust/ (plain HTTP too,
# so a browser that does not trust the root yet can still get it).
say "Range root certificate (/trust/)"
TRUST_DIR=/etc/forgerange/trust
if [ -n "$CA_ROOT" ]; then
  FP="$(openssl x509 -in "$CA_ROOT" -noout -fingerprint -sha256 | cut -d= -f2 | tr -d ':' | tr 'A-F' 'a-f')"
  if [ "$GO" = 1 ]; then
    install -d -m 755 "$TRUST_DIR"
    openssl x509 -in "$CA_ROOT" -out "$TRUST_DIR/root_ca.crt"
    openssl x509 -in "$CA_ROOT" -outform der -out "$TRUST_DIR/root_ca.der"
    echo "$FP" > "$TRUST_DIR/fingerprint.txt"
    sed "s/@FINGERPRINT@/$FP/" "$APP_DIR/deploy/classroom/trust/index.html" > "$TRUST_DIR/index.html"
    chmod 644 "$TRUST_DIR"/*
    note "published: http://THIS-SERVER/trust/ (SHA-256 $FP)"
  else
    note "would publish $CA_ROOT at /trust/ (SHA-256 $FP)"
  fi
elif [ -r "$TRUST_DIR/root_ca.crt" ]; then
  FP="$(cat "$TRUST_DIR/fingerprint.txt" 2>/dev/null)"
  [ "$GO" = 1 ] && sed "s/@FINGERPRINT@/$FP/" "$APP_DIR/deploy/classroom/trust/index.html" > "$TRUST_DIR/index.html"
  note "keeping the root published earlier (SHA-256 $FP)"
else
  if [ "$GO" = 1 ]; then
    install -d -m 755 "$TRUST_DIR"
    printf '%s\n' '<!doctype html><meta charset="utf-8"><title>Not set up yet</title>' \
      '<body style="font:16px system-ui;max-width:640px;margin:40px auto;padding:0 16px">' \
      '<h1>The range certificate is not published here yet</h1>' \
      '<p>Ask your teacher for the range root certificate (root_ca.crt from ca.lab).</p>' \
      > "$TRUST_DIR/index.html"
    chmod 644 "$TRUST_DIR/index.html"
  fi
  note "none given: /trust/ says it is not set up yet."
  note "Add --ca-root /root/root_ca.crt (copied from ca.lab) to publish it."
fi

# ---------------------------------------------------------------- nginx
say "nginx (the only door: 80, and 443 with a certificate)"
SITE=/etc/nginx/sites-available/forgerange
LOCATIONS=/etc/nginx/snippets/forgerange-locations.conf
run install -m 644 "$APP_DIR/deploy/classroom/nginx-locations.conf" "$LOCATIONS"
if [ "$GO" = 1 ]; then
  cat > /etc/nginx/conf.d/forgerange-upgrade.conf <<'EOF'
# For the console WebSocket (deploy/classroom/nginx-locations.conf).
map $http_upgrade $connection_upgrade {
    default upgrade;
    ''      close;
}
EOF
  if [ "$HTTPS" = 1 ]; then
    install -d -m 750 /etc/forgerange/tls
    if [ "$CERT" != /etc/forgerange/tls/forgerange.crt ]; then
      install -m 644 "$CERT" /etc/forgerange/tls/forgerange.crt
      install -m 600 "$KEY" /etc/forgerange/tls/forgerange.key
    fi
    cat > "$SITE" <<EOF
# Written by deploy/classroom/install.sh
server {
    listen 80 default_server;
    server_name _;
    # The range root and its install page stay on plain HTTP: a browser that
    # does not trust the root yet must still be able to fetch it.
    location = /trust {
        return 301 /trust/;
    }
    location ^~ /trust/ {
        alias /etc/forgerange/trust/;
        index index.html;
    }
    # dw-register (range packages direwolf-register, direwolf-redcell) on team
    # servers and red Kali boxes also stays on plain HTTP: a fresh box may not
    # trust the range root yet. POST only. The team comes from the box's
    # source address (or a one-time code), so pass the real one, unappended.
    location = /api/enroll {
        limit_except POST { deny all; }
        client_max_body_size 16k;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto http;
    }
    # dw-beacon (range package dw-beacon) on a box the red cell has taken calls
    # home over HTTPS (served by the 443 block below, via the shared app
    # locations). This plain-HTTP POST path stays only as a fallback for a
    # beacon installed with --insecure; it keeps the real source address.
    location = /api/beacon {
        limit_except POST { deny all; }
        client_max_body_size 8k;
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host \$host;
        proxy_set_header X-Real-IP \$remote_addr;
        proxy_set_header X-Forwarded-For \$remote_addr;
        proxy_set_header X-Forwarded-Proto http;
    }
    location / {
        return 301 https://\$host\$request_uri;
    }
}
server {
    # nginx 1.24 (Ubuntu 24.04) spells http2 on the listen line.
    listen 443 ssl http2 default_server;
    server_name _;
    ssl_certificate     /etc/forgerange/tls/forgerange.crt;
    ssl_certificate_key /etc/forgerange/tls/forgerange.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    add_header Strict-Transport-Security "max-age=31536000" always;
    include $LOCATIONS;
}
EOF
  else
    cat > "$SITE" <<EOF
# Written by deploy/classroom/install.sh (no certificate: plain HTTP)
server {
    listen 80 default_server;
    server_name _;
    include $LOCATIONS;
}
EOF
  fi
  ln -sf "$SITE" /etc/nginx/sites-enabled/forgerange
  rm -f /etc/nginx/sites-enabled/default
  nginx -t
  systemctl reload nginx
  note "site written: $SITE"
else
  note "would write $SITE ($([ $HTTPS = 1 ] && echo 'HTTPS on 443, 80 redirects' || echo 'HTTP on 80'))"
  note "and remove nginx's default site"
fi

# ---------------------------------------------------------------- firewall
say "Firewall (ufw)"
if [ "$FIREWALL" = 1 ]; then
  for net in $SSH_FROM; do
    run ufw allow from "$net" to any port 22 proto tcp
  done
  run ufw allow 80/tcp
  run ufw allow 443/tcp
  run ufw --force enable
else
  note "left alone. With --firewall: 80/443 open, SSH only from: $SSH_FROM"
fi

# ---------------------------------------------------------------- done
say "Done"
if [ "$GO" = 1 ]; then
  # The first start can take a while (Python loads everything once): wait up to 30 s.
  health=""
  for _ in $(seq 1 30); do
    health="$(curl -fsS http://127.0.0.1:8000/health 2>/dev/null)" && break
    health=""
    sleep 1
  done
  if [ -n "$health" ]; then
    note "backend answers: $health"
  else
    note "backend did not answer within 30 s: journalctl -u forgerange -n 50 --no-pager"
  fi
  note "Make your first admin login (asks for the password):"
  note "  cd $APP_DIR && sudo -u $APP_USER venv/bin/python scripts/create_user.py YOURNAME"
else
  note "Nothing was changed. Add --go to do it."
fi
