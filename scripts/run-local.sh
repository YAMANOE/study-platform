#!/bin/bash
# Runs the whole platform on this machine with Docker, for development only. The guide is docs/run-local.md.
#
#   bash scripts/run-local.sh [start] [--data FOLDER] [--no-data]
#   bash scripts/run-local.sh code | plan USERNAME [basic|plus|pro|none] | status | logs [SERVICE] | stop | reset [--yes]
#
# It has to work with macOS's own tools: bash 3.2 and BSD userland. So no arrays, no `timeout`, no `sed -i`, and every
# variable in braces, because bash 3.2 can read the bytes of an Arabic letter after a name as part of the name.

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
    die "المشكلة: برنامج Docker Desktop غير موجود على جهازك." \
      "الحل: نزّله من هذا الرابط، واختر Mac with Apple chip:" \
      "  https://www.docker.com/products/docker-desktop/" \
      "ثبّته، وافتحه مرة واحدة، ثم أعد نفس الأمر."
  fi

  if ! docker info >/dev/null 2>&1; then
    if [ "$(uname -s)" = "Darwin" ] && open -a Docker >/dev/null 2>&1; then
      step "Docker Desktop مغلق. فتحته لك، وأنتظر حتى يشتغل."
      say "إذا ظهرت نافذة منه تطلب موافقة، فاقرأها وأجب عليها."
      wait_for_docker || die "المشكلة: مرّت 3 دقائق ولم يشتغل Docker Desktop." \
        "الحل: افتحه بنفسك، وانتظر حتى يكتب Engine running، ثم أعد نفس الأمر."
    else
      die "المشكلة: برنامج Docker موجود لكنه لا يعمل." \
        "الحل: افتح Docker Desktop، وانتظر حتى يكتب Engine running، ثم أعد نفس الأمر."
    fi
  fi

  if ! compose_is_new_enough; then
    die "المشكلة: نسخة Docker عندك قديمة (نحتاج Docker Compose 2.24 أو أحدث)." \
      "الحل: افتح Docker Desktop، ومن Settings ثم Software updates حدّثه، ثم أعد نفس الأمر."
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
  local key="$1" service="$2" kept port holder first
  shift 2
  first="$1"
  kept="$(env_value "${key}")"
  if [ -n "${kept}" ] && is_running "${service}"; then
    PICKED="${kept}"
    return 0
  fi
  for port in ${kept} "$@"; do
    holder="$(port_holder "${port}")"
    if [ -z "${holder}" ]; then
      PICKED="${port}"
      if [ "${port}" != "${first}" ]; then
        say "NOTE: port ${first} is busy on this Mac ($(port_holder "${first}")). Using port ${port} for ${service} instead."
      fi
      return 0
    fi
  done
  die "PROBLEM: no free port found for ${service}. Tried: ${kept} $*" \
    "FIX: stop the other program or Docker project that uses these ports, then run the same command again."
}

# put KEY VALUE: writes the value into .env, over what was there.
put() {
  KEY="$1" VALUE="$2" awk '
    BEGIN { key = ENVIRON["KEY"]; value = ENVIRON["VALUE"] }
    index($0, key "=") == 1 { if (!done) print key "=" value; done = 1; next }
    { print }
    END { if (!done) print key "=" value }
  ' "${ENV_FILE}" >"${ENV_FILE}.new"
  mv "${ENV_FILE}.new" "${ENV_FILE}"
  chmod 600 "${ENV_FILE}"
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
    step "أول تشغيل: أصنع ملف الإعدادات .env بكلمات سر عشوائية. يبقى على جهازك فقط."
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
    *) die "المشكلة: ملف .env ليس للتطوير (ENVIRONMENT ليست development)." \
      "هذا الأمر للتشغيل على جهازك فقط، فتوقّفت ولم أغيّر شيئًا." ;;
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
    [ -f "${DATA}/SHA256SUMS" ] || die "المشكلة: لا توجد ملفات الكتب في هذا المجلد: ${DATA}" \
      "المفروض أن يكون فيه ملف SHA256SUMS وملفات أسماؤها local-data.part-000 وما بعدها."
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
    die "المشكلة: لم أجد مجلد الكتب local-data." \
      "الحل: ضعه بجانب مجلد المشروع أو داخله، أو اكتب مكانه هكذا:" \
      "  bash scripts/run-local.sh --data /path/to/local-data" \
      "وإذا أردت التشغيل بدون كتب:" \
      "  bash scripts/run-local.sh --no-data"
  fi
}

# Prints the parts whose content is not what it should be, and fails if there are any.
wrong_sums() { (cd "${DATA}" && shasum -a 256 -c SHA256SUMS 2>/dev/null | awk '!/: OK$/ { print; bad = 1 } END { exit bad }'); }

check_data() {
  local sum name missing=""
  step "أفحص ملفات الكتب في: ${DATA}"
  while read -r sum name; do
    if [ -n "${sum}" ] && [ ! -f "${DATA}/${name}" ]; then missing="${missing} ${name}"; fi
  done <"${DATA}/SHA256SUMS"
  if [ -n "${missing}" ]; then die "المشكلة: ملفات ناقصة في مجلد الكتب:" " ${missing}" "الحل: انسخ المجلد كاملًا، ثم أعد نفس الأمر."; fi
  if ! wrong_sums; then
    die "المشكلة: الملفات التي عندها كلمة FAILED فوق تلفت أثناء النسخ." "الحل: انسخها من جديد، ثم أعد نفس الأمر."
  fi
  say "الملفات كاملة وسليمة."
}

data_parts() { awk '{ print $2 }' "${DATA}/SHA256SUMS" | (cd "${DATA}" && while read -r name; do cat "${name}" || exit 1; done); }

in_db() { dc exec -T db sh -c "$1"; }

count_books() { in_db 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB" -Atc "select count(*) from s05_library.book_edition"'; }

books_loaded() { dc exec -T api test -f "${MARK}" 2>/dev/null; }

# Everything goes through the containers' own tar and pg_restore, never through macOS's. The mark is written last, so a
# load that was cut short is done again. The rows go in one transaction: all of them or none.
load_books() {
  local api
  step "أنقل الكتب والأسئلة إلى المنصة. هذا يحصل مرة واحدة فقط."
  api="$(dc ps -q api)"
  data_parts | docker exec -i "${api}" tar -xf - -C /data/library ||
    die "المشكلة: لم يكتمل نقل صور الكتب." "الحل: تأكد أن على جهازك 5 جيجابايت فارغة، ثم أعد نفس الأمر."
  if [ "$(count_books)" = "0" ]; then
    docker exec "${api}" cat /data/library/seed/platform.dump |
      in_db 'cat >/tmp/platform.dump && pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --data-only --single-transaction --exit-on-error /tmp/platform.dump; done=$?; rm -f /tmp/platform.dump; exit $done' ||
      die "المشكلة: لم تدخل نصوص الكتب إلى قاعدة البيانات. لم يُكتب نصفها: إما كلها أو لا شيء." \
        "السبب الأغلب: نسخة الكود أحدث من ملفات الكتب. اطلب ملفات كتب جديدة."
  fi
  docker exec "${api}" sh -c "rm -rf /data/library/seed && date >${MARK}"
  say "انتهى النقل."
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

  step "أبني المنصة. أول مرة تحتاج إنترنت وعدة دقائق، وبعدها أسرع."
  dc build || die "المشكلة: لم يكتمل البناء. السبب مكتوب في آخر الأسطر فوق." \
    "أكثر الأسباب: انقطاع الإنترنت، أو امتلاء القرص. أعد نفس الأمر." \
    "إذا تكررت، فأرسل آخر 30 سطرًا إلى Claude."

  step "أشغّل المنصة."
  if [ "${MADE_ENV}" = "yes" ] && [ "${had_volume}" = "yes" ]; then
    renew_database_password || die "المشكلة: لم تشتغل قاعدة البيانات." "شغّل هذا وأرسل ما يظهر إلى Claude:" "  bash scripts/run-local.sh logs db"
  fi
  if ! dc up -d || ! wait_until_it_answers; then
    dc ps -a || true
    die "المشكلة: لم تشتغل المنصة كاملة." "شغّل هذا وأرسل ما يظهر إلى Claude:" "  bash scripts/run-local.sh logs"
  fi

  if [ "${WITH_DATA}" = "yes" ] && ! books_loaded; then
    if [ "${had_volume}" = "yes" ]; then
      need_data
      check_data
    fi
    load_books
  fi
  welcome
  say "" "LOG IN with a ready student (development only):"
  demo || true
}

welcome() {
  say "" \
    "READY. Open in your browser:  ${SITE}" \
    "API docs:                     ${API}/docs" \
    "Sign-up code:                 bash scripts/run-local.sh code" \
    "" \
    "المنصة تعمل الآن على جهازك." \
    "" \
    "افتح الموقع في المتصفح:" \
    "  ${SITE}" \
    "صفحة الـ API (كل الطلبات بين الواجهة والخلفية):" \
    "  ${API}/docs" \
    "" \
    "لإنشاء حساب:" \
    "  1. افتح الموقع واضغط «إنشاء حساب»." \
    "  2. اكتب بياناتك. رقم الهاتف لن تصله أي رسالة." \
    "  3. عندما يطلب الموقع الرمز، اكتب هنا في Terminal:" \
    "       bash scripts/run-local.sh code" \
    "     سيظهر الرمز. انسخه إلى الموقع." \
    "" \
    "درسان مفتوحان لأي حساب:" \
    "  ${SITE}/book/MT12_SE1/103" \
    "  ${SITE}/book/MT11_SE1/148" \
    "لفتح كل الصفحات: وافق أولًا في ${SITE}/plan/consent" \
    "ثم اكتب، مع اسم المستخدم الذي اخترته:" \
    "       bash scripts/run-local.sh plan USERNAME" \
    "" \
    "للإيقاف:" \
    "       bash scripts/run-local.sh stop"
}

# The other commands ---------------------------------------------------------------------------------------------------

need_running() {
  need_docker
  env_or_blank
  if ! is_running api || ! is_running db; then die "المنصة لا تعمل الآن." "شغّلها أولًا:" "  bash scripts/run-local.sh"; fi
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
    die "لا يوجد رمز بعد." "اطلب الرمز من الموقع أولًا (الخطوة 1 من إنشاء الحساب)، ثم أعد هذا الأمر."
  fi
  read -r number where minutes <<EOF
${found}
EOF
  say "" "آخر رمز:" "" "    ${number}" "" "أُرسل إلى: ${where}" "قبل: ${minutes} دقيقة. الرمز يعمل 10 دقائق."
}

plan() {
  local username="$1" wanted="${2:-pro}"
  case "${username}" in
    '' | -*) die "اكتب اسم المستخدم الذي اخترته في الموقع، هكذا:" "  bash scripts/run-local.sh plan USERNAME" ;;
  esac
  case "${wanted}" in
    basic | plus | pro | none) ;;
    *) die "الباقة واحدة من: basic أو plus أو pro، أو none لإلغائها." ;;
  esac
  need_running
  need_development
  dc exec -T api python -m scripts.create_first_superuser >/dev/null 2>&1 ||
    die "المشكلة: لم أستطع صنع حساب الموظف المحلي الذي يعطي الباقة." "أعد التشغيل ثم جرّب مرة ثانية:" "  bash scripts/run-local.sh"
  if ! dc exec -T -e LOG_LEVEL=ERROR api python -m scripts.grant_plan "${username}" "${wanted}" --by "$(env_value ADMIN_USERNAME)" --days 365; then
    die "لم تتغير الباقة. السبب مكتوب في السطر فوق." \
      "No student is called: اسم المستخدم غير صحيح." \
      "Refused: عنده باقة الآن. ألغها أولًا:" "  bash scripts/run-local.sh plan ${username} none"
  fi
  say "" "تم. إذا بقيت الصفحات مقفلة، فالموافقة ناقصة. افتح:" "  ${SITE}/plan/consent"
}

status() {
  need_docker
  env_or_blank
  dc ps -a --format 'table {{.Service}}\t{{.State}}\t{{.Status}}'
  say ""
  if answers "${SITE}/"; then say "الموقع يعمل: ${SITE}"; else say "الموقع لا يعمل."; fi
  if answers "${API}/ready"; then say "الخلفية (backend) تعمل: ${API}/docs"; else say "الخلفية (backend) لا تعمل."; fi
  if is_running api; then
    if books_loaded; then say "الكتب موجودة."; else say "الكتب غير موجودة."; fi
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
  say "" "توقفت المنصة. حساباتك والكتب محفوظة." "للتشغيل من جديد:" "  bash scripts/run-local.sh"
}

reset() {
  local answer=""
  need_docker
  env_or_blank
  if [ "${YES}" != "yes" ]; then
    say "سأحذف من جهازك: الحسابات التي صنعتها هنا، ونسخة الكتب داخل Docker، وبرامج هذه المنصة." \
      "لن ألمس أي مشروع آخر، ولا مجلد local-data، ولا الكود." \
      "لا يمكن التراجع عن هذا."
    printf '%s' "اكتب yes للحذف، أو اضغط Enter للإلغاء: "
    read -r answer || true
    if [ "${answer}" != "yes" ]; then
      say "" "لم أحذف شيئًا."
      return 0
    fi
  fi
  dc down --volumes --remove-orphans
  docker image rm study-platform-backend study-platform-web >/dev/null 2>&1 || true
  say "" "تم الحذف. للبدء من جديد:" "  bash scripts/run-local.sh"
}

usage() {
  say "الأوامر:" \
    "  bash scripts/run-local.sh                      تشغيل المنصة" \
    "  bash scripts/run-local.sh --data FOLDER        تشغيل، ومجلد الكتب في مكان آخر" \
    "  bash scripts/run-local.sh demo                 ready students to log in with (username and password are printed)" \
    "  bash scripts/run-local.sh code                 آخر رمز لإنشاء الحساب" \
    "  bash scripts/run-local.sh plan USERNAME        فتح كل الصفحات لحساب" \
    "  bash scripts/run-local.sh status               ما الذي يعمل الآن" \
    "  bash scripts/run-local.sh logs                 سجل ما حدث (logs)" \
    "  bash scripts/run-local.sh stop                 إيقاف بدون حذف" \
    "  bash scripts/run-local.sh reset                حذف الحسابات ونسخة الكتب من Docker"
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
          [ "$#" -ge 2 ] || die "اكتب مكان المجلد بعد --data"
          DATA="$2"
          shift
          ;;
        "start --data="*) DATA="${1#--data=}" ;;
        "start --no-data") WITH_DATA="no" ;;
        "reset --yes") YES="yes" ;;
        *) die "لا أعرف هذا الخيار: $1" "لرؤية الأوامر:" "  bash scripts/run-local.sh help" ;;
      esac
      shift
    done
    "${COMMAND}"
    ;;
  plan)
    set_addresses
    plan "${1:-}" "${2:-}"
    ;;
  logs) logs "$@" ;;
  code | demo | status | stop | usage)
    set_addresses
    "${COMMAND}"
    ;;
  *)
    usage >&2
    exit 2
    ;;
esac
