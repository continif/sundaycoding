# Ricerca jeans con Qdrant: POC per WooCommerce

Proof of concept della puntata di Sunday Coding del 20 dicembre 2026.
**Usatela per fare test e capire come funziona, non per metterla in produzione.**

## Cosa fa

Un cliente scrive *"jeans a zampa da donna vita alta taglia 27 sotto 90 euro"*.
La POC:

1. divide la richiesta in **vincoli** (genere, taglia, prezzo, vita, colore, marca) e **gusti** (stile, parole libere);
2. i vincoli diventano **filtri** sul payload, i gusti diventano **vettori**;
3. se non trova abbastanza, allarga un vincolo alla volta (colore, poi vita, poi marca) e lo dice.
   Genere, taglia e prezzo non si allargano mai.

## I file

| File | Cosa fa |
|---|---|
| `catalogo.py` | il vocabolario: stili con il loro vettore a 3 numeri, vite, colori, generi, taglie |
| `genera_catalogo_finto.py` | crea `dati/woo_finto.json`, con la stessa forma della REST API wc/v3 |
| `woo.py` | legge da WooCommerce (o dal file) e trasforma in schede: un punto per prodotto × colore |
| `vettori.py` | i tre vettori: `stile` (a mano), `parole` (sparso, IDF di Qdrant), `testo` (denso, facoltativo) |
| `indicizza.py` | crea la collezione, gli indici sul payload, carica; `aggiorna_disponibilita()` per il magazzino |
| `cerca.py` | parser della richiesta, ricerca con fusione RRF pesata, "commesso" che allarga, "simili a questo" |

## Come si prova

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python genera_catalogo_finto.py
python indicizza.py --senza-modello        # senza modello: niente download
python indicizza.py                        # con il modello (~220 MB la prima volta)

python cerca.py "jeans a zampa da donna vita alta taglia 27 sotto 90 euro"
python cerca.py "jeans larghi neri da uomo W32"
python cerca.py "jeans per bimbo 8 anni con tasconi"
python cerca.py --simili <id_di_un_punto> --taglia W27
```

Senza `QDRANT_URL` Qdrant gira **embedded** dentro Python e salva in `./qdrant_locale`.
Va benissimo per giocare, ma ignora gli indici sul payload.
Per provare il comportamento vero serve il server (versione 1.17 o successiva, per i pesi nella fusione RRF):

```bash
docker run -p 6333:6333 -v "$(pwd)/qdrant_storage:/qdrant/storage" qdrant/qdrant
export QDRANT_URL=http://localhost:6333
```

## Collegarla a un negozio vero

In WooCommerce > Impostazioni > Avanzate > REST API create una chiave **in sola lettura**.

```bash
export WOO_URL=https://il-vostro-negozio.it WOO_CK=ck_... WOO_CS=cs_...
python indicizza.py --woocommerce
```

La POC si aspetta:

- il genere come **categoria** (`uomo`, `donna`, `bambino`);
- la marca nel campo `brands` (i marchi sono nel core di WooCommerce dalla 9.6);
- gli attributi `Stile` e `Altezza in vita` sul prodotto, `Colore` e `Taglia` come attributi di variazione.

Se il vostro negozio li chiama in un altro modo, si cambia `woo.py`, non il resto.

Per tenere aggiornato il magazzino: un webhook WooCommerce su `product.updated` che chiama
`aggiorna_disponibilita()`. Cambia solo il payload, i vettori restano dove sono.
Ogni tanto (di notte) un `indicizza.py` completo rimette tutto in ordine.
