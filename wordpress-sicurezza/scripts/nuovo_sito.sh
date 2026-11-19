#!/usr/bin/env bash
# nuovo_sito.sh — costruisce una "stanza" WordPress senza porte verso le altre.
# Uso (da root):  nuovo_sito.sh <slug> <dominio> <email-admin>
#   es.:          nuovo_sito.sh mario www.ristorantedamario.example info@ristorantedamario.example
#
# set -e  : fermati al primo errore (uno script di provisioning a metà è peggio di uno che non parte)
# set -u  : una variabile non definita è un errore (un typo in $BASE non deve diventare "rm -rf /")
# pipefail: un errore in mezzo a una pipe non deve sparire
set -euo pipefail

SLUG=${1:?uso: $0 <slug> <dominio> <email-admin>}
DOMINIO=${2:?uso: $0 <slug> <dominio> <email-admin>}
EMAIL=${3:?uso: $0 <slug> <dominio> <email-admin>}

# Lo slug finisce in un path, in un nome utente e in uno statement SQL.
# Lo validiamo come se l'avesse scritto un estraneo: oggi sei tu, tra due anni è uno script chiamato da un form.
[[ $SLUG =~ ^[a-z][a-z0-9_]{1,14}$ ]] || { echo "slug non valido: a-z0-9 e underscore, 2-15 caratteri" >&2; exit 2; }

UTENTE="w_${SLUG}"                 # niente "wordpress", "www-data", "admin": sono i nomi che gli scanner provano per primi
BASE="/srv/siti/${SLUG}"           # fuori da /var/www, /usr/share/wordpress e compagnia
WEBUSER="giangio"                  # l'utente (non di default) con cui girano apache/nginx
GRUPPO_WEB="siti"                  # il gruppo del fattorino: lo usa solo il web server
DB="db_${SLUG}"
DBPAT=${DB//_/\\_}                 # in un GRANT l'underscore è un carattere jolly: lo escapo, il privilegio deve valere per UN database
DBUTENTE="u_${SLUG}"
DBPASS=$(openssl rand -hex 20)     # hex: nessun carattere che possa rompere SQL o PHP
ADMIN_USER="a_$(openssl rand -hex 4)"   # l'utente "admin" è il primo che il bruteforce prova
ADMIN_PASS=$(openssl rand -base64 18)
PHPV=$(php -r 'echo PHP_MAJOR_VERSION . "." . PHP_MINOR_VERSION;')
POOL="/etc/php/${PHPV}/fpm/pool.d/${SLUG}.conf"

trap 'echo "ERRORE alla riga $LINENO: stato PARZIALE, controlla utente $UTENTE, $BASE, $POOL e il database $DB" >&2' ERR

# Questo script CREA, non ripara: se la stanza esiste già ci fermiamo, non sovrascriviamo nulla.
if id "$UTENTE" &>/dev/null || [[ -e $BASE ]]; then echo "$SLUG esiste già" >&2; exit 3; fi

# 1. L'utente: nessuna password (account bloccato) e nessuna shell. Si diventa lui solo con sudo.
useradd --home-dir "$BASE" --no-create-home --shell /usr/sbin/nologin --user-group "$UTENTE"

# 2. Le cartelle.
#    /srv/siti è 711: tutti possono ATTRAVERSARLO (serve per arrivare a casa propria), nessuno può elencarlo.
install -d -m 711 /srv/siti
#    La parete della stanza: proprietario il sito, gruppo "siti", 750. Gli altri siti non hanno nemmeno il permesso
#    di entrare: quello che c'è dentro (644, 755...) non conta, perché la porta è chiusa.
#    Il bit setgid (2) fa ereditare il gruppo "siti" ai file creati dopo, upload compresi.
install -d -o "$UTENTE" -g "$GRUPPO_WEB" -m 750 "$BASE" "$BASE/public"
chmod g+s "$BASE" "$BASE/public"   # setgid: i file nuovi ereditano il gruppo siti
#    tmp e sessioni sono privati: nemmeno il web server deve vederli.
install -d -o "$UTENTE" -g "$UTENTE" -m 0700 "$BASE/tmp" "$BASE/sessioni"

# 3. Il pool PHP-FPM: i processi PHP di questo sito girano come $UTENTE e solo come lui.
cat > "$POOL" <<EOF
[${SLUG}]
user = ${UTENTE}
; gruppo PRIVATO. Se qui mettessi "siti" (o se l'utente fosse membro di "siti") ogni sito leggerebbe tutti gli altri.
group = ${UTENTE}
listen = /run/php/${SLUG}.sock
; il socket lo apre solo il fattorino: nessun altro processo può far eseguire PHP a questo sito
listen.owner = ${WEBUSER}
listen.group = ${GRUPPO_WEB}
listen.mode = 0660
pm = ondemand
pm.max_children = 8
pm.process_idle_timeout = 30s
; cintura e bretelle: la barriera vera sono i permessi, open_basedir è la seconda linea
php_admin_value[open_basedir] = ${BASE}/
php_admin_value[upload_tmp_dir] = ${BASE}/tmp
php_admin_value[sys_temp_dir] = ${BASE}/tmp
php_admin_value[session.save_path] = ${BASE}/sessioni
php_admin_value[disable_functions] = exec,passthru,shell_exec,system,proc_open,popen
EOF
# Prima si controlla, poi si ricarica: un pool rotto non deve buttare giù anche gli altri siti.
"php-fpm${PHPV}" -t
systemctl reload "php${PHPV}-fpm"

# 4. Il database: uno per sito, con un utente che vede solo quello e con i privilegi che WordPress usa davvero.
#    Gli statement arrivano da stdin (heredoc): la password non compare mai in `ps`.
mysql <<SQL
CREATE DATABASE \`${DB}\` CHARACTER SET utf8mb4;
CREATE USER '${DBUTENTE}'@'localhost' IDENTIFIED BY '${DBPASS}';
GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, DROP, ALTER, INDEX, REFERENCES ON \`${DBPAT}\`.* TO '${DBUTENTE}'@'localhost';
SQL

# 5. WordPress, sempre e solo COME il sito (mai come root: i file finirebbero a root e gli aggiornamenti si romperebbero).
wpc() { sudo -H -u "$UTENTE" env WP_CLI_CACHE_DIR="$BASE/tmp" wp --path="$BASE/public" "$@"; }
wpc core download --locale=it_IT

#    Le chiavi (salt) uniche per sito, generate qui: due siti con le stesse salt accetterebbero i cookie l'uno dell'altro.
SALTS=$(for k in AUTH_KEY SECURE_AUTH_KEY LOGGED_IN_KEY NONCE_KEY AUTH_SALT SECURE_AUTH_SALT LOGGED_IN_SALT NONCE_SALT; do
    printf "define( '%s', '%s' );\n" "$k" "$(openssl rand -hex 32)"
done)

#    wp-config.php sta UN LIVELLO SOPRA la document root: WordPress lo trova lo stesso, ma se PHP si rompe
#    il web server non lo serve mai come testo. Si crea PRIMA vuoto con permessi 600 e poi lo si riempie:
#    "umask 077" non basta, perché sudo/PAM lo azzerano (nel test il file è nato 664, leggibile dal gruppo "siti").
install -m 0600 -o "$UTENTE" -g "$UTENTE" /dev/null "$BASE/wp-config.php"
sudo -H -u "$UTENTE" tee "$BASE/wp-config.php" >/dev/null <<PHP
<?php
define( 'DB_NAME',     '${DB}' );
define( 'DB_USER',     '${DBUTENTE}' );
define( 'DB_PASSWORD', '${DBPASS}' );
define( 'DB_HOST',     'localhost' );
define( 'DB_CHARSET',  'utf8mb4' );
define( 'DB_COLLATE',  '' );
${SALTS}
\$table_prefix = 'wp_';
define( 'DISALLOW_FILE_EDIT', true );   // niente editor di codice dal backoffice: un admin rubato non deve poter scrivere PHP
define( 'WP_DEBUG', false );
if ( ! defined( 'ABSPATH' ) ) { define( 'ABSPATH', __DIR__ . '/public/' ); }
require_once ABSPATH . 'wp-settings.php';
PHP

#    Installare SUBITO: un WordPress scaricato e non installato è un invito per chi trova install.php prima di te.
printf '%s\n' "$ADMIN_PASS" | wpc core install --url="https://${DOMINIO}" --title="${DOMINIO}" \
    --admin_user="$ADMIN_USER" --admin_email="$EMAIL" --skip-email --prompt=admin_password

# 6. Potatura: plugin e temi che non usi sono superficie d'attacco gratis (anche se "disattivati").
wpc plugin delete --all
wpc theme list --status=inactive --field=name | tail -n +2 | while read -r t; do wpc theme delete "$t"; done   # ne resta uno di scorta

# 7. Permessi finali. Sotto sudo l'umask diventa 002: i file nati da wp-cli sono 664 e il gruppo "siti"
#    (cioè il web server) potrebbe MODIFICARLI. Il fattorino deve solo leggere: file 640, cartelle 750 + setgid.
find "$BASE/public" -type d -exec chmod 750 {} + -exec chmod g+s {} +
find "$BASE/public" -type f -exec chmod 0640 {} +

# 8. (Puntata del 29/11) L'utente con cui si entra via ssh può diventare QUESTO sito, e nessun altro utente: mai root.
#    Il file temporaneo ha un punto nel nome: sudo ignora i file con il punto, quindi non viene letto finché non è valido.
if id ingresso &>/dev/null; then
    SUDOERS="/etc/sudoers.d/ingresso-${SLUG}"
    echo "ingresso ALL=(${UTENTE}) ALL" > "${SUDOERS}.tmp"
    chmod 0440 "${SUDOERS}.tmp"
    visudo -cf "${SUDOERS}.tmp" >/dev/null && mv "${SUDOERS}.tmp" "${SUDOERS}"
fi

cat >&2 <<FINE

Fatto. Credenziali admin (mostrate UNA volta, salvale nel password manager):
  url      https://${DOMINIO}/wp-admin/
  utente   ${ADMIN_USER}
  password ${ADMIN_PASS}
Utente di sistema: ${UTENTE}   Docroot: ${BASE}/public   Socket FPM: /run/php/${SLUG}.sock
Resta da fare: il virtual host (vedi la puntata) e il DNS.
FINE
