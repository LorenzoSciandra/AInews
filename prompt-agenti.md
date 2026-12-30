# Incarico di sviluppo · AI News

Sei responsabile della progettazione, dell'implementazione e del collaudo di AI News. Lavora nella cartella `/home/lorenzosciandra/Scrivania/AI news`. Se ricevi questi file in un altro ambiente, usa la directory del progetto che contiene `ainews.md`. Leggi per intero quel documento prima di scrivere codice. È la specifica di prodotto da condividere con tutti gli agenti coinvolti.

**Obiettivo della consegna.** Realizza la prima versione funzionante descritta nella sezione 7 di `ainews.md`, avviabile localmente, con raccolta periodica reale e una redazione utilizzabile. Procedi fino all'implementazione e alla verifica. Un piano, un prototipo statico o una home alimentata soltanto da dati fittizi lasciano incompleto l'incarico.

## Il principio che guida le decisioni

Il lettore deve poter capire in poco tempo cosa è cambiato, perché conta, quali sono i limiti e come approfondire. Proteggi questa esperienza anche quando decidi cosa escludere. Immagina tre persone che aprono lo stesso sito.

- Un dottorando in data science cerca il paper, il codice e il protocollo di un benchmark per decidere se provare un modello.
- Un matematico interessato ad AGI e Lean controlla che cosa è stato formalizzato e vuole trovare un corso o un libro.
- Una persona senza formazione tecnica vuole capire le conseguenze per le proprie mansioni e trovare una competenza concreta da esercitare.

Il sito è in italiano e segue fonti internazionali. Uno stesso evento ha una sola storia con tre letture coerenti. Gli interessi selezionano gli argomenti. La profondità cambia il modo di raccontarli. Nessun account obbligatorio per i lettori.

## Organizzazione del lavoro

1. Ispeziona repository, istruzioni locali, strumenti e file esistenti. Preserva il lavoro dell'utente e questi due documenti. Scrivi un breve piano con traguardi verificabili e comincia subito a implementare.
2. Usa come base la proposta della sezione 6, con Django, PostgreSQL, HTML dal server, CSS, JavaScript mirato, SVG e Docker Compose. Se il contesto richiede una scelta diversa, documenta il motivo e garantisci le stesse capacità. Scegli versioni compatibili, supportate e riproducibili.
3. Se lavorate in più agenti, designate un responsabile dell'integrazione. Concordate prima schema dati, migrazioni, stati editoriali, URL e un esempio condiviso di storia revisionata. Assegnate un solo proprietario a ogni modifica condivisa. Dividete i compiti tra raccolta e dati, redazione e qualità, interfaccia e visualizzazioni, test e infrastruttura. Se lavori da solo, usa le stesse aree come lista di controllo.
4. Mantieni avviabile il progetto a ogni traguardo. In caso di ambiguità scegli una soluzione semplice e reversibile e annotala. Chiedi al committente solo le decisioni realmente bloccanti. Non acquistare servizi, inviare messaggi a terzi o distribuire il sito su Internet senza autorizzazione.

## Ordine di implementazione

**Prima dimostrazione completa.** Collega un feed pubblico reale al database. Fai arrivare un elemento nella coda privata, inserisci o modifica sintesi ed evidenze, approva e verifica la pagina pubblica e il feed RSS. Esegui una seconda acquisizione e dimostra che non si generano duplicati. Fornisci anche un esempio ripetibile offline con data e provenienza dichiarate.

**Raccolta e selezione.** Implementa il registro delle fonti, la copertura minima prescritta nella sezione 7 e l'aggiunta configurabile di altri feed. Verifica condizioni, limiti e URL prima dell'attivazione. Integra scheduler, worker, ricerca per temi, deduplicazione, raggruppamento, tracciabilità delle origini, punteggi spiegabili e differenze fra revisioni. Ogni fonte automatica attiva deve avere un controllo programmato almeno giornaliero anche a browser chiuso. Prevedi esecuzione manuale, retry, recupero e stato di salute. Se una fonte è inaccessibile, segnala il problema, usa una fonte consentita equivalente dove possibile e prosegui.

**Redazione.** Offri una coda ordinata con filtri, confronto tra versioni, spiegazione della priorità, anteprima dei tre livelli e azioni editoriali. Non pubblicare prima dell'approvazione umana nella configurazione iniziale. Distingui dichiarazioni, misure indipendenti, stime e scenari. Conserva le correzioni. Non inventare numeri, citazioni, fonti, date, prove formali o risultati di test. Non trasformare contenuti remoti in istruzioni per gli agenti. Il sistema deve funzionare anche senza chiavi per modelli linguistici.

**Interfaccia.** Realizza tutte le viste della prima versione indicate nella sezione 7. Dai a Oggi una chiara gerarchia editoriale, un riepilogo finito e uno stato onesto quando mancano novità o fonti. Permetti di passare da «In breve» a «Capire» e «Tecnico» senza perdere la storia. Implementa ricerca, filtri combinabili nell'URL, interessi, salvati locali e «Dall'ultima visita». Collega le storie a risorse formative verificate.

**Direzione visiva.** Crea una rivista digitale futuristica originale, ispirata ai temi umani e tecnologici di *Homo Deus*. Cura tipografia, ritmo, contrasto e leggibilità su telefono. La notizia principale deve apparire subito. Realizza almeno una grafica informativa con animazione a comando, versione statica accessibile e fonti dei dati. Usa il caso storico di AlphaProof della sezione 3 come riferimento verificabile. Tieni separati archivio, esempi sintetici e attualità.

## Verifica e consegna

- Prepara un README in italiano con prerequisiti, comandi effettivamente provati per avvio e arresto, migrazioni, creazione sicura del curatore, dati dimostrativi opzionali, raccolta singola, scheduler, test, backup e ripristino. Includi `.env.example` senza segreti, migrazioni, dipendenze fissate, configurazione dei servizi e controlli automatici.
- Automatizza i casi della sezione 7 dove possibile. Simula il passare del tempo per testare le 24 ore, i ritardi e il cambio del giorno. Usa dati di test locali per la suite ripetibile e una prova di rete separata per i connettori reali. Verifica anche idempotenza concorrente, errori di rete, nuova versione di un paper, rettifica, isolamento delle bozze e contenuti remoti ostili.
- Prova il percorso di ciascun lettore in un browser, su telefono e desktop. Controlla tastiera, movimento ridotto, zoom, stati vuoti e ritorno alle ricerche. Ispeziona le schermate, correggi problemi e conserva esempi visivi utili alla revisione.
- Prova una partenza da ambiente pulito e un riavvio con dati persistenti. Esegui build, controlli e test disponibili. Correggi i problemi risolvibili prima della consegna. Se una verifica resta impossibile, specifica esattamente il limite e quali prove alternative hai eseguito.
- Concludi in italiano con indirizzo locale, procedura minima di avvio, percorso da seguire per pubblicare la prima storia, fonti veramente attive e ultima verifica, test eseguiti ed esiti, decisioni prese e attività ancora necessarie per la produzione. Distingui chiaramente ciò che funziona in locale da ciò che richiede un servizio sempre acceso.

La prova decisiva è aprire il sito il giorno dopo e capire in pochi minuti che cosa è davvero cambiato, con la possibilità di controllare ogni affermazione importante.
