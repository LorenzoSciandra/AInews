# AI News · Capire cosa sta succedendo nell’IA

Proposta per il curatore e lo sviluppatore · 27 dicembre 2026  
Si affianca alla [specifica di prodotto](../ainews.md) e allo [studio sulla lettura](brand/STUDIO.md). I tempi e le soglie qui sotto sono ipotesi per un progetto pilota.

**La promessa al lettore**  
«In un minuto capisco che cosa è cambiato e quanto posso fidarmi. Se torno tra un mese, ritrovo la domanda che mi interessava e vedo se la risposta è cambiata.»

## La decisione per la prossima iterazione

Concentrare le prossime due settimane sul percorso completo di una notizia vera, dalla scoperta alla capacità del lettore di spiegarla il giorno dopo. Preservare i tre livelli, le fonti puntuali e il linguaggio visivo già costruito. Prima di ampliare il perimetro, capire quante storie una persona riesce a curare bene e quanto aiutano davvero chi legge.

### Che cosa vediamo oggi

Rilevazione locale del 27 dicembre, intorno alle 12.22 italiane. La prima pagina risponde e distingue la data dell’evento da quella della selezione. I dati sono una fotografia di un progetto appena avviato. Da soli non misurano il rendimento di una redazione a regime.

| Osservazione | Decisione che suggerisce |
|---|---|
| 20 fonti automatiche su 20 raggiunte nelle ultime 24 ore e 1.213 documenti conservati in totale | Misurare separatamente gli eventi importanti intercettati, quelli persi e quelli spiegati. Più articoli possono riferirsi allo stesso evento. |
| 23 candidate e 15 storie sospese nell’attualità | Rendere visibile il motivo dell’attesa e il prossimo controllo. |
| 8 schede nella selezione, tutte con una prima affermazione. In ciascuna mancano cambiamento, rilevanza, incertezza e i tre livelli di lettura. 5 richiedono anche verifica rafforzata | Ridurre il lavoro di preparazione, conservando i controlli in pubblicazione. |
| 7 storie pubblicate in archivio, di cui 5 esempi sintetici, una storica e una di attualità | Valutare «Oggi» soltanto su casi reali, tenendo distinti i contenuti per le prove. |
| La storia di attualità ha due temi e nessuna entità collegata. I tre dossier attuali riguardano il caso storico | Collegare le storie a domande che il lettore può seguire nel tempo. |
| 0 giudizi alla cieca e 0 giudizi sul campione degli esclusi. Il concorso ISLP è ancora sesto nella selezione | Avviare il confronto umano. Conservare il concorso come caso da esaminare, senza aggiungere una regola costruita sul suo titolo. |

Le misure sono state lette con `scripts/local.sh status`, le query Django su `Story.objects.public()` e `Story.objects.current_affairs()`, `daily_shortlist(record=False)` e `validate_revision(rev)`, senza registrare una selezione o simulare approvazioni.

## Giorni 1–14 · Portare una storia dalla coda a chi legge

### 1. Rendere operativa la redazione

**Sviluppatore, prima del pilota.** Concludere il passaggio alla nuova versione in una finestra libera da lavori sul database. Lo script di arresto ferma anche PostgreSQL. Controllare coda, copie e migrazioni, poi eseguire `scripts/local.sh stop`, `scripts/local.sh start`, `scripts/local.sh status`. Verificare che la prima pagina risponda e controllare il primo nuovo segnale esterno acquisito dal worker. Verificare l’identità della versione del documento al momento della misura. Non ricostruire a posteriori le versioni mancanti.

Al controllo risultano 52 misure senza versione. Alle 39 del 26 dicembre si sono aggiunte 13 misure alle 11.02 del 27, prima della migrazione delle 11.44 italiane. Al momento del controllo nessuna misura successiva consentiva di verificare il flusso reale. Il recupero dei DOI via rete è spento e i quattro originali sono proposte. La sorveglianza automatica delle revoche richiede sia la configurazione di rete sia una conferma editoriale. Mostrare questi prerequisiti in Redazione.

Ho rieseguito gli otto test di `tests/test_seguito_settima.py`, Ruff, il controllo Django e la verifica delle migrazioni mancanti. Tutti superati. Le suite complete restano un risultato riferito dallo sviluppatore. Confermo sul caso 78 la correzione alla mia regola precedente. Il documento 470 ha ruolo di contesto ed è proprio quello che identifica l’originale. Escludere tutto il contesto avrebbe perso il DOI.

**Sviluppatore, prima consegna.** Estendere la selezione del giorno in `templates/console/queue.html` e `apps/newsroom/selection.py`. Per ogni voce mostrare il documento originale se disponibile, quanto è vecchio, la ragione della selezione, cosa manca e un’azione che apra il punto giusto del modulo. Raggruppare i sei campi vuoti in «Da scrivere». Separare «Manca l’originale», «Verifica rafforzata richiesta» e «Pronta per la decisione». Più avvisi possono coesistere.

Riutilizzare `validate_revision`. Oggi `_ready()` passa `sensitive_ack=True` per valutare la completezza. Una scheda completa può ancora richiedere la conferma umana. Mostrarlo esplicitamente, conservando i vincoli effettivi di pubblicazione.

**Curatore, ogni giorno.** Provare una sessione di 45 minuti. Dare precedenza alle rettifiche, poi giudicare alla cieca, quindi scegliere al massimo due storie da approfondire. Per ognuna decidere se scrivere, attendere una prova specifica, collegarla a una storia esistente o scartarla con motivo. Lasciare aperta una storia impegnativa se serve più tempo. Misurare anche il tempo impiegato a leggere gli originali e verificare i risultati. Nessun obbligo di pubblicare per riempire la pagina.

**Automazione.** Prima di scrivere, preparare in automatico un confronto tra versione precedente e nuova della fonte, estratti consentiti, riferimenti all’originale, affermazioni già coperte, contraddizioni e domande aperte. Esplicitare quando è disponibile solo un estratto. Riutilizzare il dossier dell’assistente e il flusso di revisione. Lasciare una modalità funzionante senza servizi a pagamento. Se autorizzato, confrontare su dieci casi reali la preparazione assistita e quella manuale, bilanciando difficoltà e ordine. Misurare minuti totali, costi, errori di attribuzione, numeri e cautele omesse. Un errore sostanziale sfuggito alla revisione richiede analisi prima di ampliare la prova. Proteggere le modifiche umane.

### 2. Dare a «Oggi» una lettura veloce e una fine

Provare su telefono una sintesi di zero, una, due o tre novità **prima** dell’approfondimento della prima storia. Oggi la spiegazione, i livelli e il ripasso della prima precedono la vista delle altre. Con più storie il lettore deve poter scegliere subito a quale dedicare tempo. Con una sola storia integrare la sintesi in copertina per evitare ripetizioni.

- Per ogni novità usare una domanda concreta, la risposta più breve corretta, un limite e l’accesso alla fonte. Distinguere il giorno del fatto da quello della pubblicazione.
- Conservare l’accesso diretto a «In breve», «Capire» e «Tecnico». Derivare le sintesi dalla medesima revisione pubblicata. Se la sintesi richiede un nuovo giudizio, farlo approvare.
- Mostrare subito eventuali rettifiche sulle storie lette, anche se non ci sono altre novità. Conservare «Dall’ultima visita», la settimana esplicitamente datata e la scelta «Hai finito».
- Sostituire «Nessuna novità rilevante» con «Nessun nuovo articolo pubblicato nelle ultime 24 ore» o il periodo effettivo. Separare raccolta incompleta, revisione ancora in corso ed edizione chiusa. Non mostrare titoli o dettagli di bozze. Un controllo delle fonti riuscito non basta per dichiarare conclusa la revisione.

### Un esempio da provare sulla revisione pubblicata di Cogentic

> **Quante delle otto prove sono state verificate con Lean?**  
> Google attribuisce al sistema Cogentic nuove dimostrazioni per otto problemi. Il resoconto indica due metodi di verifica, esperti o Lean 4. Non specifica quale metodo sia stato usato per ciascun risultato. **Il numero di verifiche in Lean resta sconosciuto.**  
> [Leggi la fonte citata nella storia](https://research.google/blog/mathematical-proof-discovery-with-gemini/) · Come funziona una verifica formale? · Segui la domanda

È una proposta di presentazione basata sulla revisione 48, senza nuova verifica indipendente. La bozza 84 resta separata. Il disegno esistente con otto punti si presta bene a questo caso. Lasciare i punti senza attribuzione individuale finché manca una corrispondenza documentata. Il chiarimento da ricordare è la differenza tra «zero» e «dato sconosciuto».

**Prove di accettazione.** Usare casi con 0, 1, 3 e 5 storie, una rettifica senza nuovi articoli, una fonte irraggiungibile e una bozza riservata. Verificare le cinque lingue, il telefono a 360 px, testo al 200%, tastiera e assenza di JavaScript. Nessuna bozza nelle risposte pubbliche, nei metadati o nei materiali social. Con una sola storia il titolo compare una volta. Con cinque tutte restano raggiungibili. Con una storia delicata completa ma senza conferma, il controllo mancante è visibile.

## Giorni 15–45 · Far seguire una domanda per mesi

Usare le entità e le cronologie dei dossier per costruire una pagina stabile per ogni domanda importante. Una domanda può attraversare più organizzazioni e storie. Iniziare con tre esempi curati a mano, raggiungibili da «Oggi», «Esplora» e dagli articoli. Aggiungere una nuova sezione alla navigazione solo se i lettori faticano a ritrovarli.

| Domanda | Confronto da mostrare | Prova che potrebbe cambiare la risposta |
|---|---|---|
| Quali risultati matematici sono stati verificati formalmente? | Annuncio, enunciato, verifica umana, codice formale, controllo indipendente | Artefatto riproducibile collegato all’enunciato preciso |
| Il nuovo modello migliora davvero sul compito che mi interessa? | Risultato precedente e nuovo, stessa metrica, strumenti, tentativi e costo. Marcare i confronti incompatibili | Valutazione indipendente a condizioni confrontabili |
| Quali attività di un mestiere sono già cambiate con l’IA? | Compito, persone osservate, tempi, qualità, supervisione, contesto e periodo | Misura sul lavoro reale, con confronto e limiti espliciti. Evitare di estrapolare occupazione da una demo |

Ogni pagina apre con la risposta attuale, la data dell’ultima verifica, la novità che l’ha modificata e il principale dubbio. Segue lo storico «Prima pensavamo… / Ora sappiamo… / Questa è la prova». Chiudere con un prossimo controllo e una risorsa dalla biblioteca. Nel caso di Cogentic proporre il percorso esistente «Primi passi con Lean». Estendere poi il modello a norme, investimenti e applicazioni in Italia e in Europa.

**Implementazione.** Versionare domanda e risposta, collegare ogni affermazione alle revisioni pubblicate che la sostengono e legare le scadenze a `Milestone`. Una nuova fonte o una rettifica su una storia collegata accoda una revisione del dossier. Segnalare subito sul dossier quando una fonte di sostegno è stata rettificata. Conservare le versioni storiche. Una modifica cosmetica non riattiva «Dall’ultima visita». Se manca una risposta documentata, indicare il punto ancora aperto. In ricerca partire da sinonimi e domande curate, mostrando i documenti pertinenti.

**Prova di accettazione.** Simulare in un database di test un annuncio seguito da una conferma parziale, una smentita e una correzione minore. Dopo una settimana il lettore deve poter ricostruire come e perché è cambiata la risposta, senza dover rileggere tutti gli articoli.

## Giorni 46–90 · Tornare, studiare, condividere

1. **La settimana in cinque minuti.** Riutilizzare i cambiamenti sostanziali dei dossier. Aprire con la conclusione che è cambiata di più, includere una promessa verificata o rimasta aperta e una cosa da imparare. Separare i fatti dalle interpretazioni della redazione.
2. **Imparare facendo.** Per le storie adatte collegare un’attività breve, per esempio riconoscere un confronto scorretto, ritrovare un enunciato o distinguere previsione e osservazione. Dare una risposta motivata. Scegliere una grafica quando chiarisce una relazione. Preferire una frase se basta.
3. **Distribuzione.** Dalla stessa revisione preparare una domanda e una figura per Instagram, un caso operativo per LinkedIn, una sintesi per RSS e un link permanente alla spiegazione completa. Riutilizzare i pacchetti già generati. Tenere traccia di revisione, lingua e URL effettivamente pubblicati per poter correggere ogni copia. Simulare una rettifica dalla pagina al singolo post prima di automatizzare gli invii.
4. **Apertura pubblica.** In parallelo preparare un ambiente di prova sempre acceso, dominio HTTPS, backup esterno e ripristino verificato, allarmi sulla raccolta e sulla coda, revisione linguistica, permessi di riuso e responsabile delle rettifiche. Controllare i risultati nelle cinque lingue, le pagine canoniche e la sitemap. Escludere esempi sintetici dai canali editoriali e dall’indicizzazione pubblica. Concordare spese, account e pubblicazioni esterne con il curatore.

## Come decidere se proseguire

Iniziare i test con lettori nella prima settimana. Provare due presentazioni con storie equivalenti, alternando l’ordine e senza riproporre la stessa storia alla stessa persona. Coinvolgere inizialmente quattro lettori per ciascuno dei tre profili della specifica. Dodici persone servono a scoprire confusione e ostacoli. Per stimare differenze affidabili occorrerà una prova più ampia.

| Misura | Come raccoglierla | Quando intervenire |
|---|---|---|
| **Comprensione dopo 24 ore** | Senza riaprire il sito, chiedere «Cosa è cambiato?» e «Cosa sarebbe sbagliato concludere?». Concordare prima le due risposte essenziali. Annotare risposte corrette su entrambe, per profilo, e assenze al richiamo | Primo obiettivo esplorativo di almeno 3 su 4 in ogni gruppo. Se un errore di falsa certezza si ripete, riscrivere il passaggio e riprovare. Ripetere dopo 7 giorni. |
| Fonte e utilità | Dopo un minuto chiedere di trovare la fonte e indicare un prossimo passo sensato. Osservare tempi e difficoltà | Se il lettore ricorda il titolo ma perde l’attribuzione, avvicinare fonte e limite al titolo |
| Copertura | Prima di vedere la selezione compilare una rassegna indipendente di eventi rilevanti. Per ciascuno segnare scoperto, proposto, spiegato, motivatamente escluso o perso | Aggiungere una fonte solo se manca l’evento all’ingresso. Se era già in coda, correggere selezione o tempi editoriali |
| Selezione | Almeno sette giorni con classifiche complete di otto giudizi definitivi, più un campione separato di esclusi e rinviati | Confrontare le configurazioni sugli stessi casi. Sette giorni consentono una prima lettura, senza garanzia di superiorità |
| Sostenibilità | Minuti per storia, quota di tempo sulle verifiche, costi e ritardi distinti per scoperta, revisione e visibilità. Registrare anche le giornate senza pubblicazioni | Se 45 minuti non bastano regolarmente, restringere temi o frequenza e intervenire sul passaggio più lento |
| Fiducia e ritorno | Tempo tra segnalazione e rettifica sulle varie superfici. Dopo una settimana chiedere a chi torna di trovare cosa ha cambiato una conclusione | Se il lettore ritrova solo l’annuncio iniziale, rivedere il dossier e i collegamenti |

Raccogliere i dati del pilota con partecipazione volontaria e conteggi aggregati. Tenere separati i risultati di apprendimento, la qualità della selezione e il funzionamento dei processi.

## Testo da inoltrare allo sviluppatore

> Procedi al riavvio locale in una finestra libera e verifica il primo segnale nuovo con la sua versione. Nella prossima consegna concentrati sulla selezione in Redazione e sulla lettura rapida in «Oggi». Fammi vedere su dati reali cosa blocca ogni proposta, come si passa dalla fonte alla bozza e come il lettore distingue una notizia verificata, una dichiarazione e un dubbio ancora aperto. Mantieni i controlli editoriali, proteggi le bozze manuali e lascia invariati i pesi della risonanza. Prepara un primo dossier dimostrativo sulla domanda «Quante prove sono state verificate con Lean?» usando la revisione pubblicata. Consegnami una prova su telefono, i test di regressione e un confronto dei tempi editoriali prima e dopo. Tieni separati i dati simulati dai risultati osservati. Lascia disattivati i servizi a pagamento e gli invii esterni finché non vengono autorizzati.
