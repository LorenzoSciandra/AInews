# AI News · Revisione della prima versione locale

26 dicembre 2026 · Analisi del sito in esecuzione, del codice e dei comportamenti richiesti da `ainews.md`.

**Decisione consigliata.** Tenere l'architettura attuale e continuare la prova privata. Prima di aprire il sito al pubblico, proteggere il confine fra bozza e pubblicazione e separare i contenuti dimostrativi. Lavorare in parallelo sulla prima pagina. Prima di aumentare il numero di fonti, misurare quante notizie importanti vengono perse.

## Proposta visiva

[Apri l'anteprima interattiva](anteprima.html) · [Desktop attuale](attuale-desktop.png) → [Proposta desktop](desktop.png) · [Telefono attuale](attuale-mobile.png) → [Proposta telefono](mobile.png)

Nella home attuale, la prima storia è ben documentata ma richiede di leggere quasi tutta la scheda prima di arrivare alla fonte. Sul desktop a 1.360 px le tre spiegazioni occupano la stessa colonna e a destra resta uno spazio vuoto. Sul telefono a 390 px ci sono tre righe di categorie prima di un titolo di cinque righe. Aprendo la storia il lettore ritrova una parte consistente di quanto ha appena letto, prima di poter scegliere la profondità.

Ho usato la storia già pubblicata su Gemini per mostrare una soluzione. Il prototipo rielabora la scheda locale come esempio di impaginazione. I contenuti scientifici non sono stati sottoposti a una nuova verifica indipendente.

| Elemento | Decisione proposta | Verifica |
|---|---|---|
| Copertina | Fondo blu notte, segno arancione, titolo breve, una categoria e una sintesi che contiene subito il dubbio principale. Conservare Inter e Fraunces locali. | Sul telefono a 390 px la riga della fonte inizia a circa 436 px dall'alto, contro 1.070 px nella versione attuale. |
| Illustrazione | Un nodo a trifoglio generato matematicamente e ruotabile a comando. È un'illustrazione della sezione, senza valore di prova scientifica. | Su telefono la grafica segue notizia, limite, fonte e azione di lettura. Non si anima da sola. |
| Lettura | Una superficie chiara e tre domande leggibili in parallelo. Il cambio di profondità modifica immediatamente il testo. | Verificare che in 30 secondi il lettore sappia riferire il risultato, il limite e l'origine. |
| Continuità | Distinguere la data della fonte dal giorno di selezione. Nell'esempio l'annuncio è del 18 dicembre, la scheda del 26. | Etichettare «Selezionata oggi» quando il fatto è precedente. Per una revisione dire cosa è cambiato. |

**Confini del prototipo.** Aprire il file HTML con un browser, mantenendolo in questa cartella per i font. Funzionano i livelli di lettura, la rotazione e il salvataggio di prova nella sessione. I collegamenti alle sezioni e alla storia puntano al server locale. Fonte, data e stato dei controlli sono un'istantanea. Il prototipo copre l'apertura della home e la sintesi di una storia. Non sostituisce le funzioni del sito Django.

**Come estendere lo stile.** Riservare la copertina alla notizia più importante. A seguire, una lista breve con titolo, una riga di novità, etichetta dell'evidenza e tempo di lettura calcolato. Nei giorni vuoti mostrare lo stato reale e, separatamente, un percorso di studio. Mantenere sempre accessibili periodo, interessi, salvati, tema e archivio. Per gli articoli lunghi usare testo principale su circa 65 caratteri e una colonna laterale con fonti, dati e cronologia. Su telefono avvicinare ciascuna fonte alla frase relativa.

Per le prossime copertine privilegiare dati pertinenti. Due risultati confrontabili possono diventare un grafico a punti con unità e protocollo. Un progetto può mostrare una linea del tempo fra promessa, finanziamento e avvio. Per uno studio sul lavoro distinguere in una figura le attività esposte da quelle effettivamente automatizzate. Offrire testo equivalente e vista statica. Prima di portare il disegno su tutti i dispositivi, misurare il costo del rendering e predisporre un'immagine statica leggera per la prima visualizzazione.

## Sei difetti riprodotti

Le prove sono in [prove_regressione.py](prove_regressione.py). Ogni prova esprime il comportamento desiderato e oggi fallisce. La suite standard resta invariata. I percorsi nella tabella sono relativi alla radice del progetto.

| Priorità | Caso e impatto | Correzione richiesta |
|---|---|---|
| Bloccante | **Metadati della bozza visibili al pubblico.** In una prova isolata, dopo la pubblicazione ho aperto una bozza e salvato con lo stesso modulo della console lo stato «Ritrattato o smentito». La pagina pubblica ha mostrato subito quella dicitura. Il testo della bozza è rimasto privato. | In `apps/newsroom/console.py:243` il modulo salva direttamente su Story. Spostare su Revision o su una copia provvisoria stato dell'evidenza, data, temi, entità, formato, codice e pesi. Promuoverli in transazione all'approvazione. Controllare anche ricerca, dossier e punteggi. |
| Bloccante | **Rettifica inventata in Oggi.** Nel sito locale e con `load_demo` compare una correzione sintetica su un regolamento. La dicitura «Esempio sintetico» è visibile, ma la rettifica entra nel riepilogo reale. | Allineare `apps/public/today.py:73` a una selezione comune di storie pubblicate, di attualità, non unite e non importate come storico. Applicare regole coerenti anche a edizione e aggiornamenti. Isolare i dati dimostrativi in un ambiente dedicato. Il feed RSS ha già un filtro sulla raccolta. |
| Alta | **Elementi oltre quota esclusi anche quando cambiano.** Con una quota di un candidato, un secondo documento escluso rimane tale anche dopo una revisione significativa e un giro con posto libero. | In `apps/sources/ingest.py:155–191` separare «rinviato per capacità» da «irrilevante» e «scartato dal curatore». Rivalutare al cambiamento e recuperare i rinviati con priorità e scadenza. Conservare lo scarto umano e il motivo. |
| Alta | **Fusione di eventi diversi.** Due storie su robotica agricola e restauro di fotografie vengono unite perché citano lo stesso dataset esterno. | In `apps/newsroom/pipeline.py:344` usare il link comune per suggerire una relazione. Per una fusione automatica richiedere identità forte oppure conferme sullo stesso evento. Mantenere il test già esistente sulle tre riprese di uno stesso comunicato. |
| Alta | **Codice reso disponibile senza avviso.** La parola «Codice» diventa un link al repository. Il testo visibile rimane identico e manca il segnale di disponibilità. | In `apps/sources/ingest.py:73–115` includere nella firma i riferimenti significativi normalizzati. In `apps/newsroom/pipeline.py:448–475` confrontare i repository prima di classificare la modifica come tipografica. Ripetendo l'acquisizione si deve ottenere un solo segnale. |
| Alta | **L'archivio cambia retroattivamente.** Pubblicata una storia il 1º marzo e un aggiornamento il 2, la storia sparisce dall'edizione del 1º marzo. | `apps/public/views.py:94` usa `changed_between` in `apps/public/today.py:32`, basato sull'ultima variazione della storia. Ricostruire l'edizione dagli eventi pubblicati nell'intervallo di Roma e dalla revisione allora visibile. Segnalare le correzioni successive. |

## Quanta informazione arriva davvero al lettore?

Nell'istantanea locale ho contato **405 documenti di fonti automatiche**. Di questi, 346 risultavano esclusi e **338 riportavano il limite di candidati per raccolta come motivo**. Si tratta dell'83,5% del totale. È un dato di avvio, influenzato dai feed che hanno restituito anche contenuti vecchi. Non misura la percentuale di notizie valide perse. La console permette già di riammettere manualmente elementi da un campione di esclusi.

Fra le storie di attualità risultavano una pubblicata, 56 candidate, una sospesa e una scartata. I controlli delle fonti possono funzionare tutti mentre la prima pagina resta vuota dopo 24 ore senza interventi. I tre livelli richiedono ancora lavoro di scrittura del curatore.

**Esperimento di una settimana**

1. Separare il caricamento iniziale dalla raccolta ordinaria. In coda mostrare da quanto tempo esiste il fatto, perché è stato selezionato e cosa aggiunge. Ricalcolare le vecchie schede Istat etichettate pertinenti per «ai» con la regola italiana già corretta, rispettando gli scarti umani.
2. Proporre al curatore una rosa quotidiana di 5–10 elementi, lasciando consultabili gli altri. Campionare ogni giorno dieci documenti rinviati, includendo matematica e lavoro. Annotare quali avrebbero meritato la pubblicazione e usare il risultato per tarare le soglie.
3. Misurare minuti per scheda, tempo tra rilevamento e approvazione, storie duplicate, fusioni sbagliate e numero di correzioni. Preparare automaticamente i campi verificabili, in particolare fonte, versione, date, codice e differenze rispetto alla scheda precedente. Lasciare l'approvazione umana.
4. Provare la home attuale e la proposta con un ricercatore, un matematico e un lettore non tecnico. Alternare l'ordine delle due versioni. Chiedere di indicare il fatto, il margine di dubbio e la fonte. Misurare anche il tempo richiesto per raggiungere il dettaglio tecnico o una risorsa introduttiva.

## Come ripetere i controlli

Dalla radice del progetto, con PostgreSQL locale acceso e ambiente Python già predisposto, si possono lanciare i comandi seguenti. I nuovi casi usano un database di prova e feed simulati. Il comando browser standard scrive le schermate in `docs/schermate/`, perciò l'ho eseguito in una copia temporanea.

```sh
.venv/bin/python -m pytest
.venv/bin/python -m pytest -m browser
.venv/bin/python -m pytest docs/revisione/prove_regressione.py --tb=short
.venv/bin/ruff check --no-cache .
.venv/bin/python manage.py check_health
```

**Esito della revisione.** Superati 110 test locali e 11 test Chromium esistenti. Ruff senza rilievi. Le sei nuove prove riproducono i sei problemi. La copia temporanea ha generato avvisi per l'assenza degli statici compilati in quella cartella. Ho esaminato la home e la storia anche sul server effettivo. Il prototipo è stato provato a 320, 390, 768 e 1.360 px, senza scorrimento orizzontale.

La verifica di salute ha riportato dieci fonti automatiche su dieci con almeno un successo nelle ultime 24 ore. È lo stato registrato dal sistema. Non ho ripetuto i dieci test di rete, l'installazione da zero, il ripristino del backup o il collaudo Docker. Restano da verificare prima del lancio anche le condizioni delle fonti, la gestione delle credenziali iniziali e il funzionamento continuativo. Il codice in esecuzione, i contenuti e le credenziali sono rimasti invariati.

**Ordine di consegna suggerito allo sviluppatore.** Correggere prima i due casi bloccanti, poi gli altri quattro. Integrare le prove nella suite standard senza indebolire le asserzioni di comportamento. Portare il nuovo stile nei template usando dati reali, senza valori fissi o link a localhost. Verificare i giorni con zero, una e cinque notizie, le rettifiche, la copertura parziale, i tre livelli, i salvati, il tema scuro, la tastiera e lo zoom. Consegnare un confronto prima/dopo su telefono e computer.
