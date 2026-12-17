"""
Crea la collezione e ci carica il catalogo.

Uso:
  python indicizza.py                      # catalogo finto, Qdrant embedded in ./qdrant_locale
  python indicizza.py --senza-modello      # niente vettore denso (niente download del modello)
  python indicizza.py --woocommerce        # negozio vero (WOO_URL, WOO_CK, WOO_CS)
  QDRANT_URL=http://localhost:6333 python indicizza.py   # Qdrant server (Docker)

Come nelle correlate: WooCommerce è il quaderno, Qdrant è la lavagnetta.
Questa collezione si può buttare e rifare in qualsiasi momento.
"""

import argparse
import os

from qdrant_client import QdrantClient, models

import woo
from vettori import DIM_MODELLO, Embedder, vettore_parole, vettore_stile

COLLEZIONE = "jeans"


def client():
    # Senza QDRANT_URL uso la modalità embedded: Qdrant gira dentro Python
    # e salva su una cartella. Per una POC è perfetta, niente Docker.
    # Per il negozio vero serve il server: la modalità embedded non ha
    # gli indici sul payload (li accetta e li ignora) e non regge
    # più processi che leggono insieme.
    url = os.environ.get("QDRANT_URL")
    return QdrantClient(url=url) if url else QdrantClient(path="qdrant_locale")


def crea_collezione(qc, con_modello):
    vettori = {
        # Distanza EUCLIDEA, non coseno. Il coseno guarda la direzione e
        # ignora la lunghezza: per lui (0.3, 0.3) e (0.9, 0.9) sono uguali,
        # mentre per noi sono un jeans quasi aderente e uno larghissimo.
        # E lo skinny, che è (0, 0, 0), per il coseno non ha proprio direzione.
        "stile": models.VectorParams(size=3, distance=models.Distance.EUCLID),
    }
    if con_modello:
        vettori["testo"] = models.VectorParams(size=DIM_MODELLO, distance=models.Distance.COSINE)

    if qc.collection_exists(COLLEZIONE):
        qc.delete_collection(COLLEZIONE)
    # create_collection e non recreate_collection: la seconda nelle
    # versioni recenti del client è deprecata.
    qc.create_collection(
        COLLEZIONE,
        vectors_config=vettori,
        sparse_vectors_config={
            # Modifier.IDF: la rarità delle parole la calcola Qdrant
            # su tutta la collezione. Nelle correlate non mi bastava
            # (mi serviva quella della settimana), qui sì: il catalogo
            # di un negozio di jeans non ha il Festival di Sanremo.
            "parole": models.SparseVectorParams(modifier=models.Modifier.IDF),
        },
    )

    # Gli indici sul payload. Senza indice Qdrant il filtro lo fa lo stesso,
    # ma deve aprire ogni punto per leggerlo. Con l'indice sa già dove guardare,
    # e soprattutto riesce a filtrare DURANTE la ricerca nel grafo HNSW,
    # invece di trovare i vicini e poi buttarne via metà.
    for campo, tipo in [
        ("genere", models.PayloadSchemaType.KEYWORD),
        ("marca", models.PayloadSchemaType.KEYWORD),
        ("stile", models.PayloadSchemaType.KEYWORD),
        ("vita", models.PayloadSchemaType.KEYWORD),
        ("famiglia_colore", models.PayloadSchemaType.KEYWORD),
        ("taglie_disponibili", models.PayloadSchemaType.KEYWORD),  # lista: l'indice keyword le gestisce
        ("disponibile", models.PayloadSchemaType.BOOL),
        ("prezzo", models.PayloadSchemaType.FLOAT),
        ("product_id", models.PayloadSchemaType.INTEGER),
    ]:
        qc.create_payload_index(COLLEZIONE, campo, field_schema=tipo)


def punti(schede, embedder):
    densi = embedder([s["testo"] for s in schede]) if embedder else [None] * len(schede)
    for s, d in zip(schede, densi):
        vec = {"stile": vettore_stile(s["payload"]["stile"])}
        sp = vettore_parole(s["testo"])
        if sp:
            vec["parole"] = models.SparseVector(indices=sp[0], values=sp[1])
        if d is not None:
            vec["testo"] = d
        yield models.PointStruct(id=s["id"], vector=vec, payload=s["payload"])


def aggiorna_disponibilita(qc, prodotto, variazioni):
    """
    Per il webhook "product.updated" (o "product.variation.updated") di WooCommerce.

    Quando cambia il magazzino non ricalcolo nessun vettore:
    la descrizione è la stessa, il significato è lo stesso.
    Cambio solo il payload. È la differenza tra ristampare il catalogo
    e attaccare il bollino "esaurito" sulla vetrina.
    """
    for s in woo.schede_da_prodotto(prodotto, variazioni):
        qc.set_payload(
            COLLEZIONE,
            payload={k: s["payload"][k] for k in ("taglie_disponibili", "disponibile", "prezzo")},
            points=[s["id"]],
        )


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--senza-modello", action="store_true")
    ap.add_argument("--woocommerce", action="store_true")
    a = ap.parse_args()

    sorgente = woo.leggi_da_woocommerce() if a.woocommerce else woo.leggi_da_file()
    schede = [s for p, v in sorgente for s in woo.schede_da_prodotto(p, v)]

    embedder = None if a.senza_modello else Embedder()
    qc = client()
    crea_collezione(qc, con_modello=embedder is not None)

    # A blocchi di 128: abbastanza grandi da non fare mille chiamate,
    # abbastanza piccoli da non tenere in RAM tutti i vettori densi insieme.
    for i in range(0, len(schede), 128):
        qc.upsert(COLLEZIONE, points=list(punti(schede[i:i + 128], embedder)))

    print(f"{qc.count(COLLEZIONE).count} schede in '{COLLEZIONE}'"
          f"{'' if embedder else ' (senza vettore testo)'}")


if __name__ == "__main__":
    main()
