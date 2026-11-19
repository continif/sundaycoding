"""Test di banna_bruteforce.py. Lancio:  python3 -m pytest -q test_banna.py"""
import ipaddress
from datetime import datetime

import banna_bruteforce as b

ADESSO = datetime(2026, 11, 19, 1, 30, 0).timestamp()
ATT = "45.148.10.5"      # "attaccante": un IP pubblico qualsiasi (is_global = True)
VITTIMA = "91.240.118.9"  # un IP pubblico che l'attaccante vorrebbe farci bannare


def riga_iso(msg, secondi_fa=30, proc="sshd-session[1234]"):
    t = datetime.fromtimestamp(ADESSO - secondi_fa).astimezone()
    return f"{t.isoformat(timespec='microseconds')} srv {proc}: {msg}"


def test_conta_le_colpe_per_ip():
    righe = [riga_iso(f"Failed password for root from {ATT} port {4000 + i} ssh2") for i in range(5)]
    colpe, validi = b.analizza(righe, ADESSO, 600)
    assert colpe[ipaddress.ip_address(ATT)] == 5 and not validi


def test_riconosce_sshd_vecchio_e_nuovo():
    for proc in ("sshd[99]", "sshd-session[99]", "sshd-auth[99]"):
        colpe, _ = b.analizza([riga_iso(f"Invalid user admin from {ATT} port 1", proc=proc)], ADESSO, 600)
        assert colpe[ipaddress.ip_address(ATT)] == 1, proc


def test_iniezione_nel_nome_utente_non_sposta_l_ip():
    # l'attaccante si chiama "x from <VITTIMA> port 22": deve essere bannato LUI, non la vittima
    furbo = f"Invalid user x from {VITTIMA} port 22 from {ATT} port 5555"
    colpe, _ = b.analizza([riga_iso(furbo)], ADESSO, 600)
    assert ipaddress.ip_address(ATT) in colpe and ipaddress.ip_address(VITTIMA) not in colpe


def test_iniezione_anche_con_ssh2_e_preauth():
    furbo = f"Failed password for invalid user a from {VITTIMA} port 1 ssh2 from {ATT} port 9 ssh2"
    colpe, _ = b.analizza([riga_iso(furbo)], ADESSO, 600)
    assert list(colpe) == [ipaddress.ip_address(ATT)]
    furbo2 = f"Connection closed by invalid user zz {VITTIMA} port 1 {ATT} port 7 [preauth]"
    colpe, _ = b.analizza([riga_iso(furbo2)], ADESSO, 600)
    assert list(colpe) == [ipaddress.ip_address(ATT)]


def test_accepted_finto_dentro_il_nome_utente_non_vale():
    # il messaggio NON inizia con "Accepted": è una colpa, non un login valido
    furbo = f"Invalid user Accepted publickey for root from {ATT} port 1 ssh2 from {ATT} port 1"
    colpe, validi = b.analizza([riga_iso(furbo)], ADESSO, 600)
    assert not validi and colpe[ipaddress.ip_address(ATT)] == 1


def test_login_valido_viene_registrato():
    _, validi = b.analizza([riga_iso(f"Accepted publickey for ingresso from {ATT} port 5 ssh2: ED25519 SHA256:abc")],
                           ADESSO, 600)
    assert ipaddress.ip_address(ATT) in validi


def test_fuori_finestra_non_conta():
    colpe, _ = b.analizza([riga_iso(f"Failed password for root from {ATT} port 1 ssh2", secondi_fa=700)], ADESSO, 600)
    assert not colpe


def test_formato_syslog_classico_e_cambio_anno():
    colpe, _ = b.analizza([f"Nov 19 01:29:40 srv sshd[1]: Failed password for root from {ATT} port 1 ssh2"], ADESSO, 600)
    assert colpe[ipaddress.ip_address(ATT)] == 1
    # a gennaio una riga "Dec 31" è dell'anno scorso, non del futuro
    gen = datetime(2027, 1, 1, 0, 0, 30).timestamp()
    colpe, _ = b.analizza([f"Dec 31 23:59:50 srv sshd[1]: Failed password for root from {ATT} port 1 ssh2"], gen, 600)
    assert colpe[ipaddress.ip_address(ATT)] == 1


def test_il_mese_non_dipende_dal_locale(monkeypatch):
    import locale
    try:
        locale.setlocale(locale.LC_TIME, "it_IT.UTF-8")
    except locale.Error:
        pass  # locale non installato: il test resta valido, dimostra solo meno
    assert b.epoca("Nov 19 01:29:40 srv sshd[1]: x", ADESSO) is not None


def test_ipv6():
    colpe, _ = b.analizza([riga_iso("Failed password for root from 2a01:4f8:c17:1::1 port 1 ssh2")], ADESSO, 600)
    assert ipaddress.ip_address("2a01:4f8:c17:1::1") in colpe


def test_protezioni():
    wl = [ipaddress.ip_network("45.148.10.0/24")]
    assert b.da_proteggere(ipaddress.ip_address(ATT), wl)                    # in whitelist
    assert b.da_proteggere(ipaddress.ip_address("10.0.0.7"), [])             # privato
    assert b.da_proteggere(ipaddress.ip_address("127.0.0.1"), [])            # loopback
    assert b.da_proteggere(ipaddress.ip_address("203.0.113.9"), [])          # intervallo riservato
    assert not b.da_proteggere(ipaddress.ip_address(VITTIMA), wl)            # pubblico, fuori whitelist


def test_leggi_coda_scarta_la_riga_tagliata(tmp_path):
    f = tmp_path / "auth.log"
    f.write_text("\n".join(f"riga numero {i:04d}" for i in range(1000)) + "\n")
    righe = b.leggi_coda(str(f), 200)
    assert righe[-1] == "riga numero 0999" and all(r.startswith("riga numero") and len(r) == 16 for r in righe)
