#!/usr/bin/env python3
"""Da che paesi arrivano le richieste? Uso: paesi_dai_log.py /var/log/apache2/access.log [GeoLite2-Country.mmdb]"""
import sys
from collections import Counter

import maxminddb

log = sys.argv[1]
db = sys.argv[2] if len(sys.argv) > 2 else "/usr/share/GeoIP/GeoLite2-Country.mmdb"

paesi = Counter()
with maxminddb.open_database(db) as geo, open(log, errors="replace") as f:
    for riga in f:
        ip = riga.split(" ", 1)[0]       # nel formato "combined" l'IP è il primo campo
        try:
            rec = geo.get(ip)             # None se l'IP non è nel database
        except ValueError:                # non è un IP (riga spezzata, log di altro tipo)
            continue
        paesi[(rec or {}).get("country", {}).get("iso_code", "??")] += 1

totale = sum(paesi.values())
for codice, n in paesi.most_common(15):
    print(f"{codice:3} {n:8d} {100 * n / totale:5.1f}%")
