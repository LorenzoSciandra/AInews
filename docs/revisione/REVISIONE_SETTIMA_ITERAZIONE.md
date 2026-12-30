# Revisione della settima iterazione · 27 dicembre 2026

## Risultato sul codice ricevuto

Ho verificato la versione con impronta applicativa `48f6e387bcbe`. Le 15 prove della sesta iterazione, le 12 sulla risonanza, i 205 test standard e i 27 del browser passano. Le due serie di prove del revisore sono presenti anche nella suite permanente. Ruff, Django e la verifica delle migrazioni mancanti passano. I controlli delle affermazioni su 7 revisioni correnti e 12 comprese quelle superate hanno esaminato rispettivamente 22 e 37 affermazioni senza segnalazioni. Sono controlli strutturali del sostegno, non una verifica scientifica indipendente.

Ho ripristinato il backup del 26 dicembre alle 18:04:48 UTC in un database di prova, applicato le migrazioni e ricalcolato la risonanza senza rete all'istante del backup. Ho ripetuto la misura dopo il ricalcolo dei punteggi. Per entrambi i JSON della versione 7, l'unico campo diverso è il nome del database. Ho rimosso la copia di prova a verifica conclusa. Ho confrontato la versione 6 attraverso gli artefatti conservati, senza ricostruire una seconda installazione della versione 6.

| Dato | Riscontro |
|---|---|
| Ingressi | 1.174 documenti, 1.194 versioni, 39 osservazioni |
| Impronte versioni e segnali | `f79408b7c5d6` e `4f5bcd9df2b5` |
| Segnali per osservazione | 23 HN verificati, 4 invalidati e 12 GitHub |
| Copertura | 36 storie in regola, incluse le 12 sospese |
| Centralità | Un solo cambio di punteggio. Il concorso ISLP passa da 71,3 a 58,8 e dal secondo al sesto posto |
| Originali | Quattro proposte nelle storie 27, 74 e 78. Nessuna conferma automatica |
| Valutazione | Zero giudizi reali al controllo. Nessuna conclusione sull'efficacia dei pesi |
| Gemini/Cogentic | Revisione pubblicata 48 e bozza 84 rimaste separate |

## Correzioni aggiunte durante questa revisione

- **Valutazione alla cieca.** Il vecchio modulo mostrava il nome della fonte e il collegamento prima del giudizio. Ora entrambi sono nascosti fino al voto. Un titolo o un estratto possono comunque contenere nomi. La sessione conserva le righe presentate fino al cambio del giorno per evitare che un'acquisizione intermedia sposti il campione. Una nuova sessione può avere un campione diverso.
- **Precision@8.** Prima bastava una risposta positiva su una sola storia giudicata per leggere 1,0. La vecchia quota è disponibile in `quota_decisi`. Precision@8 è la media delle classifiche con otto verdetti definitivi, raggruppate per data, revisore e configurazione. Il rapporto include `classifiche_complete` e restituisce null senza classifiche valide. Ho aggiornato il test che prima equiparava 1/1 a Precision@8 e aggiunto un caso 5/8. Il campione dei documenti esclusi resta parziale.
- **Ordinamento.** Il confronto tra configurazioni passa il peso come argomento, evitando di alterare impostazioni condivise fra richieste. Ogni nuovo ricalcolo registra il contributo per piattaforma. Se la misura supera 24 ore tra due giri, si perde solo il bonus esterno scaduto. Ho provato il caso con un punto di eco ancora valido. Lo stato «ignorata» esclude anche dati scaduti e misure GitHub senza crescita.
- **Originali scientifici.** Un documento di contesto da solo non genera nuove proposte. La conferma richiede metadati recuperati. Il comando evita di riscrivere decisioni e note del curatore. La ricerca quotidiana integrata nello scheduler è locale per impostazione iniziale. Il primo giro ha rilevato tre proposte in due storie senza richieste aggiuntive, lasciando intatte le quattro proposte pregresse. Prima di considerare un vecchio collegamento, ricontrollare la sua presenza nella versione corrente del documento.
- **Interfaccia e contenuti.** Vedi [studio, fonti e piano di valutazione](../brand/STUDIO.md). La pagina di apertura mostra la settimana con un avviso solo se manca una storia nelle ultime 24 ore e il lettore non ha richiesto una finestra esplicita. Il filtro 24 ore conserva il comportamento precedente. La revisione pubblicata alimenta sia il sito sia i materiali per i canali esterni.

## Controlli finali

| Controllo | Esito |
|---|---:|
| Test standard | 213/213 |
| Test Chromium | 29/29 |
| Test di rete separati | 15/15 |
| Verifiche originali del revisore | 27/27 |
| Ruff, Django, migrazioni e lock delle dipendenze | Superati |

Ho provato prima pagina e articolo nelle cinque lingue a 320, 360, 390, 640, 768, 860, 1.024, 1.280 e 1.440 pixel. Ho verificato la spiegazione, i selettori, il testo ingrandito, il grafico delle frazioni, le risposte espandibili, le anteprime e, in italiano, la leggibilità senza JavaScript. Dopo la correzione della testata e dei selettori non ho riscontrato scorrimento orizzontale nelle combinazioni controllate. I test su Chromium emulano i formati del telefono. Servono ancora prove su Safari e Firefox e con tecnologie assistive reali.

Il test di rete copre 15 fonti e non le 20 del registro automatico. Al controllo di stato tutte e 20 risultavano raggiunte con successo nelle 24 ore precedenti. Il riavvio ha ripreso le acquisizioni ordinarie. L'assistente a pagamento e la pubblicazione automatica delle modifiche minori restano spenti. Docker non è installato qui. Non ho provato la nuova immagine, un ambiente da zero, servizi AI a pagamento o account social esterni.

## Indicazioni al prossimo sviluppatore

1. Ho protetto il ripristino su database di prova già esistenti. Per eliminarne e ricrearne uno serve ora `--sostituisci`. Ho provato la creazione, il rifiuto di una seconda creazione, il rifiuto di un file invalido prima della rimozione e la sostituzione esplicita solo su un database temporaneo. L'indice viene controllato con `pg_restore --list`, che non garantisce l'integrità di ogni dato. Il ripristino usa una transazione unica. Attenzione, omettere il nome del database continua a indicare quello principale.
2. Rendere persistente per giornata e configurazione l’elenco valutato se partecipano più revisori o cambiano sessione. Conservare anche l'identificativo immutabile della versione usata per ciascun abbinamento esterno. Il confronto odierno è riproducibile con il dump, mentre un link già cambiato può rendere ambiguo il giudizio retrospettivo.
3. Per i DOI già confermati prevedere una seconda attività che segnali rettifiche e revoche senza sostituire le note del curatore. Ricontrollare le proposte storiche quando sparisce la citazione.
4. Valutare i primi sette giorni di voti e la comprensione a distanza prima di alzare i pesi di popolarità. La stessa scelta con e senza bonus, su un campione privo di eco indipendente, non dimostra l'efficacia del segnale.
5. Prima dell'apertura pubblica verificare dominio HTTPS, profili ufficiali, permessi di riuso degli estratti, traduzioni e flusso di rettifica social. Controllare anche tempi di rendering del worker e rotazione dei vecchi pacchetti.
