"""
Da WooCommerce alle "schede" che finiscono in Qdrant.

Due sorgenti, stessa forma dei dati:
  - il negozio vero, con la REST API wc/v3 (chiavi in sola lettura!)
  - il file del catalogo finto, per giocare senza negozio

La decisione importante di questo file è la GRANULARITÀ:
un punto in Qdrant = un prodotto in un colore.
Né un punto per prodotto, né un punto per variazione.
Il perché è spiegato sopra a schede_da_prodotto().
"""

import html
import json
import os
import re
import uuid
from pathlib import Path

import requests

from catalogo import FAMIGLIE_COLORE, TAGLIE

# Un namespace fisso per gli UUID dei punti. Vedi id_punto().
NAMESPACE_PUNTI = uuid.UUID("5d1e7c0d-1998-4c64-8000-000000000020")


# ---------------------------------------------------------------------------
# SORGENTI
# ---------------------------------------------------------------------------
def leggi_da_file(percorso="dati/woo_finto.json"):
    dati = json.loads(Path(percorso).read_text())
    for p in dati["products"]:
        yield p, dati["variations"].get(str(p["id"]), [])


def leggi_da_woocommerce(base_url=None, ck=None, cs=None):
    """
    Legge i prodotti pubblicati dal negozio vero.

    Le chiavi si creano in WooCommerce > Impostazioni > Avanzate > REST API.
    Createle con permesso SOLO LETTURA: questo script non deve poter
    cambiare un prezzo nemmeno per sbaglio.
    """
    base_url = base_url or os.environ["WOO_URL"]
    auth = (ck or os.environ["WOO_CK"], cs or os.environ["WOO_CS"])
    s = requests.Session()
    s.auth = auth  # basic auth: va bene SOLO su HTTPS

    def tutte_le_pagine(path, **params):
        # 100 è il massimo che l'API concede per pagina.
        # Meno richieste = meno carico sul negozio, che nel frattempo vende.
        page = 1
        while True:
            r = s.get(f"{base_url}/wp-json/wc/v3/{path}",
                      params={"per_page": 100, "page": page, **params}, timeout=30)
            r.raise_for_status()
            yield from r.json()
            # WooCommerce dice quante pagine ci sono nell'header: usiamolo,
            # invece di andare avanti finché arriva una pagina vuota.
            if page >= int(r.headers.get("X-WP-TotalPages", 1)):
                break
            page += 1

    for p in tutte_le_pagine("products", status="publish", type="variable"):
        variazioni = list(tutte_le_pagine(f"products/{p['id']}/variations"))
        yield p, variazioni


# ---------------------------------------------------------------------------
# TRASFORMAZIONE
# ---------------------------------------------------------------------------
def testo_pulito(h):
    # Le descrizioni di WooCommerce sono HTML. Al modello e all'indice
    # delle parole i tag non servono, anzi sporcano.
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h or ""))).strip()


def attributo(prodotto, nome):
    # Cerco l'attributo per nome, senza badare alle maiuscole:
    # nei negozi veri trovate "Colore", "colore", "COLORE"...
    for a in prodotto.get("attributes", []):
        if a["name"].strip().lower() == nome.lower():
            return a["options"]
    return []


def famiglia_colore(nome_colore):
    n = nome_colore.lower()
    # Prima i sinonimi lunghi, poi quelli corti: "blu chiaro" deve vincere
    # su "chiaro", altrimenti "Blu chiaro" e "Chiaro" sono la stessa cosa
    # solo per fortuna.
    coppie = sorted(((s, f) for f, sin in FAMIGLIE_COLORE.items() for s in sin), key=lambda x: -len(x[0]))
    for sinonimo, fam in coppie:
        if sinonimo in n:
            return fam
    return "altro"


def id_punto(product_id, colore):
    """
    L'id del punto in Qdrant è un UUID calcolato da prodotto + colore.

    Perché non un contatore? Perché così lo stesso prodotto nello stesso
    colore ha SEMPRE lo stesso id. Ogni sincronizzazione sovrascrive il punto
    giusto invece di crearne un doppione. È la differenza tra rifare il letto
    e comprarne uno nuovo ogni mattina.
    """
    return str(uuid.uuid5(NAMESPACE_PUNTI, f"{product_id}:{colore.strip().lower()}"))


def schede_da_prodotto(prodotto, variazioni):
    """
    Un punto per ogni (prodotto, colore).

    - Un punto per PRODOTTO non va: un jeans nero e lo stesso jeans
      azzurro slavato sono due cose diverse per chi cerca "jeans chiari".
      Il colore cambia il significato, quindi deve cambiare il punto.
    - Un punto per VARIAZIONE (colore × taglia) nemmeno: la W30 e la W32
      dello stesso jeans sono identiche, avremmo nove punti uguali e nove
      risultati uguali in fila. La taglia non cambia il significato,
      cambia solo la disponibilità: quindi va nel payload, in una lista.
    """
    genere = (prodotto.get("categories") or [{}])[0].get("slug", "")
    marca = (prodotto.get("brands") or [{}])[0].get("name", "")
    stile = (attributo(prodotto, "Stile") or [""])[0].lower().replace(" ", "_")
    vita = (attributo(prodotto, "Altezza in vita") or [""])[0]

    # Raggruppo le variazioni per colore.
    per_colore = {}
    for v in variazioni:
        attrs = {a["name"].lower(): a["option"] for a in v["attributes"]}
        per_colore.setdefault(attrs.get("colore", ""), []).append((attrs.get("taglia", ""), v))

    for colore, righe in per_colore.items():
        # Ordinate come sull'etichetta (4A, 6A... 14A), non in ordine alfabetico
        # (10A, 12A, 4A...): la lista la legge anche un essere umano.
        ordine = {t: i for i, t in enumerate(TAGLIE.get(genere, []))}
        disponibili = sorted((t for t, v in righe if v["stock_status"] == "instock"),
                             key=lambda t: (ordine.get(t, 99), t))
        prezzi = [float(v["price"]) for _, v in righe if v.get("price")]
        yield {
            "id": id_punto(prodotto["id"], colore),
            "payload": {
                "product_id": prodotto["id"],
                "nome": prodotto["name"],
                "genere": genere,
                "marca": marca,
                "stile": stile,
                "vita": vita,
                "colore": colore,
                "famiglia_colore": famiglia_colore(colore),
                # Il prezzo minimo del colore: è quello che il cliente vede
                # come "a partire da", ed è quello giusto per il filtro "sotto X euro".
                "prezzo": min(prezzi) if prezzi else None,
                "taglie_disponibili": disponibili,
                "disponibile": bool(disponibili),
                "url": prodotto.get("permalink"),
            },
            # Il testo da cercare: nome, colore commerciale, descrizioni.
            # NON ci metto genere, vita, prezzo: quelli sono filtri,
            # e un filtro scritto nel testo diventa un suggerimento vago.
            "testo": " ".join([
                prodotto["name"], colore,
                testo_pulito(prodotto.get("short_description")),
                testo_pulito(prodotto.get("description")),
            ]),
        }
