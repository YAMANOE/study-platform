#!/bin/bash
# Runs the whole platform on this machine with Docker, for development only. The guide is docs/run-local.md.
#
#   bash scripts/run-local.sh [start] [--data FOLDER] [--no-data]
#   bash scripts/run-local.sh key [--model haiku|sonnet] | key --remove | ask ["QUESTION"]
#   bash scripts/run-local.sh code | plan USERNAME [basic|plus|pro|none] | status | logs [SERVICE] | stop | reset [--yes]
#
# It has to work with macOS's own tools: bash 3.2 and BSD userland. So no arrays, no `timeout`, no `sed -i`, and every
# variable in braces. It speaks English only: macOS Terminal shows Arabic letters reversed.

# shellcheck disable=SC2016 # what stands in single quotes is for the containers' shell

set -euo pipefail

SITE="http://localhost:8080"
API="http://localhost:8000"
ROOT="$(cd "$(dirname "$0")/.." && pwd -P)"
ENV_FILE="${ROOT}/.env"
VOLUME="study-platform_library-data"
MARK="/data/library/.local-data"
STAFF="local_staff"
MADE_ENV="no"

# A value exported in the shell would win over .env, and these are common names.
unset POSTGRES_USER POSTGRES_PASSWORD POSTGRES_DB SECRET_KEY TRUSTED_PROXY_HOPS DOCKER_DEFAULT_PLATFORM
unset MODEL_ADAPTER MODEL_BASE_URL MODEL_API_KEY MODEL_NAME MODEL_INPUT_USD_PER_MILLION MODEL_OUTPUT_USD_PER_MILLION
unset COMPOSE_PROJECT_NAME COMPOSE_FILE COMPOSE_PROFILES COMPOSE_ENV_FILES

say() { printf '%s\n' "$@"; }
step() { printf '\n==> %s\n' "$1"; }
die() {
  printf '\n' >&2
  printf '%s\n' "$@" >&2
  exit 1
}

dc() { docker compose --project-directory "${ROOT}" -f "${ROOT}/compose.yml" "$@"; }

# Docker ----------------------------------------------------------------------------------------------------------------

need_docker() {
  # Docker Desktop does not always put its commands on the PATH.
  PATH="${PATH}:/usr/local/bin:/opt/homebrew/bin:${HOME}/.docker/bin:/Applications/Docker.app/Contents/Resources/bin"
  export PATH

  if ! command -v docker >/dev/null 2>&1; then
    die "PROBLEM: Docker Desktop is not installed on this computer." \
      "FIX: download it from this link, and choose Mac with Apple chip:" \
      "  https://www.docker.com/products/docker-desktop/" \
      "Install it, open it once, then run the same command again."
  fi

  if ! docker info >/dev/null 2>&1; then
    if [ "$(uname -s)" = "Darwin" ] && open -a Docker >/dev/null 2>&1; then
      step "Docker Desktop was closed. I opened it, and I am waiting for it to start."
      say "If it shows a window that asks for permission, read it and answer it."
      wait_for_docker || die "PROBLEM: 3 minutes passed and Docker Desktop did not start." \
        "FIX: open it yourself, wait until it says Engine running, then run the same command again."
    else
      die "PROBLEM: Docker is installed but it is not running." \
        "FIX: open Docker Desktop, wait until it says Engine running, then run the same command again."
    fi
  fi

  if ! compose_is_new_enough; then
    die "PROBLEM: your Docker is too old (Docker Compose 2.24 or newer is needed)." \
      "FIX: open Docker Desktop, update it from Settings, then Software updates, then run the same command again."
  fi
}

wait_for_docker() {
  local tries=0
  while [ "${tries}" -lt 60 ]; do
    if docker info >/dev/null 2>&1; then return 0; fi
    sleep 3
    tries=$((tries + 1))
  done
  return 1
}

compose_is_new_enough() {
  local version major minor
  version="$(docker compose version --short 2>/dev/null)" || return 1
  version="${version#v}"
  major="${version%%.*}"
  minor="${version#*.}"
  minor="${minor%%.*}"
  case "${major}${minor}" in '' | *[!0-9]*) return 0 ;; esac
  [ "${major}" -gt 2 ] || { [ "${major}" -eq 2 ] && [ "${minor}" -ge 24 ]; }
}

is_running() { [ -n "$(dc ps --status running -q "$1" 2>/dev/null)" ]; }

# Quotes and brackets of awk and SQL stand in functions of their own, not inside "$( )", which bash 3.2 can misread.
who_listens() { lsof -nP -iTCP:"$1" -sTCP:LISTEN 2>/dev/null | awk 'NR == 2 { print $1 " (PID " $2 ")" }'; }

# port_holder PORT: prints who holds the port, or nothing when it is free.
port_holder() {
  local holder=""
  if command -v lsof >/dev/null 2>&1; then
    holder="$(who_listens "$1" || true)"
  fi
  if [ -z "${holder}" ] && (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null; then holder="unknown program"; fi
  printf '%s' "${holder}"
}

# pick_port KEY SERVICE PORT...: the port this stack already uses, or the first free one of the list. Another program
# on the usual port is not a reason to stop: the next port is taken and said. The choice is kept in .env.
pick_port() {
  local key="$1" service="$2" kept port holder busy="" busy_holder=""
  shift 2
  kept="$(env_value "${key}")"
  if [ -n "${kept}" ] && is_running "${service}"; then
    PICKED="${kept}"
    return 0
  fi
  for port in ${kept} "$@"; do
    holder="$(port_holder "${port}")"
    if [ -z "${holder}" ]; then
      PICKED="${port}"
      # Said only when a port was really passed over in this run, with the program that was seen on it.
      if [ -n "${busy}" ]; then
        say "NOTE: port ${busy} is busy on this Mac (${busy_holder}). Using port ${port} for ${service} instead."
      fi
      return 0
    fi
    if [ -z "${busy}" ]; then
      busy="${port}"
      busy_holder="${holder}"
    fi
  done
  die "PROBLEM: no free port found for ${service}. Tried: ${kept} $*" \
    "FIX: stop the other program or Docker project that uses these ports, then run the same command again."
}

# put KEY VALUE: writes the value into .env, over what was there.
put() {
  # The file holds the secrets: its new copy is private from the first byte.
  umask 077
  KEY="$1" VALUE="$2" awk '
    BEGIN { key = ENVIRON["KEY"]; value = ENVIRON["VALUE"] }
    index($0, key "=") == 1 { if (!done) print key "=" value; done = 1; next }
    { print }
    END { if (!done) print key "=" value }
  ' "${ENV_FILE}" >"${ENV_FILE}.new"
  mv "${ENV_FILE}.new" "${ENV_FILE}"
  chmod 600 "${ENV_FILE}"
  umask 022
}

# The two addresses, from the ports kept in .env.
set_addresses() {
  local web="" api=""
  if [ -f "${ENV_FILE}" ]; then
    web="$(env_value WEB_PORT)"
    api="$(env_value API_PORT)"
  fi
  SITE="http://localhost:${web:-8080}"
  API="http://localhost:${api:-8000}"
}

need_ports() {
  pick_port WEB_PORT web 8080 8081 8088 18080
  put WEB_PORT "${PICKED}"
  put FRONTEND_URL "http://localhost:${PICKED}"
  pick_port API_PORT api 8000 8001 8008 18000
  put API_PORT "${PICKED}"
  set_addresses
}

# .env -----------------------------------------------------------------------------------------------------------------

env_value() { awk -v key="$1" 'index($0, key "=") == 1 { value = substr($0, length(key) + 2) } END { print value }' "${ENV_FILE}"; }

# fill KEY VALUE: writes the value only where the key is empty or missing. The value goes through the environment, so it
# shows neither on the screen nor in the list of processes.
fill() {
  if [ -n "$(env_value "$1")" ]; then return 0; fi
  KEY="$1" VALUE="$2" awk '
    BEGIN { key = ENVIRON["KEY"]; value = ENVIRON["VALUE"] }
    index($0, key "=") == 1 { if (!done) print key "=" value; done = 1; next }
    { print }
    END { if (!done) print key "=" value }
  ' "${ENV_FILE}" >"${ENV_FILE}.new"
  mv "${ENV_FILE}.new" "${ENV_FILE}"
}

secret() { LC_ALL=C od -An -N32 -tx1 /dev/urandom | tr -d ' \n'; }

need_env() {
  umask 077
  if [ ! -f "${ENV_FILE}" ]; then
    step "First run: making the settings file .env with random passwords. It stays on this computer only."
    cp "${ROOT}/.env.example" "${ENV_FILE}"
    MADE_ENV="yes"
  fi
  chmod 600 "${ENV_FILE}"
  fill POSTGRES_PASSWORD "$(secret)"
  fill SECRET_KEY "$(secret)"
  # The account that `plan` grants with. Nobody signs in with it.
  fill ADMIN_NAME "Local staff"
  fill ADMIN_EMAIL "local-staff@example.com"
  fill ADMIN_USERNAME "${STAFF}"
  fill ADMIN_PASSWORD "$(secret)"
  umask 022
  need_development
}

need_development() {
  case "$(env_value ENVIRONMENT)" in
    development | local) ;;
    *) die "PROBLEM: the .env file is not for development (ENVIRONMENT is not development)." \
      "This command is only for running on your own computer, so it stopped and changed nothing." ;;
  esac
}

# The commands that only look or stop work without a .env, which compose.yml asks for.
env_or_blank() {
  if [ ! -f "${ENV_FILE}" ]; then export POSTGRES_PASSWORD="-" SECRET_KEY="-"; fi
}

# The books ------------------------------------------------------------------------------------------------------------

# Sets DATA to the folder that holds the parts, or to nothing.
find_data() {
  local place
  if [ -n "${DATA}" ]; then
    [ -f "${DATA}/SHA256SUMS" ] || die "PROBLEM: the book files are not in this folder: ${DATA}" \
      "It should hold a file SHA256SUMS and files named local-data.part-000 and so on."
    DATA="$(cd "${DATA}" && pwd -P)"
    return 0
  fi
  for place in "${ROOT}/local-data" "${ROOT}/../local-data"; do
    if [ -f "${place}/SHA256SUMS" ]; then
      DATA="$(cd "${place}" && pwd -P)"
      return 0
    fi
  done
}

need_data() {
  find_data
  if [ -z "${DATA}" ]; then
    die "PROBLEM: the books folder local-data was not found." \
      "FIX: put it beside the project folder or inside it, or give its place like this:" \
      "  bash scripts/run-local.sh --data /path/to/local-data" \
      "To run without books:" \
      "  bash scripts/run-local.sh --no-data"
  fi
}

# Prints the parts whose content is not what it should be, and fails if there are any.
wrong_sums() { (cd "${DATA}" && shasum -a 256 -c SHA256SUMS 2>/dev/null | awk '!/: OK$/ { print; bad = 1 } END { exit bad }'); }

check_data() {
  local sum name missing=""
  step "Checking the book files in: ${DATA}"
  while read -r sum name; do
    if [ -n "${sum}" ] && [ ! -f "${DATA}/${name}" ]; then missing="${missing} ${name}"; fi
  done <"${DATA}/SHA256SUMS"
  if [ -n "${missing}" ]; then die "PROBLEM: files are missing from the books folder:" " ${missing}" "FIX: copy the whole folder, then run the same command again."; fi
  if ! wrong_sums; then
    die "PROBLEM: the files marked FAILED above were damaged while they were copied." "FIX: copy them again, then run the same command again."
  fi
  say "The files are complete and correct."
}

data_parts() { awk '{ print $2 }' "${DATA}/SHA256SUMS" | (cd "${DATA}" && while read -r name; do cat "${name}" || exit 1; done); }

in_db() { dc exec -T db sh -c "$1"; }

count_books() { in_db 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "select count(*) from s05_library.book_edition"'; }

books_loaded() { dc exec -T api test -f "${MARK}" 2>/dev/null; }

# unpack API FOLDER...: opens a package in a folder of its own, emptied first, and brings out the pictures and layouts of
# the named folders. Nothing else of it leaves, nothing takes the place of a file that is there (each is named by its
# content), and each is put in place whole, so a load that was cut short leaves no half picture behind.
unpack() {
  local api="$1"
  shift
  docker exec "${api}" sh -c 'rm -rf /data/library/incoming && mkdir /data/library/incoming'
  {
    data_parts | docker exec -i "${api}" tar -xf - -C /data/library/incoming &&
      docker exec "${api}" sh -c 'cd /data/library/incoming && put="$1" && shift && find "$@" -type f -exec sh -c "${put}" _ {} +' _ \
        'for one; do [ -e "../${one}" ] || { mkdir -p "../${one%/*}" && mv "${one}" "../${one}"; } || exit 1; done' "$@"
  } ||
    die "PROBLEM: the book pictures were not all moved." "FIX: make sure this computer has 5 GB free, then run the same command again."
}

# Everything goes through the containers' own tar and pg_restore, never through macOS's. The mark is written last, so a
# load that was cut short is done again. The rows go in one transaction: all of them or none.
load_books() {
  local api
  step "Moving the books and questions into the platform. This happens only once."
  api="$(dc ps -q api)"
  unpack "${api}" pages versions layouts
  if [ "$(count_books)" = "0" ]; then
    docker exec "${api}" cat /data/library/incoming/seed/platform.dump |
      in_db 'cat >/tmp/platform.dump && pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --data-only --single-transaction --exit-on-error /tmp/platform.dump; done=$?; rm -f /tmp/platform.dump; exit $done' ||
      die "PROBLEM: the book texts did not go into the database. Nothing was half written: it is all of them or none." \
        "FIX: most likely the code is newer than the book files. Ask for new book files."
  fi
  docker exec "${api}" sh -c "rm -rf /data/library/incoming && date >${MARK}"
  say "The move is finished."
}

# Books that came after the first folder: local-data-2, local-data-3 and so on, beside local-data, each loaded once and
# marked by its name. They hold records and not rows, so the library's own loader checks them, puts all of them in or
# none, gives a page that was read again its next version, and leaves every other page and account as it is.
load_more_books() {
  local folder mark api
  for folder in ${DATA:+"${DATA}"-[2-9]} "${ROOT}/.."/local-data-[2-9] "${ROOT}"/local-data-[2-9]; do
    if [ ! -f "${folder}/SHA256SUMS" ]; then continue; fi
    mark="/data/library/.$(basename "${folder}")"
    if dc exec -T api test -f "${mark}" </dev/null 2>/dev/null; then continue; fi
    DATA="$(cd "${folder}" && pwd -P)"
    check_data
    step "Moving the new books into the platform. This happens only once."
    api="$(dc ps -q api)"
    unpack "${api}" versions layouts
    dc exec -T -e LOG_LEVEL=ERROR api python -m src.modules.s05_library.load --records /data/library/incoming/seed/records \
      --pages /data/library/incoming/seed/pages --book-meta /data/library/incoming/seed/book-meta.json </dev/null >/dev/null ||
      die "PROBLEM: the new books did not go into the database. Nothing was half written: it is all of them or none." \
        "FIX: send the lines above to Claude. The books you had are as they were."
    docker exec "${api}" sh -c "rm -rf /data/library/incoming && date >${mark}"
    say "The new books are in."
  done
}

# The official covers are licensed pictures, so they stay outside the project: a folder named official-covers beside the
# project folder, holding one BOOK_ID.webp for each book. Without the folder the books show a drawn cover. Putting the
# same pictures in again changes nothing. docker cp, not macOS's tar, which would add its own hidden files.
load_covers() {
  local place api one
  for place in "${ROOT}/../official-covers" "${ROOT}/official-covers"; do
    if ls "${place}"/*.webp >/dev/null 2>&1; then
      step "Putting the official covers of the books in place."
      api="$(dc ps -q api)"
      docker exec "${api}" sh -c 'rm -rf /tmp/covers && mkdir -p /tmp/covers' || return 1
      for one in "${place}"/*.webp; do docker cp -q "${one}" "${api}:/tmp/covers/" || return 1; done
      dc exec -T -e LOG_LEVEL=ERROR api python -m src.modules.s05_library.covers /tmp/covers || return 1
      return 0
    fi
  done
}

# start ----------------------------------------------------------------------------------------------------------------

answers() { curl -fsS --noproxy localhost,127.0.0.1 -m 5 -o /dev/null "$1" 2>/dev/null; }

wait_until_it_answers() {
  local tries=0
  while [ "${tries}" -lt 60 ]; do
    if answers "${API}/ready" && answers "${SITE}/" && answers "${SITE}/api/v1/entitlements/plans"; then return 0; fi
    sleep 3
    tries=$((tries + 1))
  done
  return 1
}

# The database keeps the password it was made with. With a new .env beside an old volume (the folder was cloned again),
# give it the new one. Inside its own container the database asks for no password.
renew_database_password() {
  dc up -d --wait db >/dev/null || return 1
  in_db 'printf "ALTER USER \"%s\" PASSWORD '"'%s'"';" "$POSTGRES_USER" "$POSTGRES_PASSWORD" | psql -q -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
}

start() {
  local had_volume="no"
  need_docker
  if docker volume inspect "${VOLUME}" >/dev/null 2>&1; then had_volume="yes"; fi
  # On the first run a problem with the books is said now, not after minutes of building.
  if [ "${had_volume}" = "no" ] && [ "${WITH_DATA}" = "yes" ]; then
    need_data
    check_data
  fi
  need_env
  need_ports

  step "Building the platform. The first time needs internet and several minutes. After that it is faster."
  dc build || die "PROBLEM: the build did not finish. The reason is in the last lines above." \
    "FIX: the usual reasons are lost internet or a full disk. Run the same command again." \
    "If it happens again, send the last 30 lines to Claude."

  step "Starting the platform."
  if [ "${MADE_ENV}" = "yes" ] && [ "${had_volume}" = "yes" ]; then
    renew_database_password || die "PROBLEM: the database did not start." "FIX: run this, and send what it shows to Claude:" "  bash scripts/run-local.sh logs db"
  fi
  if ! dc up -d || ! wait_until_it_answers; then
    dc ps -a || true
    die "PROBLEM: the platform did not start completely." "FIX: run this, and send what it shows to Claude:" "  bash scripts/run-local.sh logs"
  fi

  if [ "${WITH_DATA}" = "yes" ] && ! books_loaded; then
    if [ "${had_volume}" = "yes" ]; then
      need_data
      check_data
    fi
    load_books
  fi
  # In subshells, like the demo students below: a failure says so and leaves the start as it is.
  if [ "${WITH_DATA}" = "yes" ]; then
    (load_more_books) || say "NOTE: the new books were not added (the reason is above). The site itself is running."
  fi
  (load_covers) || say "NOTE: the covers of the books were not put in place (the reason is above). The site itself is running."
  welcome
  say "" "LOG IN with a ready student (development only):"
  # In a subshell: a failure here says so and leaves the start, which succeeded, as it is.
  (demo) || say "NOTE: the demo students were not made (the reason is above). The site itself is running."
}

welcome() {
  say "" \
    "READY. Open in your browser:  ${SITE}" \
    "API docs:                     ${API}/docs" \
    "Sign-up code:                 bash scripts/run-local.sh code" \
    "" \
    "The platform is running on your computer now." \
    "" \
    "Open the site in the browser:" \
    "  ${SITE}" \
    "The API page (every request between the site and the backend):" \
    "  ${API}/docs" \
    "" \
    "To make an account:" \
    "  1. Open the site and press the sign-up button (the page is ${SITE}/signup)." \
    "  2. Write your details. No message is sent to the phone number." \
    "  3. When the site asks for the code, write here in Terminal:" \
    "       bash scripts/run-local.sh code" \
    "     The code appears. Copy it to the site." \
    "" \
    "Two lessons are open to any account:" \
    "  ${SITE}/book/MT12_SE1/103" \
    "  ${SITE}/book/MT11_SE1/148" \
    "To open all pages: first give consent at ${SITE}/plan/consent" \
    "Then write, with the username you chose:" \
    "       bash scripts/run-local.sh plan USERNAME" \
    "" \
    "To stop:" \
    "       bash scripts/run-local.sh stop" \
    "" \
    "What changed in this version, and what to look at: docs/CHANGES-AR.md"
}

# The other commands ---------------------------------------------------------------------------------------------------

need_running() {
  need_docker
  env_or_blank
  if ! is_running api || ! is_running db; then die "The platform is not running now." "Start it first:" "  bash scripts/run-local.sh"; fi
}

last_code() {
  in_db 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -At -F " " -c "select code, destination, extract(epoch from now() - created_at)::int / 60 from s01_identity.development_message order by id desc limit 1"'
}

# Ready students to log in with: made through the real sign-up, consent and plan functions, in development only.
demo() {
  need_running
  need_development
  dc exec -T -e LOG_LEVEL=ERROR api python -m scripts.demo_students ||
    die "PROBLEM: the demo students were not made. The reason is in the line above." \
      "Send it to Claude, or create an account from the site:  ${SITE}/signup"
}

code() {
  local found number where minutes
  need_running
  need_development
  found="$(last_code)"
  if [ -z "${found}" ]; then
    die "There is no code yet." "Ask for the code on the site first (step 1 of making an account), then run this command again."
  fi
  read -r number where minutes <<EOF
${found}
EOF
  say "" "The last code:" "" "    ${number}" "" "Sent to: ${where}" "Sent ${minutes} minutes ago. A code works for 10 minutes."
}

plan() {
  local username="$1" wanted="${2:-pro}"
  case "${username}" in
    '' | -*) die "Write the username you chose on the site, like this:" "  bash scripts/run-local.sh plan USERNAME" ;;
  esac
  case "${wanted}" in
    basic | plus | pro | none) ;;
    *) die "The plan is one of: basic, plus or pro, or none to end it." ;;
  esac
  need_running
  need_development
  dc exec -T api python -m scripts.create_first_superuser >/dev/null 2>&1 ||
    die "PROBLEM: the local staff account that grants the plan could not be made." "FIX: start the platform again, then try once more:" "  bash scripts/run-local.sh"
  if ! dc exec -T -e LOG_LEVEL=ERROR api python -m scripts.grant_plan "${username}" "${wanted}" --by "$(env_value ADMIN_USERNAME)" --days 365; then
    die "The plan did not change. The reason is in the line above." \
      "No student is called: the username is wrong." \
      "Refused: the student has a plan now. End it first:" "  bash scripts/run-local.sh plan ${username} none"
  fi
  say "" "Done. If the pages are still locked, the consent is missing. Open:" "  ${SITE}/plan/consent"
}

# The assistant's key --------------------------------------------------------------------------------------------------

# Only the api service calls the model. The site's nginx looks the address of api up once, when it starts, so it is
# started again after it.
restart_api() {
  step "Restarting the backend with the new setting. This takes up to a minute or two."
  if ! dc up -d --no-deps api || ! dc restart web || ! wait_until_it_answers; then
    die "PROBLEM: the backend did not start again." "FIX: run this:" "  bash scripts/run-local.sh"
  fi
}

# Sets KEY_READ. The key is typed or pasted unseen: it is no argument of a command, so it is not in the shell's history
# or the list of processes, and it is never printed.
read_key() {
  KEY_READ=""
  if [ -t 0 ]; then trap 'stty echo; printf "\n" >&2; exit 130' INT TERM; fi
  printf '%s' "Paste your Anthropic API key and press Enter (nothing will show on the screen): "
  IFS= read -r -s KEY_READ || true
  trap - INT TERM
  printf '\n'
  KEY_READ="$(printf '%s' "${KEY_READ}" | tr -d '[:space:]')"
  case "${KEY_READ}" in
    '') die "PROBLEM: nothing was pasted. Nothing was changed." \
      "FIX: copy the key from https://platform.claude.com (API keys), then run the same command again." ;;
    *[!A-Za-z0-9_-]*) die "PROBLEM: what was pasted has characters that no key has. Nothing was changed." \
      "FIX: copy the key alone, without quotes or other words, then run the same command again." ;;
    sk-ant-*) ;;
    *) die "PROBLEM: this is not an Anthropic key: they begin with sk-ant-  Nothing was changed." \
      "FIX: copy the key from https://platform.claude.com (API keys), then run the same command again." ;;
  esac
}

key() {
  local wanted="$1" name input output
  set +x
  need_running
  need_development
  if [ "${wanted}" = "remove" ]; then
    put MODEL_ADAPTER none
    put MODEL_API_KEY ""
    put MODEL_NAME ""
    put MODEL_INPUT_USD_PER_MILLION 0
    put MODEL_OUTPUT_USD_PER_MILLION 0
    restart_api
    say "" "The key is removed from this computer, and the assistant is off." \
      "The key itself still works at Anthropic. To end it, delete it at https://platform.claude.com (API keys)."
    return 0
  fi

  # The name and its two prices go together. Where they come from: .env.example.
  case "${wanted}" in
    haiku) name="claude-haiku-5-5" input="0.10" output="0.50" ;;
    sonnet) name="claude-sonnet-5-6" input="2.00" output="10.00" ;;
    *) die "The model is one of: haiku (fast and cheap) or sonnet (larger, 20 times the price)." ;;
  esac
  if ! dc exec -T api python -c "import anthropic, scripts.model_check" </dev/null >/dev/null 2>&1; then
    die "PROBLEM: the running platform is older than this command." "FIX: build the new one, then run the same command again:" \
      "  bash scripts/run-local.sh"
  fi
  read_key
  put MODEL_API_KEY "${KEY_READ}"
  KEY_READ=""
  put MODEL_BASE_URL ""
  put MODEL_NAME "${name}"
  put MODEL_INPUT_USD_PER_MILLION "${input}"
  put MODEL_OUTPUT_USD_PER_MILLION "${output}"
  put MODEL_ADAPTER anthropic
  say "The key is saved in .env on this computer only."
  restart_api

  step "Asking Anthropic one tiny question, to see that the key works."
  if ! dc exec -T -e LOG_LEVEL=ERROR api python -m scripts.model_check </dev/null; then
    die "The key stays saved. To take it out:" "  bash scripts/run-local.sh key --remove"
  fi
  say "" "The assistant is on. To see a real answer now:" "  bash scripts/run-local.sh ask"
}

# One question to the assistant as demo12, at page 103 of the grade 12 maths book. Terminal on a Mac shows Arabic letters
# reversed, so the answer is opened in TextEdit too.
ask() {
  local file
  need_running
  need_development
  (umask 077 && mkdir -p "${TMPDIR:-/tmp}/study-platform")
  file="${TMPDIR:-/tmp}/study-platform/assistant-answer.txt"
  step "Asking the assistant as demo12, at page 103 of MT12_SE1. This is a real, paid question."
  if ! (umask 077 && dc exec -T -e LOG_LEVEL=ERROR api python -m scripts.assistant_ask "$1" --student demo12 --book MT12_SE1 --page 103 </dev/null >"${file}"); then
    die "The question was not answered. The reason is above."
  fi
  cat "${file}"
  say "" "Saved in: ${file}"
  if [ "$(uname -s)" = "Darwin" ]; then open -e "${file}" || true; fi
}

status() {
  need_docker
  env_or_blank
  dc ps -a --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'
  say ""
  if answers "${SITE}/"; then say "The site is running: ${SITE}"; else say "The site is not running."; fi
  if answers "${API}/ready"; then say "The backend is running: ${API}/docs"; else say "The backend is not running."; fi
  if is_running api; then
    if books_loaded; then say "The books are loaded."; else say "The books are not loaded."; fi
  fi
}

logs() {
  need_docker
  env_or_blank
  dc logs --tail 100 "$@"
}

stop() {
  need_docker
  env_or_blank
  dc down
  say "" "The platform is stopped. Your accounts and the books are kept." "To start again:" "  bash scripts/run-local.sh"
}

reset() {
  local answer=""
  need_docker
  env_or_blank
  if [ "${YES}" != "yes" ]; then
    say "This deletes from your computer: the accounts you made here, the copy of the books inside Docker, and the programs of this platform." \
      "It does not touch any other project, the local-data folder, or the code." \
      "This cannot be undone."
    printf '%s' "Type yes to delete, or press Enter to cancel: "
    read -r answer || true
    if [ "${answer}" != "yes" ]; then
      say "" "Nothing was deleted."
      return 0
    fi
  fi
  dc down --volumes --remove-orphans
  docker image rm study-platform-backend study-platform-web >/dev/null 2>&1 || true
  say "" "Deleted. To begin again:" "  bash scripts/run-local.sh"
}

# follow: keeps this computer on the newest version without anyone typing again. It starts the platform, then asks GitHub
# every two minutes; when the branch has new commits it takes them, starts this script again (the new one) and says what
# changed. Only commits that continue this folder's own history are taken. Ctrl-C stops the following, not the platform.
follow() {
  local branch before after
  command -v git >/dev/null 2>&1 || die "PROBLEM: git is not installed." "FIX: install the Xcode command line tools: xcode-select --install"
  branch="$(git -C "${ROOT}" rev-parse --abbrev-ref HEAD)"
  start
  say "" \
    "FOLLOWING the branch ${branch}: this window now updates the platform by itself when a new version is pushed." \
    "Leave it open. Ctrl-C stops the following (the platform keeps running)." \
    "What changed in each version: docs/CHANGES-AR.md"
  while :; do
    sleep 120
    if ! git -C "${ROOT}" fetch -q origin "${branch}" 2>/dev/null; then
      say "NOTE: GitHub could not be reached. Trying again in two minutes."
      continue
    fi
    before="$(git -C "${ROOT}" rev-parse HEAD)"
    after="$(git -C "${ROOT}" rev-parse "origin/${branch}")"
    # New only when GitHub has commits this folder lacks. A folder that is ahead has nothing to take.
    if [ "$(git -C "${ROOT}" rev-list --count "${before}..${after}")" = "0" ]; then continue; fi
    if ! git -C "${ROOT}" merge -q --ff-only "origin/${branch}" 2>/dev/null; then
      die "PROBLEM: this folder was changed by hand, so it cannot update by itself." \
        "FIX: tell Claude. Nothing was changed, and the platform is still running the version it had."
    fi
    say "" "NEW VERSION. What came in:"
    git -C "${ROOT}" log --format='  - %s' "${before}..${after}" | head -20
    # The new version of this script takes over from here.
    # shellcheck disable=SC2093
    exec bash "${ROOT}/scripts/run-local.sh" follow
  done
}

usage() {
  say "Commands:" \
    "  bash scripts/run-local.sh                      start the platform" \
    "  bash scripts/run-local.sh --data FOLDER        start, with the books folder in another place" \
    "  bash scripts/run-local.sh follow               start, then update by itself whenever a new version is pushed" \
    "  bash scripts/run-local.sh demo                 ready students to log in with (username and password are printed)" \
    "  bash scripts/run-local.sh code                 the last code for making an account" \
    "  bash scripts/run-local.sh plan USERNAME        open all pages for an account" \
    "  bash scripts/run-local.sh key                  turn the assistant on with your Anthropic key (it asks for it)" \
    "  bash scripts/run-local.sh key --model sonnet   the same, with the larger model (20 times the price)" \
    "  bash scripts/run-local.sh key --remove         take the key out and turn the assistant off" \
    "  bash scripts/run-local.sh ask \"QUESTION\"       ask the assistant one real question and see its answer" \
    "  bash scripts/run-local.sh status               what is running now" \
    "  bash scripts/run-local.sh logs                 the record of what happened (logs)" \
    "  bash scripts/run-local.sh stop                 stop, and delete nothing" \
    "  bash scripts/run-local.sh reset                delete the accounts and the copy of the books from Docker"
}

# ----------------------------------------------------------------------------------------------------------------------

COMMAND="start"
case "${1:-}" in
  '' | --data | --data=* | --no-data) ;;
  -h | --help | help) COMMAND="usage" ;;
  *)
    COMMAND="$1"
    shift
    ;;
esac

DATA=""
WITH_DATA="yes"
YES="no"
case "${COMMAND}" in
  start | reset)
    while [ "$#" -gt 0 ]; do
      case "${COMMAND} $1" in
        "start --data")
          [ "$#" -ge 2 ] || die "Write the place of the folder after --data"
          DATA="$2"
          shift
          ;;
        "start --data="*) DATA="${1#--data=}" ;;
        "start --no-data") WITH_DATA="no" ;;
        "reset --yes") YES="yes" ;;
        *) die "This option is not known: $1" "To see the commands:" "  bash scripts/run-local.sh help" ;;
      esac
      shift
    done
    "${COMMAND}"
    ;;
  plan)
    set_addresses
    plan "${1:-}" "${2:-}"
    ;;
  key)
    set_addresses
    # What was typed is not repeated: it may be the key.
    case "$#:${1:-}" in
      0:) key haiku ;;
      1:--remove) key remove ;;
      1:--model=*) key "${1#--model=}" ;;
      2:--model) key "$2" ;;
      *) die "PROBLEM: this command takes no key and no other word after it." "FIX: write only this, and paste the key when it asks:" \
        "  bash scripts/run-local.sh key" "If you wrote the key in the command, it is in your Terminal history now: delete it at" \
        "https://platform.claude.com (API keys) and make a new one." ;;
    esac
    ;;
  ask)
    set_addresses
    ask "${1:-}"
    ;;
  logs) logs "$@" ;;
  code | demo | status | stop | usage)
    set_addresses
    "${COMMAND}"
    ;;
  follow) follow ;;
  *)
    usage >&2
    exit 2
    ;;
esac
