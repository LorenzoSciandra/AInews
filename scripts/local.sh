#!/usr/bin/env bash
# Gestione dell'ambiente locale di AI News senza Docker.
# PostgreSQL arriva da conda-forge (micromamba) e Python da uv: tutto resta in .runtime/.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
RUNTIME="$ROOT/.runtime"
PGBIN="$RUNTIME/pg/bin"
PGDATA="$RUNTIME/pgdata"
LOGS="$RUNTIME/logs"
PIDS="$RUNTIME/pids"
UV="${UV:-$(command -v uv || echo "$HOME/.local/bin/uv")}"
mkdir -p "$LOGS" "$PIDS"

load_env() {
  if [[ -f "$ROOT/.env" ]]; then
    set -a; # shellcheck disable=SC1091
    source "$ROOT/.env"; set +a
  fi
  POSTGRES_PORT="${POSTGRES_PORT:-5433}"
  POSTGRES_USER="${POSTGRES_USER:-ainews}"
  POSTGRES_DB="${POSTGRES_DB:-ainews}"
  WEB_PORT="${AINEWS_WEB_PORT:-8000}"
}

need_uv() {
  if [[ ! -x "$UV" ]]; then
    echo "uv non trovato. Installalo: https://docs.astral.sh/uv/getting-started/installation/" >&2
    exit 1
  fi
}

install_postgres() {
  if [[ -x "$PGBIN/postgres" ]]; then return; fi
  echo "→ Installo PostgreSQL 17 da conda-forge in .runtime/pg (una sola volta)…"
  mkdir -p "$RUNTIME/bin"
  if [[ ! -x "$RUNTIME/bin/micromamba" ]]; then
    curl -sL https://micro.mamba.pm/api/micromamba/linux-64/latest | tar -xj -C "$RUNTIME" bin/micromamba
  fi
  MAMBA_ROOT_PREFIX="$RUNTIME/mamba" "$RUNTIME/bin/micromamba" create -y -q -p "$RUNTIME/pg" -c conda-forge "postgresql=17"
}

write_env() {
  if [[ -f "$ROOT/.env" ]]; then echo "→ .env già presente, lo lascio com'è"; return; fi
  echo "→ Creo .env con segreti casuali (non versionarlo)"
  local secret pgpass
  secret="$(head -c 48 /dev/urandom | base64 | tr -d '/+=\n' | head -c 50)"
  pgpass="$(head -c 24 /dev/urandom | base64 | tr -d '/+=\n' | head -c 24)"
  sed -e "s|^DJANGO_SECRET_KEY=.*|DJANGO_SECRET_KEY=$secret|" \
      -e "s|^POSTGRES_PASSWORD=.*|POSTGRES_PASSWORD=$pgpass|" \
      "$ROOT/.env.example" > "$ROOT/.env"
  chmod 600 "$ROOT/.env"
}

db_init() {
  load_env
  if [[ -f "$PGDATA/PG_VERSION" ]]; then return; fi
  echo "→ Inizializzo il cluster PostgreSQL in .runtime/pgdata"
  local pwfile; pwfile="$(mktemp)"; chmod 600 "$pwfile"
  printf '%s' "$POSTGRES_PASSWORD" > "$pwfile"
  "$PGBIN/initdb" -D "$PGDATA" -U "$POSTGRES_USER" --pwfile="$pwfile" -A scram-sha-256 -E UTF8 --locale=C.UTF-8 >/dev/null
  rm -f "$pwfile"
  cat >> "$PGDATA/postgresql.conf" <<EOF
listen_addresses = '127.0.0.1'
port = $POSTGRES_PORT
unix_socket_directories = '$RUNTIME'
timezone = 'UTC'
EOF
  db_start
  PGPASSWORD="$POSTGRES_PASSWORD" "$PGBIN/createdb" -h 127.0.0.1 -p "$POSTGRES_PORT" -U "$POSTGRES_USER" "$POSTGRES_DB"
}

db_running() { "$PGBIN/pg_ctl" -D "$PGDATA" status >/dev/null 2>&1; }

db_start() {
  load_env
  if db_running; then return; fi
  "$PGBIN/pg_ctl" -D "$PGDATA" -l "$LOGS/postgres.log" -w start >/dev/null
  echo "→ PostgreSQL avviato su 127.0.0.1:$POSTGRES_PORT"
}

db_stop() {
  if db_running; then "$PGBIN/pg_ctl" -D "$PGDATA" -m fast -w stop >/dev/null; echo "→ PostgreSQL arrestato"; fi
}

manage() { (cd "$ROOT" && "$UV" run --frozen python manage.py "$@"); }

start_proc() {
  local name="$1"; shift
  local pidfile="$PIDS/$name.pid"
  if [[ -f "$pidfile" ]] && kill -0 "$(cat "$pidfile")" 2>/dev/null; then
    echo "→ $name già in esecuzione (pid $(cat "$pidfile"))"; return
  fi
  # setsid: il processo diventa capo di un gruppo, così stop può fermarlo insieme ai figli.
  # Si avvia direttamente l'eseguibile del .venv (niente "uv run" intermedio che non inoltra i segnali).
  local exe="$1"; shift
  [[ -x "$ROOT/.venv/bin/$exe" ]] && exe="$ROOT/.venv/bin/$exe"
  cd "$ROOT"
  setsid nohup "$exe" "$@" >>"$LOGS/$name.log" 2>&1 </dev/null &
  echo $! > "$pidfile"
  cd - >/dev/null
  echo "→ $name avviato (pid $(cat "$pidfile"), log in .runtime/logs/$name.log)"
}

stop_proc() {
  local name="$1" pidfile="$PIDS/$1.pid"
  if [[ -f "$pidfile" ]]; then
    local pid; pid="$(cat "$pidfile")"
    if kill -0 "$pid" 2>/dev/null; then
      kill -TERM -- "-$pid" 2>/dev/null || kill -TERM "$pid" 2>/dev/null || true
      for _ in $(seq 1 30); do kill -0 "$pid" 2>/dev/null || break; sleep 0.5; done
      kill -0 "$pid" 2>/dev/null && { kill -KILL -- "-$pid" 2>/dev/null || kill -KILL "$pid" 2>/dev/null; } || true
      echo "→ $name arrestato"
    fi
    rm -f "$pidfile"
  fi
}

cmd="${1:-help}"; shift || true
case "$cmd" in
  setup)
    need_uv
    (cd "$ROOT" && "$UV" sync --frozen && "$UV" run --frozen playwright install chromium --only-shell)
    install_postgres
    write_env
    db_init
    db_start
    manage migrate --noinput
    manage bootstrap
    manage collectstatic --noinput >/dev/null
    echo "✓ Ambiente pronto. Crea il curatore con: scripts/local.sh curatore"
    ;;
  curatore)
    load_env; db_start
    manage createsuperuser
    ;;
  restart)
    # Il riavvio applicativo non interrompe le connessioni PostgreSQL.
    stop_proc scheduler; stop_proc agenti; stop_proc worker; stop_proc web
    exec "$ROOT/scripts/local.sh" start
    ;;
  start)
    load_env; db_start
    manage migrate --noinput
    manage collectstatic --noinput >/dev/null
    start_proc web gunicorn ainews.wsgi:application --bind "127.0.0.1:$WEB_PORT" --workers 2 --access-logfile - --graceful-timeout 10
    # Gli agenti lavorano a parte: un giro dura minuti e non deve fermare la raccolta.
    start_proc worker python manage.py run_worker --escludi agents
    start_proc agenti python manage.py run_worker --solo agents
    start_proc scheduler python manage.py run_scheduler
    echo "✓ Sito su http://127.0.0.1:$WEB_PORT/  ·  redazione su http://127.0.0.1:$WEB_PORT/redazione/"
    ;;
  stop)
    stop_proc scheduler; stop_proc agenti; stop_proc worker; stop_proc web
    db_stop
    ;;
  status)
    load_env
    db_running && echo "PostgreSQL: attivo" || echo "PostgreSQL: fermo"
    for p in web worker agenti scheduler; do
      if [[ -f "$PIDS/$p.pid" ]] && kill -0 "$(cat "$PIDS/$p.pid")" 2>/dev/null; then echo "$p: attivo (pid $(cat "$PIDS/$p.pid"))"; else echo "$p: fermo"; fi
    done
    db_running && manage check_health || true
    ;;
  db-start) db_start ;;
  db-stop) db_stop ;;
  manage) load_env; db_start; manage "$@" ;;
  backup)
    load_env; db_start
    mkdir -p "$ROOT/backup"
    out="$ROOT/backup/ainews-$(date -u +%Y%m%dT%H%M%SZ).dump"
    PGPASSWORD="$POSTGRES_PASSWORD" "$PGBIN/pg_dump" -h 127.0.0.1 -p "$POSTGRES_PORT" -U "$POSTGRES_USER" -Fc -f "$out" "$POSTGRES_DB"
    chmod 600 "$out"
    echo "✓ Backup scritto in $out"
    ;;
  restore)
    load_env; db_start
    file="${1:?Indica il file .dump da ripristinare}"
    target="${2:-}"
    replace="${3:-}"
    if [[ -z "$target" ]] || [[ -n "$replace" && "$replace" != "--sostituisci" ]] || (( $# > 3 )); then
      echo "Uso: scripts/local.sh restore FILE DATABASE [--sostituisci]" >&2
      echo "  Il database va sempre indicato. Per sovrascrivere quello in uso ($POSTGRES_DB):" >&2
      echo "  scripts/local.sh stop; scripts/local.sh restore FILE $POSTGRES_DB --sostituisci" >&2
      exit 2
    fi
    if [[ "$target" == "$POSTGRES_DB" ]]; then
      [[ "$replace" == "--sostituisci" ]] || { echo "Il database in uso si sovrascrive solo con --sostituisci." >&2; exit 2; }
      for p in web worker agenti scheduler; do
        if [[ -f "$PIDS/$p.pid" ]] && kill -0 "$(cat "$PIDS/$p.pid")" 2>/dev/null; then
          echo "$p è attivo: ferma prima sito e worker (scripts/local.sh stop)." >&2; exit 1
        fi
      done
    fi
    # Verifica l'indice dell'archivio prima di intervenire sul database.
    [[ -s "$file" ]] || { echo "Backup assente o vuoto" >&2; exit 1; }
    "$PGBIN/pg_restore" --list -- "$file" >/dev/null
    if [[ "$target" != "$POSTGRES_DB" ]]; then
      # In assenza del flag createdb rifiuta una destinazione già in uso.
      if [[ "$replace" == "--sostituisci" ]]; then
        PGPASSWORD="$POSTGRES_PASSWORD" "$PGBIN/dropdb" -h 127.0.0.1 -p "$POSTGRES_PORT" -U "$POSTGRES_USER" --if-exists -- "$target"
      fi
      PGPASSWORD="$POSTGRES_PASSWORD" "$PGBIN/createdb" -h 127.0.0.1 -p "$POSTGRES_PORT" -U "$POSTGRES_USER" -- "$target"
    else
      # Prima di sovrascrivere il database in uso se ne salva una copia: il ripristino si può annullare.
      safety="$ROOT/backup/prima-del-ripristino-$(date -u +%Y%m%dT%H%M%SZ).dump"
      mkdir -p "$ROOT/backup"
      PGPASSWORD="$POSTGRES_PASSWORD" "$PGBIN/pg_dump" -h 127.0.0.1 -p "$POSTGRES_PORT" -U "$POSTGRES_USER" -Fc -f "$safety" "$target"
      chmod 600 "$safety"
      echo "→ copia di sicurezza del database in uso: ${safety#"$ROOT"/}"
    fi
    PGPASSWORD="$POSTGRES_PASSWORD" "$PGBIN/pg_restore" -h 127.0.0.1 -p "$POSTGRES_PORT" -U "$POSTGRES_USER" \
      -d "$target" --single-transaction --clean --if-exists --no-owner -- "$file"
    echo "✓ Ripristino completato da $file nel database $target"
    ;;
  psql) load_env; db_start; PGPASSWORD="$POSTGRES_PASSWORD" "$PGBIN/psql" -h 127.0.0.1 -p "$POSTGRES_PORT" -U "$POSTGRES_USER" "$POSTGRES_DB" "$@" ;;
  *)
    cat <<EOF
Uso: scripts/local.sh <comando>
  setup            installa dipendenze e PostgreSQL locale, crea .env, migra e carica il registro
  curatore         crea l'account del curatore (password chiesta a terminale)
  restart          riavvia sito, worker e scheduler mantenendo attivo PostgreSQL
  start | stop     avvia o arresta database, sito, worker e scheduler
  status           stato dei processi e salute delle fonti
  manage <cmd>     esegue un comando Django (es. manage fetch_source arxiv-rss)
  backup           salva il database in backup/
  restore <file> <db> [--sostituisci]  ripristina in un database di prova; con il nome del DB in uso e il flag lo sovrascrive (a sito fermo, dopo una copia di sicurezza)
  psql             apre una console SQL
EOF
    ;;
esac
