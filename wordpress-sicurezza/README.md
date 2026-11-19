# Sunday Coding — sicurezza: WordPress multisito e server

Materiale delle puntate gratuite del 22 e 29 novembre 2026 di [Sunday Coding](https://sundaycoding.substack.com).
I siti di esempio sono quattro: `mario`, `panettiere`, `farmacia`, `mio_cugino` (domini `*.example`, per mio_cugino `mio-cugino.example`: nei nomi DNS l'underscore non è ammesso).
L'utente del web server è `giangio`, il gruppo che lo lascia affacciare ai siti è `siti`, l'utente SSH è `ingresso`.

**Non incollate niente che non capite.** Le puntate spiegano il perché di ogni scelta: leggete quelle prima.

## scripts/
- `nuovo_sito.sh` — costruisce un sito WordPress isolato (utente, cartelle, pool PHP-FPM, database, wp-config, sudoers). Da root. Uso: `nuovo_sito.sh mio_cugino cugino.example cugino@example.org`. Lo slug: lettere minuscole, cifre e underscore, 2-15 caratteri.
- `banna_bruteforce.py` — banna con iptables chi fa bruteforce su SSH. Da root, in cron. Primo giro sempre con `--prova`.
- `test_banna.py` — 12 test: `python3 -m pytest -q test_banna.py`.
- `paesi_dai_log.py` — da che paesi arrivano le richieste (serve `pip install maxminddb` e il database GeoLite2).

## esempi/
Configurazioni di esempio, una per ciascuno dei quattro siti dove ha senso:
- `php-fpm/` — un pool per sito, con utente e gruppo privati.
- `apache/`, `nginx/` — virtual host (PHP bloccato in `uploads`, socket del sito).
- `mariadb/` — database e utente per sito (underscore escapati nel `GRANT`; cambiate la password).
- `sudoers.d/` — `ingresso` può diventare solo l'utente di quel sito.
- `sshd/` — configurazione indurita (il nome con `00-` conta).
- `nginx/geoip2.conf`, `cloudflare/` — blocco per paese, ripristino dell'IP vero, chiusura del server a chi non è Cloudflare.
- `banna/` — cron e whitelist di esempio.

Collaudato su Ubuntu 24.04 (MariaDB 10.11, PHP 8.3-FPM, Apache 2.4, nginx 1.24, OpenSSH 9.6).
Non verificato: Apache con `mod_maxminddb`, `mod_remoteip`, gli elenchi veri di Cloudflare.
Provate tutto su una macchina di prova prima.
