# Decisioni, scostamenti e lavoro restante

Documento di lavoro della prima versione (26 dicembre 2026). Ogni voce dice che cosa è stato scelto e perché,
così si può cambiare idea sapendo cosa si tocca.

## Stack e scostamenti dalla sezione 6

| Tema | Scelta | Nota |
|---|---|---|
| Applicazione | Django 5.2 LTS, HTML generato dal server, CSS e JS mirati, SVG | Come da specifica. |
| Database | PostgreSQL 17 | Come da specifica: coda, ricerca full text e dati nello stesso database. |
| Ambiente locale | **`scripts/local.sh`** con uv e PostgreSQL da conda-forge in `.runtime/` | **Scostamento**: sulla macchina di sviluppo non c'erano Docker né privilegi di amministratore. Docker Compose è fornito (`compose.yaml`, `Dockerfile`) ma **non collaudato**. |
| Coda | Tabella `jobs_job` con `SELECT … FOR UPDATE SKIP LOCKED`, prenotazioni a scadenza, chiavi di idempotenza | Niente Redis o Celery: un servizio in meno da tenere acceso. |
| Ricerca | `SearchVector` italiano + inglese + `simple`, indice GIN, sinonimi in `apps/newsroom/seed.py`, corrispondenza esatta su chiavi, autori ed entità | Il dizionario dei sinonimi è applicativo, non un dizionario PostgreSQL: più facile da modificare. |
| Modelli linguistici | Nessuno | Tutto funziona senza chiavi: le schede automatiche sono solo metadati e la redazione scrive i testi. |
| Font | Fraunces e Inter, file locali con licenza OFL | Nessuna richiesta a servizi esterni. |

## Fonti

Il registro attuale comprende 15 fonti automatiche. Alle dieci iniziali si aggiungono Hacker News, Lex Fridman Podcast e le release GitHub di Transformers, vLLM e PyTorch. I sei canali di Reddit, LinkedIn e YouTube sono manuali. La [guida alle lingue, alle sitemap e alle fonti](LINGUE-SEO-FONTI.md) descrive condizioni e controlli.

- **Prime 10 fonti attive**: arXiv RSS (cs.AI, cs.LG, cs.CL, cs.LO), due ricerche mirate con l'API arXiv (Lean e
  dimostrazione formale; IA generativa e lavoro), release di Lean 4 su GitHub, Google DeepMind, Google Research,
  Hugging Face, AgID, Istat, The Conversation (sezione IA).
- **Fonte giornalistica**: è stata scelta The Conversation (articoli con licenza CC BY-ND e linee guida di
  ripubblicazione esplicite). Le due indicate nella specifica restano candidate:
  - MIT Technology Review: le condizioni d'uso vietano robot e uso con sistemi di IA → `non_consentito`;
  - Il Post: condizioni non chiarite per l'uso automatico → `da_verificare`.
- **OpenAI News**: candidata, condizioni non ancora lette. Il feed è molto ampio (circa 1500 voci, 900 KB).
- **Eccezione a robots.txt (decisione da confermare)**: `export.arxiv.org/robots.txt` vieta tutto ai crawler, ma le
  [condizioni d'uso dell'API arXiv](https://info.arxiv.org/help/api/tou.html) autorizzano l'accesso programmatico,
  con una richiesta ogni 3 secondi e una sola connessione. Le due ricerche mirate usano quindi un'eccezione
  documentata: campo `robots_exception` della fonte, mostrata pubblicamente in «Fonti e metodo» e annotata in ogni
  raccolta. Per tutte le altre fonti robots.txt si rispetta rigorosamente: 4xx → consentito; 5xx o rete →
  sospeso. **Per revocarla** si svuota il campo in amministrazione: le due ricerche torneranno bloccate.
- **Limiti per host**: 3 secondi per arXiv. Le richieste sono condizionali (ETag, Last-Modified), si rispetta
  `Retry-After` e c'è un limite di dimensione anche dopo la decompressione.

## Regole editoriali implementate

- Nessuna pubblicazione senza approvazione umana (`AINEWS_AUTO_PUBLISH=false`, e comunque non esiste un percorso automatico).
- Le revisioni approvate sono immutabili: il modello rifiuta modifiche al contenuto. Correggere vuol dire creare una
  revisione nuova (aggiornamento, minore, rettifica), con confronto pubblico e pagina «Rettifiche».
- Ogni affermazione ha una natura (fatto, dichiarazione, misura indipendente, stima, scenario, interpretazione) e
  almeno un'evidenza legata a una *versione* precisa del documento.
- I numeri di «In breve» devono comparire nei livelli di dettaglio; la solidità sotto 2 blocca; i temi delicati
  (lavoro, norme, AGI e sicurezza, matematica) chiedono una conferma esplicita.
- Il contenuto remoto è solo dato: testo ripulito con nh3, link verso host privati segnalati e mai resi cliccabili,
  nessun campo remoto usato come istruzione.

## Difetti trovati dai test e corretti

- L'acquisizione offline aggiornava lo stato di salute delle fonti come se fosse un controllo reale.
- Tre riprese dello stesso comunicato, nello stesso feed, diventavano tre storie: ora si riconosce la citazione
  comune e l'instradamento si ricontrolla al momento di creare la storia.
- Il controllo della salute non vedeva i worker attivi: in SQL un `exclude` su una chiave JSON assente scartava
  anche i battiti normali.
- Con il worker fermo, lo scheduler accodava una nuova raccolta della stessa fonte a ogni giro.
- `/s/<uid>/` reindirizzava anche le bozze, rivelando lo slug e quindi il titolo di lavoro.
- `stop` non fermava i processi: il pidfile conteneva la subshell e non il processo vero. Ora si usano `setsid` e l'arresto del gruppo.
- Al manifesto dell'istantanea offline mancava la licenza di tre file.

## Seconda iterazione: revisione esterna (docs/revisione/)

**I sei difetti segnalati, corretti e coperti da prove** (`tests/test_revisione.py`):

| Difetto | Correzione |
|---|---|
| Metadati delle bozze pubblici prima dell'approvazione | Temi, entità, formato ed evidenza proposti stanno nella revisione (`Revision.meta`) e passano alla storia solo con la pubblicazione. |
| Rettifica dell'archivio dimostrativo in Oggi | Oggi, edizioni, «Dall'ultima visita» e rettifiche del giorno usano solo l'attualità; la pagina Rettifiche separa l'archivio dimostrativo. |
| Esclusi per quota che restano esclusi | Nuovo stato *rinviato*: rientra quando il documento cambia o quando si libera posto (tetto giornaliero per fonte), decade dopo 7 giorni. |
| Notizie diverse unite perché citano lo stesso dataset | Un link comune unisce solo se è l'annuncio di una fonte del registro o se i titoli descrivono lo stesso evento; altrimenti diventa un suggerimento «possibile stesso evento». |
| Codice pubblicato senza avviso | La firma del documento include i riferimenti a repository e DOI; compare un solo segnale «link al codice» e la storia torna in coda. |
| Una storia sparisce dall'edizione del giorno dopo un aggiornamento | L'edizione mostra la versione pubblicata quel giorno, con il rimando «aggiornata in seguito». |

Nel file originale del revisore `test_requeue` cerca ancora lo stato «escluso»: per scelta il documento oltre quota
ora è «rinviato», quindi quella prova fallisce sul nome dello stato. La versione nella suite mantiene le stesse
asserzioni sul comportamento (il documento aggiornato rientra fra i candidati).

**Quota e caricamento iniziale.** L'83,5% di «esclusi per quota» mescolava tre cose diverse. Ora sono distinti:
*archivio* (già vecchio alla prima raccolta, oltre `AINEWS_CANDIDATE_WINDOW_DAYS`), *rinviato* (oltre la capacità
di una raccolta), *escluso* (non pertinente), più lo *scarto* umano registrato sulla storia. `ricalcola_selezione` ha
riclassificato il database locale: 316 documenti in archivio, 22 rinviati, 34 candidate automatiche vecchie
archiviate e 3 non pertinenti scartate, senza toccare il lavoro fatto a mano.

**Selezione e misure.** Selezione del giorno (5–10), campione quotidiano di rinviati ed esclusi con giudizio e
indicazioni sulle soglie, pagina delle misure. Le voci della selezione si registrano (`ShortlistEntry`) per sapere
quante storie proposte arrivano davvero in pagina. I minuti di scrittura si misurano con l'ora di apertura del
modulo firmata dal server (massimo 45 minuti per salvataggio): è una stima prudente, non un cronometro.

**Identità visiva e lavagna interattiva.** La nuova versione usa fondo scuro, titoli in Fraunces,
corpo in Inter e accenti azzurri, verdi e gialli. Una preferenza salvata per il tema chiaro rimane valida.
La copertina mantiene il fondo nero in entrambe le modalità di lettura.

- In «Oggi» e nella pagina della storia il diagramma propone un nodo torico scelto per tema.
  È un esempio geometrico indipendente dai dati della storia. Il pulsante con il punto interrogativo
  spiega come si combinano i due movimenti. «Traccia» avvia il disegno, «Pausa» lo ferma, il cursore
  cambia il parametro della curva e «Ruota» modifica la prospettiva. Con movimento ridotto il comando
  «Passo» avanza di un dodicesimo del percorso alla volta. Senza JavaScript la pagina resta leggibile.
- Il titolo breve facoltativo viene usato in copertina. La pagina della storia mostra il titolo completo.
  Il filtro `title_em` evidenzia l'ultima parola quando è adatta al corsivo.
- «Dentro la notizia» mantiene tre colonne per la sintesi su desktop. I livelli più lunghi di «Oggi»
  usano una colonna centrale per evitare di risalire la pagina a ogni cambio di colonna.
- Le tre illustrazioni di «Impara» seguono i percorsi tramite lo slug. Per i futuri percorsi senza
  illustrazione dedicata è previsto un disegno generico in `templates/public/includes/path_diagram.html`.
- Sul telefono da 390 px con la storia su Gemini, il link alla fonte si trova a circa 414 px dall'alto
  su «Oggi» e 387 px nella storia. Le schermate attuali sono in `docs/schermate/lavagna/`.
  La versione precedente con il nodo viola è documentata in `docs/schermate/confronto/`.

**Redazione assistita.** Facoltativa e spenta per impostazione predefinita, perché ogni bozza costa. Usa la libreria
ufficiale Anthropic (extra `ai`), modello `claude-opus-5-5`, uscita strutturata con schema JSON e ripiego lato
server in caso di rifiuto. I documenti sono passati come dati delimitati e il sistema non ha strumenti: un testo
ostile può al massimo peggiorare una bozza, che resta da approvare. Le affermazioni senza citazione verificata
vengono scartate e il curatore vede quali. Non sono stati fatti test contro il servizio reale (nessuna credenziale in
questo ambiente): le prove usano un client finto. Limite attuale: l'assistente lavora sull'estratto raccolto, non sul
testo completo degli articoli; scaricare il testo completo richiede un controllo di robots.txt e delle condizioni
fonte per fonte.

## Terza iterazione: spiegazioni visive per ogni storia

Il revisore ha rifatto la grafica (lavagna scura, curva tridimensionale) e ha indicato il passo successivo: figure
specifiche di ciascuna notizia. Ho tenuto la sua grafica e aggiunto le **spiegazioni visive** (`Revision.explainer`,
`apps/public/explainers.py`, `templates/public/includes/explainer.html`).

- **Testo strutturato, non codice.** La redazione (o l'assistente) scrive righe «chiave: valore»; il sito valida,
  calcola e disegna. Niente JavaScript o SVG scritti a mano per storia: un formato piccolo si controlla, si confronta
  fra revisioni e non apre problemi di sicurezza (CSP senza script in linea).
- **Tre tipi** coprono gli esempi del revisore: perché un benchmark è significativo (`benchmark`), come si sviluppa
  una dimostrazione (`prova`), come funziona un sistema (`meccanismo`). Un tipo nuovo si aggiunge in un punto solo.
- **Numeri vincolati alle evidenze.** Valori, soglie e numero di problemi devono comparire nelle affermazioni con
  evidenza; gli altri numeri almeno nel testo della revisione. È lo stesso principio del controllo di coerenza fra
  i livelli: una figura non può introdurre un dato che il testo non sostiene.
- **Il calcolo del margine è della redazione e lo dice.** Errore standard di una proporzione e scarto entro
  2·√(SE₁²+SE₂²): è un ordine di grandezza (ignora per esempio che i due modelli rispondono alle stesse domande),
  utile per evitare di presentare come progresso una differenza piccola. La formula è scritta sotto la figura.
- **Leggibile ovunque.** Le etichette sono HTML; le parti grafiche sono tracce SVG in percentuale (come le barre
  già esistenti). Una prima versione tutta in SVG rendeva il testo a circa 8 px su un telefono da 360 px.
- **Parte completa, si anima a comando.** Chi non tocca nulla vede subito figura e conclusione; «Rivedi passo per
  passo» la costruisce un passo alla volta. In copertina si legge il passo corrente, gli altri restano disponibili ai
  lettori di schermo; senza JavaScript sono tutti scritti.
- **Dati.** Le due storie dimostrative hanno una spiegazione (AlphaProof: 28 punti, oro a 29; pass@k: 9 punti di
  scarto dentro un margine di circa 11,9 con 100 domande). Sulla storia reale su Gemini/Cogentic ho preparato una
  **bozza non pubblicata** con una spiegazione di tipo `prova`: va controllata e approvata dalla redazione.
- **Limiti.** Le figure sono schematiche: non sono animazioni del funzionamento interno di un modello. Una
  spiegazione proposta dall'assistente non è mai stata generata dal servizio reale (nessuna credenziale qui).
  Schermate in `docs/schermate/spiegazioni/` e `docs/schermate/*-spiegazione-*.png`.

## Quarta iterazione: fonti richieste e risonanza

**Fonti.** Latent Space/AINews e The AI Optimist sono automatiche dal feed RSS con estratto breve
(`Source.excerpt_chars` = 600), perché le condizioni di Substack (6 ottobre 2026) vietano scraping e copie di
porzioni significative; il feed è pubblico e consentito da robots.txt. Entrambe sono canali di segnalazione:
solidità 1, risalire all'originale. The Batch non ha feed e le condizioni di DeepLearning.AI concedono solo un uso
personale e non commerciale: è manuale come MIT Technology Review. Il feed `news.smol.ai/rss.xml` è fermo al 9
settembre 2026; AINews ora esce nel feed di Latent Space (`latent.space`, senza `www`: il `www` reindirizza a un
altro host e il client lo blocca per prudenza).

**Risonanza (`apps/newsroom/resonance.py`).** Le «ricondivisioni» e i «rimandi altrove» richiesti si misurano con
ciò che è pubblico e consentito: eco fra fonti indipendenti del registro (nessuna rete), punti e commenti di Hacker
News, voti di Hugging Face Daily Papers, crescita delle stelle GitHub. Le visualizzazioni non si possono
misurare in modo affidabile e non vengono inventate. Scelte:

- la risonanza è un quinto numero separato, non un pezzo del punteggio editoriale: *popolare* e *importante*
  restano distinti, e il curatore vede entrambi con i motivi;
- peso limitato nella selezione del giorno (4 punti per livello su una scala di 100), quindi una storia molto
  discussa ma poco solida non scavalca da sola una ricerca verificata, e viene marcata «molto discussa, poco
  verificata»;
- l'eco conta i *gruppi di origine*, non i documenti: dieci post di Hacker News sono un'eco sola, e la fonte
  della storia non conta come eco di sé stessa;
- il recupero dei rinviati per risonanza ha un tetto (5 al giorno), così la capacità resta un filtro;
- soglie iniziali scelte a mano (Hacker News 50/200 punti, Hugging Face 20/80 voti, GitHub 50/300 stelle al
  giorno): vanno tarate con il campione quotidiano già presente.

Prima misura sul database locale (26 dicembre 2026): 24 storie, 38 richieste in 25 secondi, una sola storia con
risonanza (release vLLM 0.36.0, 108 punti su Hacker News). L'eco interna oggi trova una sola chiave ripresa da due
gruppi: con 17 fonti automatiche le sovrapposizioni sono rare e i link nel feed di Latent Space sono soprattutto
profili. Il segnale diventa utile con più fonti che puntano agli originali (riviste, conferenze, altre newsletter).

## Quinta iterazione: riviste e conferenze

- **Attive:** JMLR, JAIR e PMLR (nuovi volumi di atti). Accesso aperto, feed pubblici consentiti da robots.txt;
  conserviamo titolo, autori, link ed estratto di 600 caratteri, nessun PDF.
- **Revisione paritaria come categoria a sé.** Nuovi tipi di documento `articolo` (rivista) e `atti` (volume di
  conferenza): stato delle evidenze «Pubblicato con revisione paritaria», solidità 3 (sopra i preprint, sotto una
  release verificabile o una replica), formato paper, affermazione iniziale «pubblicato … dopo revisione
  paritaria». Un volume di atti ha novità 2: molti lavori circolavano già come preprint.
- **Feed senza data.** JMLR indica solo l'anno e PMLR nessuna data. Regola generale nuova: un elemento senza data
  già presente alla *prima* raccolta di una fonte è arretrato e va in archivio; dopo, vale la data del primo
  rilevamento. Senza questa regola 627 elementi storici sarebbero finiti fra i rinviati.
- **PMLR:** il feed intitola i volumi «v362»; il titolo diventa il nome della conferenza dalla descrizione. I volumi
  sono esentati dal filtro sui temi (un volume di atti di ML è pertinente per definizione).
- **Rifiuti rispettati.** Nature Machine Intelligence (503 al nostro programma, anche su robots.txt) e l'API di
  OpenReview (verifica anti-bot) restano candidate: servono accessi autorizzati. ACL Anthology e NeurIPS non hanno
  feed: manuali.
- Prima raccolta locale: JMLR 291 elementi (160 archivio, 131 esclusi dal filtro sui temi), JAIR 10, PMLR 336, tutti
  in archivio come previsto. Le novità compariranno dalle prossime raccolte.

## Sesta iterazione: affidabilità della risonanza e livelli di evidenza (26 dicembre 2026)

Risposta a `docs/revisione/RISPOSTA_RISONANZA.md`. Le 12 prove del revisore erano tutte rosse sulla versione
precedente. Ora passano, sia dal file originale sia in `tests/test_revisione_risonanza.py`. Confronto sui dati in
`docs/misure/CONFRONTO.md`.

**Approvazione.** Una fonte che smentisce non sblocca più un'affermazione. Per ogni affermazione che si basa su una
segnalazione serve una fonte non di segnalazione con ruolo «primaria» o «conferma» e posizione «supporta».
«Ripresa» e «contesto» non bastano. Ruolo e posizione devono essere coerenti: la contestazione contesta, le altre
fonti no. Una smentita resta visibile e produce un avviso. Il modulo di redazione mostra e gestisce tutte le
evidenze, non solo la prima, e ha il campo «posizione». Test: `tests/test_evidenze.py`.

**Attribuzione.** Le chiavi distinguono la release dal progetto (`release:…@tag`, `repo:…`). Hacker News si abbina
per chiave esatta dell'indirizzo normalizzato, mai per sottostringa, e scarta le discussioni anteriori al
documento di più di un giorno. Si conservano indirizzo trovato e data. Le stelle di GitHub si misurano sul
progetto, e la crescita porta il collegamento del repository da cui viene. Le 4 misure di Hacker News salvate
prima (non verificabili) sono invalidate, non cancellate, dalla migrazione `sources/0005`. La stessa migrazione
azzera la data di misura delle storie coinvolte, così il giro successivo le rimisura invece di rileggere i
vecchi valori.

**Copertura e tempo.** Le storie sospese entrano nel calcolo, ma sospensione e blocco restano. L'indice dell'eco
esclude archivio, recupero storico e documenti pubblicati prima della finestra. I link tolti dalla fonte
spariscono dal documento: la versione registra `link_rimossi`. Fuori dalla finestra la risonanza si azzera, e il
bonus vale solo se la misura ha meno di 24 ore (`valid_hours`). Ogni misura registra il suo esito: trovato,
nessun riscontro, errore o non applicabile. «Ignorata» richiede una misura completa. La Redazione mostra data e
copertura.

**Robustezza.** `Signal.key` è un testo senza limite: niente errori PostgreSQL e niente collisioni per
troncamento. Ogni misura e ogni storia sono isolate: un errore non ferma il giro.

**Soglia dell'eco abbassata.** Il livello alto dell'eco ora scatta con 3 gruppi indipendenti invece di 4.
DeepMind e Google Research sono lo stesso gruppo, e sui dati reali 3 gruppi sulla stessa chiave sono già rari.

**Due corsie nella selezione.** È la regola che traduce la richiesta «importanza prima della popolarità». Metà dei
posti nuovi va al solo valore editoriale e la popolarità non può toglierli. La risonanza ordina solo gli altri.
Nuovo avviso *possibile svolta da verificare* (novità + impatto ≥ 7, solidità ≤ 2).

**Riviste.**
- JMLR, JAIR e PMLR non passano più dal filtro a parole chiave: 25 su 25 esclusi campionati erano lavori di
  machine learning. I 134 già esclusi sono andati in archivio, perché arretrato della prima raccolta, con
  `ricalcola_selezione --solo-riviste`.
- Il volume PMLR ha uno stato suo («Volume di atti di conferenza pubblicato») e solidità 2 invece di 3: attesta il
  volume, non valuta il singolo lavoro.
- Un ritocco cosmetico a un articolo archiviato (punteggiatura, spazi, maiuscole, anche con il taglio
  dell'estratto spostato) lascia l'articolo in archivio. Un cambiamento sostanziale lo fa rientrare, e il motivo
  resta scritto nella versione e nel motivo della storia.

**Lingue.**
- `bootstrap` accoda la traduzione quando cambiano i testi pubblici del registro.
- Le note delle sei fonti nuove sono scritte a mano nelle quattro lingue, perché la traduzione automatica ne
  cambiava il senso. Sono corrette anche sette note spagnole che traducevano «feed» con «alimentación» o
  «pienso».
- I test ripristinano la lingua dopo ogni prova, perché `reverse()` fuori da una richiesta usa la lingua attiva.

**Misura.** `manage.py misura_selezione` salva in `docs/misure/` il flusso dei documenti, la copertura, il giudizio
su ogni abbinamento, la selezione con e senza risonanza e i rischi. È lo stesso codice prima e dopo.

**Lasciato per la taratura.**
- Una sola piattaforma vale al massimo 2 punti di risonanza: 1.987 punti su Hacker News con solidità 1 non fanno
  scattare l'avviso.
- Il punteggio preliminare delle istituzioni è troppo alto: il concorso ISLP per poster statistici è secondo in
  selezione.
- Un articolo di *Science* arrivato da Hacker News resta con solidità 1: proposta in `CONFRONTO.md`.

## Settima iterazione: pubblicazione dei fatti, qualità dei dati, originali e valutazione (26 dicembre 2026)

Risposta a `docs/revisione/REVISIONE_SESTA_ITERAZIONE.md`. Sulla versione precedente 13 delle 15 prove del
revisore fallivano; ora passano tutte, dal file originale e in `tests/test_revisione_sesta.py`, insieme alle 12
della revisione precedente. Altri casi in `tests/test_affidabilita.py` e `tests/test_originali_e_valutazione.py`.

**Pubblicazione dei fatti** (`services.claim_problems`).
- Regole per tipo di affermazione: un fatto (o misura indipendente) richiede una fonte originale che lo sostiene,
  con ruolo «primaria» o «conferma»; una dichiarazione attribuita accetta anche la «ripresa» della stessa origine;
  stima, interpretazione e scenario richiedono almeno un'evidenza che sostiene o chiarisce. Le segnalazioni
  (newsletter, social, interviste, aggregatori) non bastano mai da sole e le smentite non fondano nulla.
- La stima è trattata come ragionamento e non come dichiarazione: nell'archivio dimostrativo c'è una stima della
  redazione sostenuta da un documento di contesto, ed è un uso legittimo.
- Togliere dal modulo l'ultima evidenza a favore è consentito: la bozza si salva, la pubblicazione si blocca.
- `controlla_affermazioni` (sola lettura) applica le stesse regole a quanto è pubblicato: 7 revisioni,
  22 affermazioni, 0 errori e 0 avvisi; con le revisioni superate 12 e 37, sempre 0 e 0.

**Risonanza e raccolta.**
- Scadenza per osservazione: ogni dato vale 24 ore dall'ora in cui è stato misurato, per piattaforma e oggetto; la
  serie GitHub resta per calcolare la crescita; un errore non rinnova la data della misura.
- Quattro situazioni distinte nella Redazione: trovato sotto soglia, nessun riscontro, misura incompleta, dato
  scaduto. Le 5 storie reali che dicevano «nessuna ripresa» con punti su Hacker News ora mostrano i punti.
- Link aggiornati anche a testo invariato; ripristino A→B→A della versione già nota, idempotente.
- Ritocco cosmetico: titoli e sommari devono avere gli stessi numeri, segni, percentuali e negazioni; la
  tolleranza sulla coda vale solo se entrambe le versioni sono state troncate (`estratto_troncato`, registrato).
- Identità della storia: documento fondatore più ruoli originale, ripresa e copertura; i documenti di contesto non
  sono identità. arXiv solo da host e percorso (non da `?ref=`).
- Abbinamenti: nessuna autocertificazione; il giudizio ricostruisce le chiavi ammesse dal documento e registra
  segnale, indirizzo, ora e motivo; l'eco è indicizzata per ID del documento che cita.
- **Decisione sulle date di Hacker News**: con un orario preciso si scartano le discussioni anteriori al
  documento (10 minuti di tolleranza); con la sola data si accetta tutto il giorno e si dichiara la data incerta
  (`data_documento`); una data mancante resta riconoscibile.
- Coda di misura: prima le mai misurate, poi le più vecchie, 30 per giro; visibile in «Misure».
- Nuovo avviso *picco su una sola piattaforma*, separato dal bonus. *Possibile svolta* vale solo dopo il punteggio
  del curatore: con i punteggi automatici novità e impatto arrivano al massimo a 3 + 3.

**Riproducibilità.** `misura_selezione --istante … --ricalcola-risonanza` su una copia ripristinata; ogni JSON
porta l'impronta del codice e degli ingressi (documenti, versioni, segnali) e conta gli arrivi successivi a parte.
`confronta_misure` genera le tabelle dai JSON. `scripts/local.sh restore` in un database di prova ora lo ricrea
vuoto: prima restavano le tabelle più recenti del backup e la migrazione falliva. `CONFRONTO.md` è corretto
(1.170 contro 1.174; 3 articoli JAIR con data). Campione JMLR riproducibile con `campione_documenti`. Il confronto della settima
iterazione usa il backup `backup/ainews-20261226T180448Z.dump`, l'istante 2026-12-26T18:04:48Z e due database
(`ainews_confronto_v6`, `ainews_confronto_v7`); il codice v6 misurato è conservato, senza `.env`, in
`backup/codice-v6-20261226.tar.gz` (impronta 46bead0df70a), quello v7 ha impronta 48f6e387bcbe.

**DOI.** Un DOI finiva nella query dell'editore (`10.1126/science.ael6556?referrer=…`): ora si ferma a `?`, `#`
e `&`, e la migrazione `sources/0006` ripulisce i DOI già salvati conservando il valore originale.

**Originali scientifici** (anticipati rispetto al documento del revisore, su richiesta del curatore).
- Proposte da DOI e arXiv trovati nell'indirizzo, nei link o negli identificativi dichiarati; i link di una
  bibliografia (più di due lavori) e i DOI citati nel testo non diventano proposte.
- Crossref: accesso pubblico senza registrazione né email (le condizioni lo consentono; i metadati sono
  liberamente riutilizzabili, gli abstract possono avere diritti di editori o autori e non si salvano).
  Cache di 30 giorni, una richiesta al secondo. arXiv: prima i documenti già raccolti, poi l'API con l'eccezione
  documentata, una richiesta ogni 3 secondi.
- Pubblicazione, segnalazione e acquisizione separate; avvisi per titoli diversi, rettifiche, conflitti, versione
  pubblicata dichiarata da arXiv. Conferma e rifiuto sono del curatore, registrati, e non cambiano solidità né
  pubblicazione.
- Sui dati reali: 4 proposte su 3 storie, 4 richieste esterne. Storia 78: *Science*, articolo del 24/12/2026,
  segnalato su Hacker News il 26/12 alle 06:21 UTC, acquisito alle 14:55 UTC; nessun avviso. Storie 27 e 74:
  titoli lontani dalla storia, segnalati come probabili lavori citati.

**Centralità dell'IA.** Per le fonti generaliste: tema (nel titolo), applicazione (più riferimenti, già
all'inizio) o menzione accessoria (un riferimento a metà o in fondo). Nella menzione l'impatto vale 1. Sui dati:
cambia solo il concorso ISLP (71,3 → 58,8, dal 2° al 6° posto). Le pagine AgID sull'IA restano «tema»: sono
webinar, quindi tema centrale ma evento minore; il tipo di evento è una dimensione diversa, non ancora misurata.
`ricalcola_punteggi` applica la regola alle storie aperte senza toccare quelle valutate dal curatore.

**Valutazione alla cieca.** Pagina «Valutazione alla cieca» e `valuta_selezione`: Precision@8 per configurazione,
casi meritevoli per gruppo e fonte, storie in una sola configurazione, ore dalla pubblicazione alla raccolta e
dalla raccolta alla selezione; diversità e ridondanza degli otto anche nella misura. Nessun giudizio ancora: i
numeri arriveranno dopo una settimana di uso.

**Invariati, come chiesto:** peso della risonanza, numero di fonti, fonti manuali o in attesa di autorizzazione,
decisioni manuali, bozze e revisioni pubblicate (la bozza Gemini/Cogentic è intatta).

## Seguito della revisione della settima iterazione (27 dicembre 2026)

Risposta alle «Indicazioni al prossimo sviluppatore» di `docs/revisione/REVISIONE_SETTIMA_ITERAZIONE.md`. Prove in
`tests/test_seguito_settima.py`.

1. **Ripristino.** Il database va sempre indicato: omettere il nome non vuol più dire «quello in uso». Il database
   in uso si sovrascrive solo con `--sostituisci`, a sito, worker e scheduler fermi, e dopo una copia di sicurezza
   automatica (`backup/prima-del-ripristino-….dump`). Provati i tre rifiuti (nessun nome, nome senza flag, flag con
   il sito acceso); la sovrascrittura effettiva del database in uso non è stata provata, perché richiede di
   fermare il sito.
2. **Campione e versioni.** L'elenco della valutazione alla cieca si salva nel database alla prima apertura della
   giornata (`BlindSample`), uguale per tutti i revisori e le sessioni; due aperture contemporanee producono lo
   stesso elenco. Ogni segnale esterno registra la versione del documento misurata (`Signal.document_version`):
   il giudizio usa i repository di quella versione e il rapporto dice se il documento è cambiato dopo. Le 39
   misure precedenti restano senza versione e sono indicate così.
3. **Originali confermati.** `follow_confirmed` ricontrolla ogni settimana i DOI confermati: una rettifica o una
   revoca nuova diventa un segnale di aggiornamento sulla storia (con «rivedere subito» per revoche e avvisi gravi)
   e un avviso sul collegamento; decisione e nota del curatore non cambiano, un errore di rete non cambia nulla.
   Se nessun documento della storia contiene più l'identificativo, il collegamento lo dice; se era confermato
   nasce un segnale «la fonte non cita più l'originale confermato». Attivo nel giro quotidiano solo con
   `AINEWS_ORIGINALS_NETWORK=true`, come la lettura dei registri.
   **Correzione a una modifica della revisione:** `propose()` escludeva tutti i documenti di contesto, ma il
   documento fondatore di una segnalazione (Hacker News, newsletter) ha ruolo «contesto» ed è proprio il rimando
   all'originale: una nuova storia come la 78 (*Science*) non avrebbe più avuto proposte, e il controllo delle
   citazioni scomparse l'avrebbe segnalata per errore. Ora il contesto aggiunto in seguito non propone nulla, il
   fondatore sì (la stessa regola dell'identità della storia).
4. **Pesi della popolarità.** Nessun cambiamento: servono prima sette giorni di giudizi alla cieca completi.
5. **Pacchetti social.** Tempi di generazione e dimensione registrati per lingua (`tempi.json`; edizione italiana
   della storia Cogentic: 0,9 secondi di rendering, circa 2 con l'avvio di Chromium, 1,3 MB). Rotazione
   settimanale (`rotate_social`): restano sempre i pacchetti della versione pubblicata; quelli superati per 30
   giorni, poi si cancellano. Dominio HTTPS, profili ufficiali, riuso degli estratti e flusso delle rettifiche
   social restano decisioni del curatore prima dell'apertura.

**Nota.** Formattando la cartella dei test, `ruff format` aveva spostato il `# noqa` di una firma in
`tests/test_lettura.py`: rimesso sulla riga giusta, il controllo statico passa.

## Prima consegna della roadmap «Capire l'IA» (27 dicembre 2026)

Risposta al messaggio operativo di `docs/ROADMAP-CAPIRE-IA.md`. Prove in `tests/test_capire_oggi.py` (16) e
`tests/test_browser_capire.py` (4).

1. **Che cosa blocca ogni proposta** (`apps/newsroom/readiness.py`). Riusa `validate_revision` senza
   `sensitive_ack`: la conferma della verifica rafforzata non è più data per scontata nella vista. Quattro gruppi
   che possono valere insieme. `_ready()` resta com'era, perché le misure storiche lo usano. Sui dati reali dello
   stesso giorno, le 8 proposte sono tutte «da scrivere» (sei campi vuoti nelle schede automatiche), 5 chiedono
   anche la verifica rafforzata, nessuna manca dell'originale e nessuna è pronta.
2. **Dossier di preparazione** (`apps/newsroom/preparation.py`): parte da `assistant.build_dossier`, senza
   chiamate esterne. Dichiara sempre che abbiamo solo estratti.
3. **Edizione del giorno** (`EditionDay`): l'unico modo onesto per dire «edizione chiusa» è che una persona la
   chiuda. Ai lettori arriva solo lo stato, mai i titoli in esame né quanti sono.
4. **Lettura rapida**: i tre campi nuovi stanno nella revisione (`CONTENT_FIELDS`), quindi sono immutabili dopo la
   pubblicazione e attraversano i controlli sui numeri. Le revisioni già pubblicate non li hanno. La storia Cogentic
   usa quindi il sommario e la prima frase di «Cosa resta incerto», e non la domanda d'esempio del revisore. Per
   aggiungerla serve una nuova revisione minore, ma la bozza 84 è aperta e resta del curatore. Le traduzioni sono
   per paragrafo: si traduce il paragrafo intero e poi si prende la prima frase.
5. **Dossier per domande** (`Question`, `QuestionVersion`, `QuestionEvidence`, `QuestionReview`). Le prove sono
   `Claim` di revisioni pubblicate o superate: la risposta eredita la tracciabilità fino al documento. La revisione
   del dossier si apre per segnale (`post_save` su `StoryDocument` e `UpdateSignal`) e alla pubblicazione di una
   revisione. Le scadenze usano `Milestone`, che però richiede un'entità: per Cogentic non ne ho create, perché
   sarebbero pubbliche nella pagina dell'entità.
6. **Testata al 200% sul telefono**: gli strumenti andavano oltre il bordo a 360 px (difetto precedente, trovato dalla
   nuova prova). Ora vanno a capo.
7. **Incidente.** Volevo pubblicare il dossier Lean in una copia del database (`ainews_prova`) per le schermate.
   Ho usato `POSTGRES_DB=ainews_prova scripts/local.sh manage …`, ma lo script rilegge `.env` e il comando ha scritto
   sul database principale. La versione 1 del dossier risulta così pubblicata sul sito locale, alle 12:11 UTC del 27
   dicembre, dall'account tecnico `approvazione-simulata` (voce 188 del registro, azione `dossier_pubblicato`). Il
   contenuto viene solo dalla revisione pubblicata 48, ma la decisione spettava al curatore. L'ho ritirata
   subito dopo: la versione torna bozza, il registro conserva la voce 188 e ne aggiunge una `dossier_ritirato`,
   l'account tecnico è disattivato (non cancellato, per non perdere la traccia). La copia giusta è stata poi creata caricando `.env` a mano e controllando il nome del
   database prima di scrivere. Il README ora avverte del comportamento di `scripts/local.sh manage`.
8. **Misura dei tempi** (`tempi_redazione`): l'osservato riporta solo ciò che il database registra, cioè nessuna
   sessione di scrittura con tempo registrato e zero giudizi alla cieca. Il simulato conta pagine e millisecondi
   del server in una transazione annullata e non è tempo umano.
9. **Prova del revisore già nota**: `docs/revisione/prove_regressione.py::test_requeue` cerca ancora lo stato
   «escluso» per la quota, che dalla seconda iterazione si chiama «rinviato» (vedi sopra). Le altre 5 passano.

## Direzione creativa, voce, strategia, ricerca e controllo (28 dicembre 2026)

Cinque guide applicate in quest'ordine: direzione creativa, voce, strategia dei contenuti, ricerca, controllo
editoriale. Ognuna usa le scelte della precedente. I documenti sono in `docs/editoriale/`; prove in
`tests/test_voce_qa.py` (20).

1. **Le regole che si possono verificare stanno nel codice** (`apps/newsroom/qa.py`), una volta sola: danno gli avvisi
   in Redazione, istruiscono l'assistente e alimentano `controllo_editoriale`. Sono avvisi, mai blocchi: riconoscono
   parole, non significati. Il testo fra virgolette non viene giudicato.
2. **Nessun contenuto pubblicato è stato cambiato.** La storia Cogentic (revisione 48) ha due errori di fatto: la
   rettifica è nella bozza 84. La bozza 106 attribuisce al produttore il risultato di AlphaProof. Entrambe si fermano
   alla verifica rafforzata, che solo una persona può confermare.
3. **La revisione 48 non risulta riletta da una persona**: scheda, punteggi e pubblicazione sono nello stesso secondo,
   durante la prova automatica della prima consegna. Va riletta.
4. **Dossier per domanda**: erano nella sitemap ma `noindex`. Ora si indicizza la versione attuale.
5. **`llms.txt`**: Google dichiara di non usarlo. Resta perché spiega le etichette di certezza a chi cita.
6. **robots.txt**: esclusi GPTBot, ClaudeBot e Google-Extended, ammessi i programmi che citano nelle risposte.
   `AINEWS_AI_TRAINING=true` annulla la scelta.
7. **Assistente**: compila anche domanda, risposta breve e limite. Se un testo supera il campo resta vuoto: tagliarlo
   potrebbe togliere proprio il limite. È sempre spento.
8. **Popolarità**: la pagina sul metodo ora spiega come incide sulla selezione. I pesi non sono cambiati.
9. **Traduzioni**: riletti tutti i testi dell'interfaccia, circa 300 per lingua corretti a mano. Copia precedente in `backup/locales-20261228/`.
   Secondo giro lo stesso giorno: il primo aveva saltato etichette brevi, biblioteca, schede delle fonti e la storia AlphaProof pubblicata (circa 200 testi per lingua, copia in `backup/locales-20261228-secondo-giro/`). Una prova automatica controlla che nomi propri e numeri restino nelle traduzioni. Restano automatici gli esempi sintetici non pubblici.
10. **Dossier**: «Questa è la prova» diventa «Su che cosa si basa» (migrazione 0014, sola etichetta). Aperte in
    Redazione le altre due domande della roadmap, senza risposta e non pubbliche.
11. **Copertine** in 16:9, 4:3 e 1:1 per l'attualità, generate con i pacchetti social locali, e **firma** facoltativa.
12. **Pagina non trovata** (`templates/404.html`): mancava, usciva il testo predefinito in inglese.

Non misurato: visibilità nei motori e negli assistenti (il sito non è pubblico), volumi di ricerca, concorrenti,
tempi reali di scrittura, comprensione dei lettori.

## Che cosa funziona in locale e che cosa richiede un servizio sempre acceso

| Funziona sul computer locale | Richiede un servizio sempre acceso |
|---|---|
| Raccolta periodica finché il computer è acceso, anche con browser e terminale chiusi (`start` o unità systemd utente) | Raccolta continua anche a computer spento |
| Garanzia di un controllo ogni 24 ore: al riavvio le fonti scadute vengono riprese subito | Garanzia ininterrotta ogni 24 ore e allarmi inviati a qualcuno (oggi sono visibili in console e con `check_health`) |
| Redazione, pubblicazione, RSS e ricerca su `127.0.0.1` | Sito raggiungibile da Internet con HTTPS, dominio e proxy |
| Backup manuale con `scripts/local.sh backup` | Backup automatici fuori dalla macchina, con ripristino provato periodicamente |

## Lavoro restante per la produzione

1. Scegliere hosting e dominio (VPS piccolo con Docker Compose, o PaaS con PostgreSQL gestito). È a pagamento: serve una vostra decisione.
2. Collaudare `compose.yaml` su una macchina con Docker; mettere un proxy HTTPS davanti (Caddy o simile).
3. Attivare HSTS con `includeSubDomains` e `preload` solo dopo aver deciso il dominio: sono gli unici due avvisi di `check --deploy`.
4. Backup giornalieri cifrati fuori sede e una prova di ripristino al mese.
5. Notifiche degli allarmi (posta o messaggi) a una persona di turno.
6. Leggere le condizioni di OpenAI e del Post; valutare altre fonti italiane con licenza chiara.
7. Due account distinti per chi scrive e chi approva, se la redazione cresce. Oggi la stessa persona può fare entrambe le cose.
8. Monitorare la precisione delle schede automatiche e le notizie importanti rimaste fuori.
9. Provare l'assistente su una decina di storie reali, confrontando le bozze con quelle scritte a mano, prima di
   accendere la preparazione quotidiana (`AINEWS_ASSISTANT_DAILY`).
10. Testo completo dei documenti per l'assistente, fonte per fonte, nel rispetto di robots.txt e delle condizioni.

## Proposte su ainews.md (non modificato)

- **arXiv RSS «ogni 6 ore»**: il feed si aggiorna una volta al giorno, dopo l'annuncio serale, e nei fine settimana e
  nelle festività resta valido ma vuoto (così era il 26 dicembre). Basta un controllo al giorno dopo l'annuncio.
  Si è mantenuto 6 ore, che non fa danni.
- **Ricerca mirata via API arXiv**: la specifica non dice nulla su robots.txt di `export.arxiv.org`. Proporrei di
  scrivere esplicitamente la regola «API documentata con condizioni proprie = eccezione dichiarata e pubblica».
- **MIT Technology Review e Il Post** sono elencati come fonti da controllare ogni 2 ore, ma le loro condizioni
  oggi non lo consentono, o non lo chiariscono. Suggerirei di spostarli fra le fonti «da verificare» e di
  indicare The Conversation o una testata con licenza aperta.
- **AlphaProof (sezione con l'esempio)**: l'articolo su *Nature* è citato con la data indicata dal post di
  DeepMind (12 novembre 2025); la pagina di Nature non era raggiungibile durante la verifica. Va ricontrollata
  prima di usarla come riferimento pubblico definitivo.
- **Release Lean «per_page=5»**: per non perdere release durante pause lunghe si è usato `per_page=10`, con
  paginazione per il recupero storico.


## 27 dicembre 2026 · Identità, lettura e automazione

Il [rapporto di verifica](revisione/REVISIONE_SETTIMA_ITERAZIONE.md) descrive le correzioni alla settima iterazione. Lo [studio](brand/STUDIO.md) collega tipografia, figure e recupero attivo alle fonti. I pacchetti social sono generati localmente per le sole revisioni di attualità pubblicate. Il video di esempio è preparato a parte. Restano manuali le decisioni editoriali, il controllo dei materiali e la diffusione esterna.

Per il ripristino su una destinazione di prova esistente è stato introdotto il flag esplicito `--sostituisci`. Senza nome di destinazione il comando continua a operare sul database principale.

**Traduttore locale (28 dicembre 2026).** `scripts/traduci.py` riscriveva i cataloghi con i soli testi pubblici e
avrebbe tolto le traduzioni a mano delle bozze alla prima approvazione. Ora aggiunge e non toglie mai
(`tests/test_traduttore.py`). I nomi delle fonti non passano dal traduttore: quelli con una parte in italiano sono tradotti a mano.


## 28 dicembre 2026 · Selezione automatica e gestione delle eccezioni

Il curatore ha richiesto la pubblicazione autonoma periodica. La precedente richiesta di approvazione umana per ogni storia è superata per le schede ammesse dalla [politica di pubblicazione automatica](PUBBLICAZIONE-AUTOMATICA.md). Il flusso di rettifica resta disponibile. Il sistema non usa l’identità di un curatore per le decisioni automatiche. I profili di fonte richiedono abilitazione esplicita e sono confrontati con il registro. Il ciclo registra i motivi delle decisioni, rispetta i limiti su 24 ore e conserva gli arresti richiesti in Redazione. Una storia sospesa è esclusa anche dal suo URL diretto e dal feed.

La preferenza per il tema chiaro si applica alla testata, alla copertina, alle pagine interne e ai controlli. Le figure restano su un pannello scuro per preservare il contrasto dei tratti luminosi. Le prove nel browser controllano anche i colori effettivamente calcolati e la persistenza dopo navigazione.


## 28 dicembre 2026 · Prima pagina per chi legge e redazione a cinque agenti

- **Interesse per chi legge.** Il punteggio premiava vLLM v0.36.0 perché è nuovo e verificabile, ma non dice nulla a chi
  non sviluppa. Un quinto voto, separato dai quattro, decide posizione e durata in prima pagina. Sotto 2 su 4 la notizia va
  in una sezione per specialisti. Il punteggio e le sue soglie non cambiano.
- **Eccezione al brief sulle storie «per riempire».** Il [brief](editoriale/BRIEF.md) esclude storie pubblicate per riempire
  la pagina. Chi dirige il progetto ha chiesto un minimo di storie sempre in vista. L'eccezione è limitata: non si abbassa
  nessuna soglia di pubblicazione, si tengono più a lungo storie già approvate, con data ed etichetta. Minimo 6, al massimo 45
  giorni.
- **Archivio storico in «Oggi».** Finora ne era escluso. Ora può completare una pagina povera con due storie al massimo,
  etichettate «Dall'archivio» e con l'anno. Gli esempi sintetici restano fuori, come dal feed.
- **Pagina corta, percorsi di studio.** Se le storie sono meno di 6, «Oggi» mostra i percorsi di «Impara» invece di
  allargare la selezione.
- **Niente testo doppio.** Quando «In breve» ripete le tre schede della storia, la pagina non lo stampa una seconda volta.
- **Modello locale e aperto.** I cinque agenti usano un modello che gira sul computer, perché i servizi a pagamento non sono
  autorizzati. È più lento e scrive peggio di un modello grande: per questo numeri, nomi, ortografia, attribuzione e
  citazioni li controllano regole fisse, e non il modello. Vedi [Redazione automatica](REDAZIONE-AUTOMATICA.md).
- **Temi delicati.** Gli agenti preparano la bozza, una persona decide. La verifica rafforzata non si può delegare.
- **Controlli della finestra temporale.** «Solo le ultime 24 ore» e «Solo gli ultimi 7 giorni» sono in fondo alla pagina, dopo
  «Hai finito»: servono a chi vuole restringere, non a chi arriva.


## 30 dicembre 2026 · Dopo il primo giro completo degli agenti

- **Una frase alla volta.** Davanti a venti righe insieme il modello locale dava a tutte lo stesso voto: 0 sostenute su 27,
  0 su 16, 0 su 17. Con una domanda per frase i giudizi tornano a distinguere. Il motore a pagamento conserva l'elenco intero.
- **Si ripara, non si riscrive.** Se il Critico respinge un campo si riscrive solo quello, partendo dai fatti già legati alla
  fonte. Una frase rimasta identica conserva il rifiuto: chiedere di nuovo non basta a promuoverla.
- **Temi esclusi.** Suicidio, autolesionismo, abusi, omicidi e disturbi alimentari non ricevono nemmeno una bozza. La prima
  notizia scelta riguardava la morte di una persona reale: è un testo che spetta a una persona.
- **Calcoli del modello.** Percentuali e multipli («triplicato») valgono solo se la fonte li scrive.
- **Traduttore.** I titoli originali in inglese si citano come sono. Un testo che perde un nome, un numero o un titolo non
  viene salvato.
