document.querySelectorAll('.stelline-form').forEach((form) => {
  form.addEventListener('submit', async (evento) => {
    evento.preventDefault();
    const esito = form.querySelector('.stelline-esito');
    const bottone = form.querySelector('button');

    // Bottone spento durante l'invio: evita il doppio clic. È cortesia, non
    // sicurezza: il controllo "una recensione a testa" lo fa il server.
    bottone.disabled = true;
    esito.textContent = 'Invio in corso…';

    try {
      // getAttribute, e non form.action: il form ha un campo che si chiama
      // "action" e form.action restituirebbe quello.
      const risposta = await fetch(form.getAttribute('action'), {
        method: 'POST', // mai GET: i parametri finirebbero nei log del server
        body: new FormData(form),
        credentials: 'same-origin', // il cookie va solo al nostro dominio
      });
      const json = await risposta.json();

      // textContent e non innerHTML: qualunque cosa risponda il server resta
      // testo e non diventa mai codice eseguito nella pagina.
      esito.textContent = json.data?.messaggio ?? 'Qualcosa è andato storto.';
      if (json.success) {
        form.querySelectorAll('fieldset, textarea').forEach((c) => { c.disabled = true; });
        return; // il bottone resta spento
      }
    } catch {
      // Ci si arriva anche se la sessione è scaduta: WordPress risponde "0".
      esito.textContent = 'Il server non risponde, riprovate tra poco.';
    }
    bottone.disabled = false;
  });
});
