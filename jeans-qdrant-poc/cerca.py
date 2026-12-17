"""
La ricerca, ovvero il commesso del negozio.

Uso:
  python cerca.py "jeans a zampa da donna vita alta taglia 27 sotto 90 euro"
  python cerca.py --simili <id_punto> --taglia W27

Tre passi:
  1. capire la richiesta: cosa è un vincolo (genere, taglia, prezzo...)
     e cosa è un gusto (lo stile, le parole libere)
  2. cercare: i vincoli diventano FILTRI, i gusti diventano VETTORI
  3. se non esce abbastanza, allargare i vincoli meno importanti,
     e dirlo al cliente
"""

import argparse
import re
import sys

from qdrant_client import models

from catalogo import FAMIGLIE_COLORE, GENERI, SINONIMI_STILE, TAGLIE, VITE
from indicizza import COLLEZIONE, client
from vettori import Embedder, normalizza, vettore_parole, vettore_stile

MARCHE = ["Rivetto", "Cimosa", "Tela Grossa", "Indaco Lab", "Cucitura Doppia"]
# In un negozio vero le marche le leggete da /wp-json/wc/v3/products/brands
# all'avvio, non le scrivete a mano.


# ---------------------------------------------------------------------------
# 1. CAPIRE LA RICHIESTA
# ---------------------------------------------------------------------------
def trova(testo, dizionario):
    """
    Cerca il primo sinonimo, dai più lunghi ai più corti.
    Restituisce la chiave e il testo SENZA il pezzo trovato.
    """
    coppie = sorted(((normalizza(s), k) for k, sin in dizionario.items() for s in sin),
                    key=lambda x: -len(x[0]))
    for s, k in coppie:
        # \b: "chiaro" non deve scattare dentro "chiarore",
        # e "wide" non deve scattare dentro "widescreen".
        m = re.search(rf"\b{re.escape(s)}\b", testo)
        if m:
            return k, testo[:m.start()] + " " + testo[m.end():]
    return None, testo


def capisci(richiesta):
    """
    Divide la richiesta in vincoli (diventano filtri) e resto (diventa ricerca).

    Ogni pezzo riconosciuto viene TOLTO dal testo. Perché?
    Se in "jeans larghi neri" lascio "neri" nel testo da cercare, la ricerca
    per parole premia i jeans che nel nome commerciale hanno scritto "Nero"
    e penalizza il "Black used", che è nero uguale. Il colore l'ho già
    messo nel filtro: nel testo farebbe solo danni.
    """
    t = normalizza(richiesta)
    r = {}

    # Prima i numeri, perché "8 anni" e "taglia 32" non devono finire
    # nelle mani del dizionario dei generi o degli stili.
    m = re.search(r"(?:sotto|max|massimo|fino a|meno di|entro)\s*(?:i\s*)?(\d+)\s*(?:euro|eur|€)?", t)
    r["prezzo_max"] = float(m.group(1)) if m else None
    if m:
        t = t.replace(m.group(0), " ")

    r["taglia"] = None
    m = re.search(r"\b(\d{1,2})\s*anni\b", t)
    if m:
        r["taglia"] = f"{m.group(1)}A"
    else:
        m = re.search(r"\b(?:taglia|tg|w)\s*(\d{2})\b", t)
        if m:
            r["taglia"] = f"W{m.group(1)}"
    if m:
        t = t.replace(m.group(0), " ")

    r["genere"], t = trova(t, GENERI)
    if r["taglia"] and r["taglia"].endswith("A"):
        r["genere"] = r["genere"] or "bambino"   # chi dice "8 anni" cerca per un bambino
    r["vita"], t = trova(t, VITE)
    r["colore"], t = trova(t, FAMIGLIE_COLORE)
    r["stile"], t = trova(t, SINONIMI_STILE)
    r["marca"], t = trova(t, {m: [m] for m in MARCHE})

    # Quello che resta ("con strappi", "cotone organico", "per l'estate")
    # è il gusto in parole libere: va alla ricerca per testo.
    r["testo"] = re.sub(r"\s+", " ", t).strip()
    return r


# ---------------------------------------------------------------------------
# 2. FILTRI E VETTORI
# ---------------------------------------------------------------------------
# I vincoli, dal più sacro al più negoziabile.
# Genere, taglia e prezzo non si toccano mai: un jeans che non ti entra,
# o che non puoi permetterti, non è un "risultato simile", è un risultato sbagliato.
# Colore, vita e marca invece si possono allargare, ma lo diciamo.
ALLARGABILI = ["colore", "vita", "marca"]

# Quanto pesa ogni lista nella fusione. Vedi in fondo a cerca().
PESI = {"stile": 2.0, "parole": 1.0, "testo": 1.0}


def filtro(r, tolti=()):
    must = []
    if r["genere"]:
        must.append(models.FieldCondition(key="genere", match=models.MatchValue(value=r["genere"])))
    if r["taglia"]:
        # taglie_disponibili è una lista: MatchValue su una lista
        # vuol dire "la lista contiene questo valore". Comodissimo.
        must.append(models.FieldCondition(key="taglie_disponibili", match=models.MatchValue(value=r["taglia"])))
    else:
        must.append(models.FieldCondition(key="disponibile", match=models.MatchValue(value=True)))
    if r["prezzo_max"]:
        must.append(models.FieldCondition(key="prezzo", range=models.Range(lte=r["prezzo_max"])))
    for campo, chiave in [("colore", "famiglia_colore"), ("vita", "vita"), ("marca", "marca")]:
        if r[campo] and campo not in tolti:
            must.append(models.FieldCondition(key=chiave, match=models.MatchValue(value=r[campo])))
    return models.Filter(must=must)


def cerca(qc, r, embedder=None, limite=8, tolti=()):
    f = filtro(r, tolti)
    # Prendo più candidati di quelli che mostro: la fusione funziona meglio
    # se ogni lista ha un po' di profondità da cui pescare.
    prof = limite * 4
    liste = []

    if r["stile"]:
        # Lo stile NON è un filtro: è un vettore. Chi chiede "a zampa" vede
        # prima i flare, ma se i flare nella sua taglia sono finiti vede
        # i bootcut e i wide leg, che sono i parenti più stretti.
        # Un filtro "stile = flare" gli avrebbe risposto "niente".
        liste.append(models.Prefetch(query=vettore_stile(r["stile"]), using="stile", filter=f, limit=prof))

    sp = vettore_parole(r["testo"]) if r["testo"] else None
    if sp:
        liste.append(models.Prefetch(query=models.SparseVector(indices=sp[0], values=sp[1]),
                                     using="parole", filter=f, limit=prof))
    if embedder and sp:
        # Stesso controllo del vettore parole: se nel resto non c'è niente
        # di sensato ("jeans a da"), il modello inventerebbe una direzione a caso.
        liste.append(models.Prefetch(query=embedder([r["testo"]])[0], using="testo", filter=f, limit=prof))

    if not liste:
        # Nessun gusto espresso, solo vincoli: "jeans da uomo W32".
        # Allora niente classifica, solo i prodotti che rispettano i filtri.
        return qc.scroll(COLLEZIONE, scroll_filter=f, limit=limite)[0]

    if len(liste) == 1:
        p = liste[0]
        return qc.query_points(COLLEZIONE, query=p.query, using=p.using, query_filter=f, limit=limite).points

    # Fusione RRF (Reciprocal Rank Fusion): ogni lista vota con la posizione,
    # non con il punteggio. Serve perché i punteggi non si possono sommare:
    # una distanza euclidea, un BM25 e un coseno sono come metri, euro e gradi.
    # Le posizioni invece sono confrontabili sempre: primo è primo.
    #
    # I pesi (da Qdrant 1.17): lo stile vale il doppio. Se uno chiede
    # "comodi, denim pesante", il jeans comodo che non dice "pesante"
    # deve stare davanti allo skinny pesante. Il 2 l'ho scelto a occhio
    # su questo catalogo: sul vostro va rifatto guardando i risultati.
    pesi = [PESI[p.using] for p in liste]
    return qc.query_points(COLLEZIONE, prefetch=liste,
                           query=models.RrfQuery(rrf=models.Rrf(weights=pesi)),
                           query_filter=f, limit=limite).points


def cerca_da_commesso(qc, r, embedder=None, limite=8, minimo=3):
    """
    Se il risultato non basta, allargo un vincolo alla volta, nell'ordine
    di ALLARGABILI, e me lo segno per dirlo al cliente.

    "Non basta" vuol dire: meno di `minimo` risultati, oppure, se il cliente
    ha chiesto uno stile, nessun jeans di QUELLO stile. I parenti (il bootcut
    per chi chiede il flare) vanno bene come contorno, non come piatto unico.
    Se chiedi a zampa e vita alta, e a vita alta a zampa nella tua taglia
    non c'è, ti propongo prima uno a zampa a vita media, non uno dritto.
    È una scelta mia: si può fare al contrario, ed è giusto discuterne.
    """
    def basta(ris):
        if len(ris) < minimo:
            return False
        return not r["stile"] or any(x.payload["stile"] == r["stile"] for x in ris)

    tolti = []
    ris = cerca(qc, r, embedder, limite)
    for campo in ALLARGABILI:
        if basta(ris):
            break
        if r[campo]:
            tolti.append(campo)
            ris = cerca(qc, r, embedder, limite, tolti)
    return ris, tolti


def simili(qc, id_punto, taglia=None, limite=6):
    """
    "Altri modelli come questo", per la scheda prodotto.

    Uso l'id del punto come query: Qdrant prende il vettore di stile
    che ha già, non devo rileggerlo e rimandarglielo.
    Stesso genere, stessa taglia se c'è, ma NON lo stesso prodotto
    (lo stesso jeans in un altro colore non è un consiglio, è una variante).
    """
    p = qc.retrieve(COLLEZIONE, [id_punto], with_payload=True)[0].payload
    must = [models.FieldCondition(key="genere", match=models.MatchValue(value=p["genere"]))]
    if taglia:
        must.append(models.FieldCondition(key="taglie_disponibili", match=models.MatchValue(value=taglia)))
    f = models.Filter(must=must, must_not=[
        models.FieldCondition(key="product_id", match=models.MatchValue(value=p["product_id"]))])
    return p, qc.query_points(COLLEZIONE, query=id_punto, using="stile", query_filter=f, limit=limite).points


# ---------------------------------------------------------------------------
def stampa(punti):
    for x in punti:
        p = x.payload
        taglie = ",".join(p["taglie_disponibili"])
        score = f"{x.score:.3f}" if getattr(x, "score", None) is not None else "  -  "
        print(f"  {score}  {p['nome']:<38} {p['colore']:<22} {p['vita']:<9} {p['prezzo']:>5.0f}€  [{taglie}]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("richiesta", nargs="?")
    ap.add_argument("--simili")
    ap.add_argument("--taglia")
    a = ap.parse_args()

    qc = client()
    if a.simili:
        p, ris = simili(qc, a.simili, a.taglia)
        print(f"Simili a: {p['nome']} ({p['stile']})")
        stampa(ris)
        return

    # Il vettore testo lo uso solo se la collezione ce l'ha.
    con_testo = "testo" in (qc.get_collection(COLLEZIONE).config.params.vectors or {})
    embedder = Embedder() if con_testo else None

    r = capisci(a.richiesta)
    capito = {k: v for k, v in r.items() if v}
    print(f"Ho capito: {capito}")
    ris, tolti = cerca_da_commesso(qc, r, embedder)
    if tolti:
        print(f"Non ho trovato abbastanza, ho lasciato perdere: {', '.join(tolti)}")
    if not ris:
        print("Niente da fare, nemmeno allargando.")
        sys.exit(1)
    stampa(ris)


if __name__ == "__main__":
    main()
