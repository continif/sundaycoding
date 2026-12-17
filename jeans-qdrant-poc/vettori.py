"""
I tre vettori di ogni scheda.

  stile   -> 3 numeri scritti a mano (catalogo.py). Distanza euclidea.
  parole  -> vettore sparso fatto in casa: radici delle parole -> impronta a 32 bit.
             L'IDF lo calcola Qdrant (Modifier.IDF).
  testo   -> embedding denso da un modello piccolo, multilingue, su CPU.
             FACOLTATIVO: senza modello la POC funziona lo stesso.
"""

import hashlib
import math
import re
import unicodedata
from collections import Counter

import snowballstemmer

from catalogo import VETTORE_STILE

# ---------------------------------------------------------------------------
# STILE
# ---------------------------------------------------------------------------
def vettore_stile(stile):
    # Nessun calcolo: lo stile è già un punto nello spazio, l'ho deciso io.
    return VETTORE_STILE.get(stile)


# ---------------------------------------------------------------------------
# PAROLE (sparso)
# ---------------------------------------------------------------------------
_stemmer = snowballstemmer.stemmer("italian")

# Poche stopword, scelte a mano. "jeans" è dentro di proposito:
# in un negozio di soli jeans la parola "jeans" c'è in ogni scheda,
# quindi non distingue niente. L'IDF la schiaccerebbe comunque,
# ma perché farle occupare spazio?
STOPWORD = set("""
il lo la i gli le un uno una di a da in con su per tra fra e o ma che non
del dello della dei degli delle al allo alla ai agli alle dal dalla dai
nel nella nei sul sulla sui col coi è sono mi ti si ci vi più meno molto
jeans jean denim paio voglio cerco vorrei
""".split())


def normalizza(t):
    # Minuscole e via gli accenti: "perché" e "perche" sono la stessa parola
    # per chi scrive dal telefono di corsa.
    t = unicodedata.normalize("NFKD", t.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def radici(testo):
    parole = re.findall(r"[a-z0-9]+", normalizza(testo))
    return [_stemmer.stemWord(p) for p in parole if p not in STOPWORD and len(p) > 1]


def impronta(radice):
    # La stessa idea della puntata delle correlate: la radice diventa
    # un numero a 32 bit da sola, senza un dizionario da mantenere.
    # Con qualche migliaio di radici in un catalogo di jeans,
    # le collisioni sono un problema teorico.
    return int.from_bytes(hashlib.blake2b(radice.encode(), digest_size=4).digest(), "big")


def vettore_parole(testo):
    conteggi = Counter(impronta(r) for r in radici(testo))
    if not conteggi:
        return None
    # Peso = 1 + log del conteggio, invece del conteggio nudo:
    # una parola ripetuta tre volte nella descrizione non deve valere
    # tre volte tanto. La rarità (IDF) la aggiunge Qdrant in ricerca.
    indici = list(conteggi)
    valori = [1.0 + math.log(c) for c in conteggi.values()]
    return indici, valori


# ---------------------------------------------------------------------------
# TESTO (denso, facoltativo)
# ---------------------------------------------------------------------------
MODELLO = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DIM_MODELLO = 384


class Embedder:
    """
    Carica il modello solo se serve, e una volta sola.

    Perché questo modello: è multilingue (le ricerche sono in italiano,
    metà dei nomi degli stili è in inglese), pesa circa 220 MB,
    gira su CPU con fastembed (ONNX, niente PyTorch) e fa vettori da 384:
    quattro volte più piccoli dei 1536 dei modelli a pagamento.
    Su un catalogo di qualche migliaio di jeans è più che sufficiente.
    """

    def __init__(self):
        from fastembed import TextEmbedding  # import qui: senza modello non serve installarlo
        self.m = TextEmbedding(MODELLO)

    def __call__(self, testi):
        return [v.tolist() for v in self.m.embed(testi, batch_size=64)]
