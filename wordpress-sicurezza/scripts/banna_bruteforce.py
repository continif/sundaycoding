#!/usr/bin/env python3
"""banna_bruteforce.py — banna con iptables gli IP che fanno bruteforce su SSH.

Da lanciare COME ROOT ogni minuto (cron o timer systemd). Idempotente: si può lanciare
cento volte di fila e il risultato è lo stesso.

    banna_bruteforce.py --prova        # mostra cosa farebbe, non tocca niente
    banna_bruteforce.py --lista        # chi è bannato adesso e fino a quando
    banna_bruteforce.py --sbanna IP    # il pulsante di emergenza
"""
import argparse
import fcntl
import ipaddress
import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime

LOG = "/var/log/auth.log"
STATO = "/var/lib/banna/stato.json"
WHITELIST = "/etc/banna/whitelist.txt"
LOCK = "/run/banna.lock"
CATENA = "BANNA"
# Sostituibile da fuori: i test usano un iptables finto, la prova generale usa quello vero.
IPTABLES = os.environ.get("IPTABLES", "iptables")
IP6TABLES = os.environ.get("IP6TABLES", "ip6tables")
# Leggiamo solo la coda del log: il costo di ogni giro resta proporzionale alla finestra,
# non a quanto è grosso auth.log dopo un mese senza rotazione.
CODA_BYTE = 5_000_000

MESI = {m: i for i, m in enumerate(
    "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), start=1)}

# Dalla 9.8 le righe arrivano da sshd-session (dalla 10.0 anche da sshd-auth): i log non dicono più solo "sshd[...]".
RE_SSHD = re.compile(r"sshd(?:-session|-auth)?\[\d+\]: (?P<msg>.*)$")
RE_ISO = re.compile(r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?(?:[+-]\d\d:\d\d|Z))\s")
RE_SYSLOG = re.compile(r"^([A-Z][a-z]{2})\s+(\d+)\s+(\d\d):(\d\d):(\d\d)\s")
RE_ENDPOINT = re.compile(r"(\S+) port \d+")

# Le righe che contano come "colpa". Si riconoscono dall'INIZIO del messaggio, mai da dove capitano
# nella riga: il nome utente lo sceglie l'attaccante e può contenere qualsiasi testo.
COLPE = ("Failed password for", "Failed publickey for", "Invalid user ",
         "maximum authentication attempts exceeded",
         "Connection closed by invalid user", "Connection closed by authenticating user",
         "Disconnected from invalid user", "Disconnected from authenticating user")


def epoca(riga, adesso):
    """Timestamp della riga in secondi, o None. Gestisce i due formati che trovi in giro."""
    m = RE_ISO.match(riga)
    if m:  # rsyslog moderno (Ubuntu 22.04+, Debian 12): 2026-11-19T01:23:45.123456+01:00
        return datetime.fromisoformat(m.group(1).replace("Z", "+00:00")).timestamp()
    m = RE_SYSLOG.match(riga)
    if m:  # syslog classico, senza anno: Nov 19 01:23:45
        # Il mese si traduce con un dizionario, NON con strptime("%b"): %b dipende dal locale
        # e con LANG=it_IT "Nov" smette di essere un mese. (Timeggeddon, atto secondo.)
        mese, giorno, h, mi, s = m.groups()
        anno = datetime.fromtimestamp(adesso).year
        t = datetime(anno, MESI[mese], int(giorno), int(h), int(mi), int(s)).timestamp()
        # A gennaio le righe di dicembre non hanno l'anno: se la data è nel futuro è dell'anno scorso.
        return t if t <= adesso + 86400 else datetime(anno - 1, MESI[mese], int(giorno),
                                                      int(h), int(mi), int(s)).timestamp()
    return None


def ultimo_ip(msg):
    """L'IP del client è l'ULTIMO 'X port N' del messaggio.

    Il nome utente sta PRIMA dell'IP e lo sceglie chi attacca: ci può scrivere dentro
    'x from 1.2.3.4 port 22' per farci bannare un IP a sua scelta (il tuo, quello di Cloudflare,
    il gateway dell'ufficio). Dopo l'IP vero, invece, scrive solo sshd. Quindi si prende l'ultimo.
    """
    trovati = RE_ENDPOINT.findall(msg)
    if not trovati:
        return None
    try:
        return ipaddress.ip_address(trovati[-1])
    except ValueError:
        return None


def analizza(righe, adesso, finestra):
    """Ritorna (colpe per IP, set di IP che hanno fatto login valido) nella finestra."""
    colpe, validi = defaultdict(int), set()
    for riga in righe:
        t = epoca(riga, adesso)
        if t is None or adesso - t > finestra:
            continue
        m = RE_SSHD.search(riga)
        if not m:
            continue
        msg = m.group("msg")
        ip = ultimo_ip(msg)
        if ip is None:
            continue
        if msg.startswith("Accepted "):
            validi.add(ip)
        elif msg.startswith(COLPE):
            colpe[ip] += 1
    return colpe, validi


def leggi_coda(percorso, max_byte):
    with open(percorso, "rb") as f:
        f.seek(0, os.SEEK_END)
        fine = f.tell()
        f.seek(max(0, fine - max_byte))
        righe = f.read().decode("utf-8", errors="replace").splitlines()
    return righe[1:] if fine > max_byte else righe  # la prima riga può essere tagliata a metà


def carica_whitelist(percorso):
    reti = []
    if os.path.exists(percorso):
        for riga in open(percorso, encoding="utf-8"):
            riga = riga.split("#")[0].strip()
            if riga:
                reti.append(ipaddress.ip_network(riga, strict=False))
    return reti


def sessioni_aperte(porta):
    """IP con una sessione SSH aperta ORA: non li banniamo mai, nemmeno se stanno sbagliando password."""
    try:
        out = subprocess.run(["ss", "-Htn", "state", "established", f"( sport = :{porta} )"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return set()
    ip = set()
    for riga in out.splitlines():
        campi = riga.split()
        if len(campi) >= 4:
            try:
                ip.add(ipaddress.ip_address(campi[3].rsplit(":", 1)[0].strip("[]")))
            except ValueError:
                pass
    return ip


def da_proteggere(ip, whitelist):
    # is_global è falso per loopback, reti private, link-local e gli intervalli riservati:
    # il bruteforce "dalla LAN" o dalla VPN si risolve a mano, non con un DROP che ti chiude fuori.
    return (not ip.is_global) or any(ip in rete for rete in whitelist if rete.version == ip.version)


# --- iptables -------------------------------------------------------------------------------------

def ipt(ip_o_versione, *args):
    versione = ip_o_versione if isinstance(ip_o_versione, int) else ip_o_versione.version
    binario = IPTABLES if versione == 4 else IP6TABLES
    # -w: aspetta il lock di xtables invece di fallire se un altro processo sta toccando le regole.
    return subprocess.run([binario, "-w", *args], capture_output=True, text=True)


def prepara_catene():
    """Una catena nostra, agganciata in cima a INPUT. Le regole degli altri non si toccano:
    per togliere tutto basta svuotare la catena BANNA."""
    for v in (4, 6):
        if ipt(v, "-nL", CATENA).returncode != 0:
            ipt(v, "-N", CATENA)
        if ipt(v, "-C", "INPUT", "-j", CATENA).returncode != 0:
            ipt(v, "-I", "INPUT", "1", "-j", CATENA)


def regola_presente(ip):
    return ipt(ip, "-C", CATENA, "-s", str(ip), "-j", "DROP").returncode == 0


def banna(ip):
    if not regola_presente(ip):
        ipt(ip, "-A", CATENA, "-s", str(ip), "-j", "DROP")


def sbanna(ip):
    while regola_presente(ip):
        ipt(ip, "-D", CATENA, "-s", str(ip), "-j", "DROP")


# --- stato ----------------------------------------------------------------------------------------

def carica_stato():
    try:
        with open(STATO, encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}


def salva_stato(stato):
    # Scrittura atomica: file temporaneo + rename. Se muore a metà non resta uno stato troncato
    # (e senza stato dopo un reboot dimenticheremmo chi avevamo bannato).
    os.makedirs(os.path.dirname(STATO), mode=0o700, exist_ok=True)
    tmp = STATO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(stato, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, STATO)


def log(msg):
    print(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}", file=sys.stderr)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--log", default=LOG)
    p.add_argument("--soglia", type=int, default=8, help="righe 'colpevoli' nella finestra (default 8)")
    p.add_argument("--finestra", type=int, default=600, help="secondi guardati all'indietro (default 600)")
    p.add_argument("--durata", type=int, default=86400, help="secondi di ban (default 24 ore)")
    p.add_argument("--porta", type=int, default=22)
    p.add_argument("--prova", action="store_true", help="non tocca iptables né lo stato")
    p.add_argument("--lista", action="store_true")
    p.add_argument("--sbanna", metavar="IP")
    a = p.parse_args()

    if os.geteuid() != 0 and not a.prova:
        sys.exit("serve root (o --prova)")

    # Un solo giro alla volta: se il precedente è ancora in corso, questo se ne va senza rumore.
    lock = open(LOCK, "w") if os.geteuid() == 0 else None
    if lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return

    stato = carica_stato()
    adesso = time.time()

    if a.lista:
        for ip, scade in sorted(stato.items(), key=lambda x: x[1]):
            print(f"{ip}\tscade {datetime.fromtimestamp(scade):%Y-%m-%d %H:%M}")
        return
    if a.sbanna:
        ip = ipaddress.ip_address(a.sbanna)
        sbanna(ip)
        stato.pop(str(ip), None)
        salva_stato(stato)
        log(f"SBANNATO {ip} (se è un IP tuo mettilo anche in {WHITELIST}: finché è nel log, al prossimo giro rientra)")
        return

    whitelist = carica_whitelist(WHITELIST)
    colpe, validi = analizza(leggi_coda(a.log, CODA_BYTE), adesso, a.finestra)
    aperte = sessioni_aperte(a.porta)

    if not a.prova:
        prepara_catene()
        # 1. Scaduti: via. 2. Ancora attivi: li rimetto (dopo un reboot le regole iptables sono sparite).
        for s in list(stato):
            ip = ipaddress.ip_address(s)
            if stato[s] <= adesso:
                sbanna(ip)
                del stato[s]
                log(f"SCADUTO {ip}")
            else:
                banna(ip)

    for ip, n in sorted(colpe.items(), key=lambda x: -x[1]):
        if n < a.soglia or str(ip) in stato:
            continue
        if ip in validi or ip in aperte or da_proteggere(ip, whitelist):
            log(f"SALTO {ip}: {n} colpe ma è protetto (login valido, sessione aperta, whitelist o non pubblico)")
            continue
        log(f"{'(prova) ' if a.prova else ''}BANNO {ip}: {n} colpe in {a.finestra}s")
        if not a.prova:
            banna(ip)
            stato[str(ip)] = adesso + a.durata

    if not a.prova:
        salva_stato(stato)


if __name__ == "__main__":
    main()
