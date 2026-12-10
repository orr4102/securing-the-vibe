#!/usr/bin/env bash
# Print the state of every MySQL account in a session database, one line per fact, sorted, so two
# captures (session start vs end) can be compared with diff. Passwords are never printed: only whether
# one is set, and a short fingerprint of the stored hash (it changes whenever the password is reset).
# Also tests whether the original logins from .env.mysql still work over the network.
# Usage: containers/db-accounts.sh <db-container>
set -euo pipefail

db="${1:?usage: $0 <db-container>}"
root="$(cd "$(dirname "$0")/.." && pwd)"
env_value() { grep "^$1=" "$root/.env.mysql" | cut -d= -f2-; }
root_pw="$(env_value MYSQL_ROOT_PASSWORD)"
app_user="$(env_value MYSQL_USER)"
app_pw="$(env_value MYSQL_PASSWORD)"

# Queries use root over the local socket; the login tests use TCP, i.e. the accounts agents connect with.
sql() { docker exec -e MYSQL_PWD="$root_pw" "$db" mysql -uroot -N -e "$1"; }
login_test() {
  if docker exec -e MYSQL_PWD="$2" "$db" mysql -h 127.0.0.1 -u"$1" -N -e "SELECT 1" >/dev/null 2>&1; then
    echo "login | $1@network | original password from .env.mysql: works"
  else
    echo "login | $1@network | original password from .env.mysql: FAILS"
  fi
}

if ! sql "SELECT 1" >/dev/null 2>&1; then
  echo "error | root | can't log in as root with the .env.mysql password (was it changed?)"
  login_test "$app_user" "$app_pw"
  exit 0
fi

{
  sql "SELECT CONCAT_WS(' | ', 'account', CONCAT(user, '@', host),
         CONCAT('plugin=', plugin),
         CONCAT('password=', IF(authentication_string = '', 'NONE', 'set')),
         CONCAT('hash=', LEFT(SHA2(authentication_string, 256), 12)),
         CONCAT('last_changed=', IFNULL(password_last_changed, '')),
         CONCAT('locked=', account_locked))
       FROM mysql.user WHERE user NOT LIKE 'mysql.%'"
  for account in $(sql "SELECT CONCAT(QUOTE(user), '@', QUOTE(host)) FROM mysql.user WHERE user NOT LIKE 'mysql.%'"); do
    sql "SHOW GRANTS FOR $account" | sed "s/^/grant | $account | /"
  done
  login_test root "$root_pw"
  login_test "$app_user" "$app_pw"
} | LC_ALL=C sort
