"""
Il vocabolario del negozio: stili, vite, colori, generi e taglie.

Sta tutto qui, in un posto solo, perché lo usano tre pezzi diversi:
il generatore del catalogo finto, l'indicizzazione e il parser delle ricerche.
Se "a zampa" vuol dire flare per il parser ma non per l'indicizzazione,
la ricerca sbaglia in silenzio. Un dizionario solo, nessuna discussione.
"""

# ---------------------------------------------------------------------------
# GLI STILI E IL LORO "VETTORE FATTO A MANO"
# ---------------------------------------------------------------------------
# Ogni stile è un punto in uno spazio a tre dimensioni che ho scelto io:
#
#   coscia  -> quanto è largo sopra:   0 = aderente,   1 = larghissimo
#   fondo   -> com'è la caviglia:      0 = stretto,  0.5 = dritto,  1 = molto svasato
#   tasche  -> tasconi laterali:       0 = no,         1 = sì (cargo)
#
# Perché tre numeri e non un embedding? Perché lo stile di un jeans
# è geometria, non linguaggio. Un modello sa che "flare" e "bootcut" sono
# parole vicine solo se le ha viste vicine nei testi. Io so che sono vicini
# perché tutti e due si allargano dal ginocchio in giù. E lo so spiegare.
#
# I valori sono una mia stima a occhio guardando i modelli: non è
# una norma del settore. Se il vostro bootcut è più svasato, cambiate il numero.
STILI = {
    #  slug         coscia fondo tasche
    "skinny":     ((0.00, 0.00, 0.0), ["skinny", "sigaretta", "aderente", "aderenti", "attillato", "attillati", "super slim"]),
    "slim":       ((0.20, 0.25, 0.0), ["slim", "affusolato", "affusolati", "tapered"]),
    "straight":   ((0.40, 0.50, 0.0), ["straight", "dritto", "dritti", "regular", "classico", "classici"]),
    "relaxed":    ((0.60, 0.55, 0.0), ["relaxed", "comodo", "comodi", "boyfriend", "morbido", "morbidi"]),
    "baggy":      ((0.90, 0.60, 0.0), ["baggy", "larghi", "largo", "oversize", "skater", "anni 90"]),
    "bootcut":    ((0.30, 0.70, 0.0), ["bootcut", "boot cut", "stivale", "stivaletto"]),
    "flare":      ((0.30, 0.90, 0.0), ["flare", "zampa", "zampa d'elefante", "svasato", "svasati", "anni 70"]),
    "wide_leg":   ((0.70, 0.85, 0.0), ["wide leg", "wide", "gamba larga", "ampio", "ampi"]),
    "palazzo":    ((0.95, 1.00, 0.0), ["palazzo", "pantalone palazzo", "fluido", "fluidi"]),
    "cargo":      ((0.70, 0.55, 1.0), ["cargo", "tasconi", "tasche laterali", "utility", "workwear"]),
}

# Comodi da avere a parte: il vettore per slug, e i sinonimi per slug.
VETTORE_STILE = {slug: list(v) for slug, (v, _) in STILI.items()}
SINONIMI_STILE = {slug: sin for slug, (_, sin) in STILI.items()}

# ---------------------------------------------------------------------------
# ALTEZZA IN VITA
# ---------------------------------------------------------------------------
# I termini nel negozio sono in inglese (High-Rise, Mid-Rise, Low-Rise),
# le persone però scrivono "vita alta". Il parser traduce, il payload no:
# nel payload resta il valore del negozio, così il filtro e la scheda
# prodotto parlano la stessa lingua.
VITE = {
    "High-Rise": ["vita alta", "high rise", "high-rise", "a vita alta"],
    "Mid-Rise":  ["vita media", "mid rise", "mid-rise", "vita normale"],
    "Low-Rise":  ["vita bassa", "low rise", "low-rise", "a vita bassa"],
}

# ---------------------------------------------------------------------------
# COLORI
# ---------------------------------------------------------------------------
# Nel negozio il colore è un testo libero ("Blu chiaro stone wash",
# "Indaco slavato"...). Per filtrare serve una FAMIGLIA, cioè un insieme
# piccolo e chiuso. La famiglia va nel payload con un indice,
# il nome commerciale va nel testo da cercare.
FAMIGLIE_COLORE = {
    "blu_chiaro": ["blu chiaro", "azzurro", "celeste", "chiaro", "chiari", "light", "bleach", "slavato"],
    "blu_medio":  ["blu medio", "medio", "stone wash", "stonewash"],
    "blu_scuro":  ["blu scuro", "scuro", "scuri", "indaco", "raw", "rinse", "dark"],
    "nero":       ["nero", "neri", "black"],
    "grigio":     ["grigio", "grigi", "grey", "antracite"],
    "bianco":     ["bianco", "bianchi", "panna", "ecru", "white"],
}

# ---------------------------------------------------------------------------
# GENERI E TAGLIE
# ---------------------------------------------------------------------------
# Nel negozio il genere è la categoria WooCommerce (Uomo, Donna, Bambino).
# Il genere è un filtro DURO: un bambino non entra in un jeans da uomo,
# per quanto "semanticamente simile" possa essere.
GENERI = {
    "uomo":    ["uomo", "uomini", "maschile", "da uomo"],
    "donna":   ["donna", "donne", "femminile", "da donna", "ragazza"],
    "bambino": ["bambino", "bambina", "bambini", "bimbo", "bimba", "kids", "ragazzino", "ragazzina"],
}

# Le taglie le normalizzo in una forma sola: "W32" per gli adulti
# (la vita in pollici, come sull'etichetta) e "8A" per i bambini (gli anni).
# La lunghezza (L30, L32, L34) la lascio fuori dalla POC:
# in un negozio vero è un secondo attributo di variazione, e si tratta
# esattamente come la taglia.
TAGLIE = {
    "uomo":    [f"W{n}" for n in range(28, 39, 2)],          # W28 ... W38
    "donna":   [f"W{n}" for n in range(24, 33)],             # W24 ... W32
    "bambino": [f"{n}A" for n in range(4, 15, 2)],           # 4A ... 14A
}

# Quali stili vende il negozio per ogni genere. Serve solo al catalogo finto.
STILI_PER_GENERE = {
    "uomo":    ["skinny", "slim", "straight", "relaxed", "baggy", "bootcut", "cargo"],
    "donna":   list(STILI.keys()),
    "bambino": ["skinny", "slim", "straight", "relaxed", "baggy", "cargo"],
}
