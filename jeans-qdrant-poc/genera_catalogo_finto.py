"""
Genera un catalogo finto di jeans, con la STESSA FORMA delle risposte
della REST API di WooCommerce (wc/v3): prodotti variabili, attributi,
variazioni con taglia, colore, prezzo e magazzino.

Perché la stessa forma? Perché così il resto della POC non sa se
i dati arrivano dal negozio vero o da questo file. Quando collegate
il negozio vero cambia solo la sorgente, non il codice che trasforma.

Uso:  python genera_catalogo_finto.py  ->  dati/woo_finto.json
"""

import json
import random
from pathlib import Path

from catalogo import STILI_PER_GENERE, TAGLIE

# Seme fisso: il catalogo esce uguale a ogni giro. Se una ricerca
# cambia risultato, voglio che sia perché ho cambiato il codice,
# non perché è cambiato il catalogo.
random.seed(1998)

MARCHE = ["Rivetto", "Cimosa", "Tela Grossa", "Indaco Lab", "Cucitura Doppia"]

# Nomi commerciali dei colori: testo libero, come nei negozi veri.
COLORI = {
    "blu_chiaro": ["Blu chiaro bleach", "Azzurro slavato", "Light blue"],
    "blu_medio":  ["Blu medio stone wash", "Stonewash classico"],
    "blu_scuro":  ["Indaco raw", "Blu scuro rinse", "Dark indigo"],
    "nero":       ["Nero", "Black used"],
    "grigio":     ["Grigio antracite", "Grey wash"],
    "bianco":     ["Bianco panna", "Ecru"],
}

NOMI_STILE = {
    "skinny": "Skinny", "slim": "Slim", "straight": "Straight", "relaxed": "Relaxed",
    "baggy": "Baggy", "bootcut": "Bootcut", "flare": "Flare", "wide_leg": "Wide Leg",
    "palazzo": "Palazzo", "cargo": "Cargo",
}

# Descrizioni scritte come le scrive un negozio: con i sinonimi che la
# gente usa davvero. Sono loro che danno da mangiare alla ricerca per parole.
DESCRIZIONI_STILE = {
    "skinny":   "Taglio a sigaretta, aderente dalla vita alla caviglia. Denim elasticizzato che segue il movimento.",
    "slim":     "Linea affusolata, asciutta ma non attillata. Il jeans da tutti i giorni per chi non ama il largo.",
    "straight": "Gamba dritta, il taglio classico che non passa mai di moda. Sta bene con tutto.",
    "relaxed":  "Vestibilità comoda e morbida, stile boyfriend. Ampio sui fianchi, si stringe appena sul fondo.",
    "baggy":    "Largo e oversize, ispirazione anni 90 e skater. Cavallo basso e tanto spazio per muoversi.",
    "bootcut":  "Aderente sulla coscia, si apre appena dal ginocchio per stare sopra lo stivaletto.",
    "flare":    "Svasato a zampa d'elefante, ispirazione anni 70. Allunga la figura, meglio con il tacco.",
    "wide_leg": "Gamba larga dal fianco all'orlo, linea ampia e pulita. Elegante anche in ufficio.",
    "palazzo":  "Pantalone palazzo in denim fluido, larghissimo e leggero. Cade dritto e si muove con te.",
    "cargo":    "Taglio cargo con tasconi laterali, stile utility e workwear. Robusto, comodo, pieno di tasche.",
}

DETTAGLI = [
    "Cotone organico.", "Con strappi sulle ginocchia.", "Orlo grezzo sfrangiato.",
    "Denim pesante 14 once, perfetto per l'inverno.", "Denim leggero, ideale per l'estate.",
    "Bottoni in metallo a vista.", "Lavaggio a basso consumo d'acqua.", "Elasticizzato, non si sforma.",
]

VITE_PER_STILE = {
    # Non tutte le vite stanno bene con tutti gli stili: un palazzo a vita bassa
    # non lo vende nessuno. Pesi a occhio, servono solo a fare un catalogo credibile.
    "default": ["High-Rise", "Mid-Rise", "Mid-Rise", "Low-Rise"],
    "palazzo": ["High-Rise"],
    "wide_leg": ["High-Rise", "High-Rise", "Mid-Rise"],
    "flare": ["High-Rise", "Mid-Rise", "Low-Rise"],
}

CATEGORIE = {"uomo": 15, "donna": 16, "bambino": 17}


def prodotto_finto(pid, genere, stile):
    marca = random.choice(MARCHE)
    vita = random.choice(VITE_PER_STILE.get(stile, VITE_PER_STILE["default"]))
    if genere == "bambino":
        vita = "Mid-Rise"  # nei jeans da bambino l'altezza in vita è quasi sempre una sola

    famiglie = random.sample(list(COLORI), k=random.randint(1, 3))
    colori = [random.choice(COLORI[f]) for f in famiglie]
    prezzo_base = {"uomo": 69, "donna": 74, "bambino": 34}[genere] + random.choice([-10, 0, 10, 20, 30])

    nome = f"Jeans {NOMI_STILE[stile]} {genere.capitalize()} {marca}"
    descrizione = (
        f"<p>{DESCRIZIONI_STILE[stile]}</p>"
        f"<p>{' '.join(random.sample(DETTAGLI, k=2))}</p>"
    )

    prodotto = {
        "id": pid,
        "name": nome,
        "slug": nome.lower().replace(" ", "-"),
        "permalink": f"https://negozio.example/prodotto/{pid}/",
        "type": "variable",
        "status": "publish",
        "description": descrizione,
        "short_description": f"<p>{NOMI_STILE[stile]}, {vita}.</p>",
        "categories": [{"id": CATEGORIE[genere], "name": genere.capitalize(), "slug": genere}],
        # Da WooCommerce 9.6 i marchi sono nel core: arrivano nel campo "brands".
        "brands": [{"id": MARCHE.index(marca) + 100, "name": marca, "slug": marca.lower().replace(" ", "-")}],
        "attributes": [
            {"id": 1, "name": "Stile", "variation": False, "options": [NOMI_STILE[stile]]},
            {"id": 2, "name": "Altezza in vita", "variation": False, "options": [vita]},
            {"id": 3, "name": "Colore", "variation": True, "options": colori},
            {"id": 4, "name": "Taglia", "variation": True, "options": TAGLIE[genere]},
        ],
        "images": [{"src": f"https://negozio.example/img/{pid}.jpg"}],
    }

    variazioni = []
    vid = pid * 1000
    for colore in colori:
        for taglia in TAGLIE[genere]:
            vid += 1
            # Un po' di taglie esaurite, come nella vita vera:
            # sono quelle che fanno arrabbiare i clienti, e la ricerca deve saperlo.
            qta = random.choice([0, 0, 1, 2, 3, 5, 8])
            variazioni.append({
                "id": vid,
                "price": str(prezzo_base),
                "stock_status": "instock" if qta > 0 else "outofstock",
                "stock_quantity": qta,
                "attributes": [
                    {"id": 3, "name": "Colore", "option": colore},
                    {"id": 4, "name": "Taglia", "option": taglia},
                ],
            })
    return prodotto, variazioni


def main():
    prodotti, variazioni = [], {}
    pid = 1000
    for genere, stili in STILI_PER_GENERE.items():
        for stile in stili:
            # Due-quattro modelli per stile: abbastanza per avere scelta,
            # pochi per poter controllare i risultati a occhio.
            for _ in range(random.randint(2, 4)):
                pid += 1
                p, v = prodotto_finto(pid, genere, stile)
                prodotti.append(p)
                variazioni[str(pid)] = v

    out = Path(__file__).parent / "dati" / "woo_finto.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps({"products": prodotti, "variations": variazioni}, ensure_ascii=False, indent=1))
    n_var = sum(len(v) for v in variazioni.values())
    print(f"{len(prodotti)} prodotti, {n_var} variazioni -> {out}")


if __name__ == "__main__":
    main()
