# Stelline Recensioni

Plugin WordPress didattico di [Sunday Coding](https://sundaycoding.substack.com): stelline da 1 a 5 e commento per recensire un articolo.

**Serve per studiare e fare prove su una copia del sito. Non usatelo in produzione.**

Richiede PHP 8.0 e WordPress 6.4.

## Cosa c'è dentro

- `includes/vista.php`: quello che esce (media, form, stelline nei commenti) e gli escape.
- `includes/invio.php`: quello che entra, cioè la chiamata ad `admin-ajax.php`.
- `includes/esporta.php`: lo scarico in CSV per chi modera i commenti.
- `esempi/busta.php`: dati cifrati affidati al browser. Il plugin non lo carica.

## Come si prova

1. Copiate la cartella in `wp-content/plugins/` e attivate il plugin.
2. Entrate con un utente sottoscrittore e recensite un articolo con i commenti aperti.
3. In bacheca, Commenti > Recensioni scarica il CSV.

## Limiti

- Recensiscono solo gli utenti registrati, una volta per articolo.
- Due richieste partite nello stesso istante possono passare entrambe: il controllo sul doppio voto non usa un lock.
- `sanitize_textarea_field()` toglie i caratteri codificati: "20%della" diventa "20lla".
- Disinstallando il plugin i commenti restano, e restano anche i voti nei meta.
- Con una cache di pagina il nonce può arrivare già scaduto: escludete dalla cache le pagine degli utenti collegati.
