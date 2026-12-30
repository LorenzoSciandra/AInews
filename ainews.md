# AI News · Specifica di prodotto e di sviluppo

**Nome di lavoro** AI News · **Prima edizione** 26 dicembre 2026 · **Lingua iniziale** italiano, con fonti internazionali in lingua originale.

> Essere segnale nel rumore. Quando chiudo la pagina devo saper dire che cosa è cambiato, perché mi riguarda, quanto è solida la notizia e dove posso verificarla o imparare di più.

Il sito deve essere utile ogni giorno a chi fa ricerca e comprensibile anche a chi vuole capire che cosa accadrà al suo lavoro. La scelta decisiva è raccontare **uno stesso evento a più profondità**, conservando fonti, dati e incertezze mentre cambia il linguaggio. L'altra è dare al lettore un punto in cui fermarsi. Se oggi non è successo nulla di rilevante per lui, dirglielo.

Questo documento descrive la visione completa e delimita una prima versione funzionante (MVP). Stack, soglie, frequenze precise, nome e direzione grafica sono proposte modificabili. Sono requisiti centrali la facilità di lettura, la selezione motivata, la tracciabilità delle fonti, i filtri indipendenti e il controllo automatico delle fonti attive almeno ogni giorno.

## 1. Tre persone, una redazione

| Chi apre il sito | Domanda concreta | Quando il sito ha funzionato |
|---|---|---|
| Dottorando in data science, formazione informatica | «Fra i modelli e i paper usciti da ieri, cosa merita un pomeriggio di prove?» | In due minuti individua un risultato, controlla il protocollo, trova paper, codice, pesi e licenza se disponibili. |
| Matematico interessato a Lean, dimostrazioni automatiche e AGI | «Quale parte è stata effettivamente dimostrata? Posso studiare il metodo?» | Distingue la congettura dal teorema formalizzato, verifica quale codice è disponibile e trova un percorso di studio. |
| Persona senza formazione tecnica | «Cosa cambierà nelle attività che svolgo? Che cosa posso imparare già oggi?» | Capisce un caso concreto, distingue una previsione da un dato osservato e trova un esercizio o un corso accessibile. |

La stessa persona può volere una spiegazione semplice di una norma e tutti i dettagli tecnici di un esperimento. Nessun test iniziale, account obbligatorio o classificazione permanente del lettore.

**Obiettivi di prodotto**

- Con **30 secondi** a disposizione, individuare il cambiamento principale e il suo limite più importante.
- Con **3 minuti**, comprenderne meccanismo, contesto e possibili conseguenze per sé.
- Con **30 minuti**, poter leggere l'originale, ripercorrere il metodo o iniziare a studiare.
- Dopo una settimana di assenza, ritrovare le sole novità sostanziali su temi, modelli e progetti seguiti.
- Conservare memoria di ciò che era stato promesso e di quello che è poi successo, comprese le smentite.

La copertura ambisce a essere ampia. Nessun insieme finito di fonti garantisce di coprire tutto il web. Rendere pubblici perimetro, lacune e stato di aggiornamento. Evitare classifiche basate sui clic, quote di pubblicazione giornaliere e scorrimento infinito.

## 2. Che cosa raccogliere

| Ambito | Domande alle quali rispondere | Dati da raccogliere se disponibili |
|---|---|---|
| Modelli, agenti, multimodalità e strumenti | Cosa posso fare oggi che prima non potevo fare? | Versione, disponibilità per paese, API o pesi, licenza, lingua italiana, costi e data, latenza, hardware, limiti. |
| Benchmark e valutazioni | Il confronto è equo? Si generalizza al mio compito? | Dataset e versione, split, metrica e verso, baseline, budget di calcolo, tentativi, strumenti, incertezza, contaminazione, esecutore del test. |
| Paper, dati e metodi | Quale ipotesi cambia? Vale la pena replicare? | Domanda, risultato, confronto, limiti, stato di revisione, versioni, dati, codice, repliche e risultati negativi. |
| Matematica e ragionamento | Il risultato riguarda una gara, un lemma o un problema aperto? | Enunciato, traduzione umana o automatica, Lean e mathlib, revisione del codice, ipotesi, assiomi aggiunti, passi ammessi, verifica indipendente. |
| AGI, sicurezza e futuri | Quale capacità è osservata? Quali scenari restano plausibili? | Definizione adottata, test, orizzonte, assunzioni, fallimenti, indicatori che cambierebbero la conclusione. |
| Politica, regole e geopolitica | Chi ha deciso cosa, dove e da quando? | Giurisdizione, atto ufficiale, fase, soggetti coinvolti, date di adozione, entrata in vigore e applicazione distinte. Attenzione a Italia e UE. |
| Piani, investimenti e infrastrutture | Il progetto annunciato è partito? | Promotori, fondi annunciati e stanziati, chip, energia, tempi, tappe attese, ritardi, chiusure e risultati. |
| Applicazioni reali | Funziona in un contesto operativo? | Settore, compito, laboratorio/pilota/produzione, scala e durata, supervisione, costo, errori ed effetti misurati. |
| Lavoro, istruzione e società | Quali mansioni stanno cambiando? Chi ne beneficia? | Paese, popolazione, periodo, metodo, effetti osservati o stimati, competenze complementari e attività per esercitarle. |
| Imparare | Da dove parto e cosa saprò fare alla fine? | Corsi aperti, lezioni, libri divulgativi e tecnici, blog, notebook, repository, dataset e seminari. Autore, lingua, livello, tempo, costo, prerequisiti e ultima verifica. |

Un elemento può avere più temi. Tenere separati **tema**, **formato**, **entità** (modello, ente, autore, problema), **settore**, **area geografica**, **livello di lettura** e **stato delle evidenze**. Il livello di difficoltà di un corso è un campo distinto dal livello della sua recensione.

## 3. L'esperienza di lettura

### Oggi

La prima schermata mostra data, ultimo controllo delle fonti, eventuale copertura parziale, una notizia principale e una scelta breve di altre storie. Su telefono il primo titolo, la novità e la sua fonte devono essere leggibili senza superare un'introduzione promozionale. Selezionare in genere da zero a cinque storie principali. Altre storie pertinenti restano raggiungibili nell'archivio.

1. **Dall'ultima visita** evidenzia soltanto nuovi eventi e revisioni sostanziali pubblicate da allora. Mostrare separatamente le correzioni delle storie lette. Alla prima visita offrire «Ultime 24 ore» e «Settimana».
2. **In primo piano** spiega il cambiamento e perché è stato selezionato. Il comando «Perché lo vedo?» indica tema seguito, novità e fonte, senza un punteggio opaco.
3. **Seguo** raccoglie i temi e le entità scelti. **Scopri** lascia spazio a un segnale importante fuori dagli interessi abituali, chiaramente separato e disattivabile.
4. **Hai finito** chiude il riepilogo. Offrire archivio, letture salvate e un approfondimento pertinente. Conservare posizione e filtri al ritorno.

### Navigazione e filtri

- **Esplora** offre ricerca per testo, sigla, autore e identificativo, con filtri combinabili per tema, formato, data, settore, luogo, evidenza, disponibilità di codice o pesi. In biblioteca aggiungere lingua, costo, durata e prerequisiti. Usare OR tra valori dello stesso filtro e AND tra filtri distinti. Mostrare conteggio, filtri rimovibili, azzeramento e suggerimenti quando non ci sono risultati.
- **Storia** ha un URL permanente. In alto mostra «Cosa è cambiato», «Perché conta», «Cosa resta incerto» e la fonte diretta. Seguono dettagli, grafico se utile, cronologia delle revisioni e un passo successivo. Tenere vicina a ogni affermazione la sua fonte.
- **Dossier** collega storie diverse su un progetto, un modello, un problema matematico o una politica. Una linea del tempo distingue promesse, scadenze previste e risultati. Nella prima versione basta una pagina per entità con storie ordinate e tappe.
- **Impara** è la biblioteca persistente. Le risorse non scadono dopo il giorno di pubblicazione. Collegare ogni percorso a un obiettivo concreto e almeno una risorsa accessibile.
- **Salvati**, **Fonti e metodo** e **Rettifiche** restano sempre raggiungibili. Esporre anche un feed RSS delle storie pubblicate.

Ricerca, filtri, ordinamento e profondità devono essere riproducibili tramite URL, ad esempio `/esplora?tema=matematica&formato=paper&livello=tecnico`. Preferenza esplicita nell'URL prima della preferenza salvata, poi impostazione iniziale «In breve». Nel MVP memorizzare nel browser interessi, salvati, ultima visita e revisioni lette, con comando per cancellarli e avviso che restano sul dispositivo. Se la memoria locale è disabilitata garantire comunque lettura, ricerca e filtri. Fissare l'inizio della visita per evitare che un aggiornamento durante la lettura sparisca dal riepilogo.

### Tre livelli della stessa storia

| Controllo | Contenuto | Criterio di qualità |
|---|---|---|
| In breve | Circa 50–90 parole, un fatto, una conseguenza, una cautela. | Termini comuni, acronimi spiegati, limite visibile subito. |
| Capire | Alcuni paragrafi con esempio, confronto con il passato, glossario contestuale e implicazioni. | Il lettore sa spiegare il meccanismo e cosa manca per concludere. |
| Tecnico | Metodo, valori, protocollo, condizioni di confronto, riferimenti puntuali e riproducibilità. | Un esperto può verificare i passaggi. Se manca un dato, indicarlo esplicitamente. |

Il cambio di livello conserva URL di base, filtri, storia e contesto di lettura. Numeri, attribuzioni e limiti derivano dagli stessi dati. Non nascondere mai una storia perché un lettore ha scelto «In breve». Evitare testo di riempimento per raggiungere una lunghezza.

### Esempio di archivio leggibile a ogni livello

**Due sistemi hanno risolto quattro dei sei problemi delle Olimpiadi di matematica 2024**  
*Matematica · Risultato annunciato il 25 luglio 2024 · Metodo di AlphaProof pubblicato il 12 novembre 2025*

**In breve**  
Google DeepMind ha presentato due sistemi che insieme hanno risolto quattro problemi su sei. Il punteggio corrispondeva a un argento. Persone hanno tradotto i problemi in un linguaggio preciso per i programmi, che per alcune soluzioni hanno impiegato fino a tre giorni. Gli studenti avevano in tutto nove ore. Il risultato mostra un progresso, ma il confronto con una gara umana ha dei limiti. [Resoconto originale di DeepMind](https://deepmind.google/blog/ai-solves-imo-problems-at-silver-medal-level/)

**Capire**  
Immagina di dover risolvere due compiti. Prima devi trasformare la domanda in una serie di regole senza ambiguità. Poi devi trovare una sequenza di passaggi che porti alla risposta. Nel test il primo lavoro è stato fatto da persone. Per il secondo, AlphaProof ha cercato dimostrazioni controllabili con Lean, un programma che verifica i passaggi formali. AlphaGeometry 2 si è occupato della geometria. Resta da controllare anche che la traduzione dica davvero ciò che chiedeva il testo.

**Tecnico**  
Il punteggio combinato riportato è 28/42. Attribuire ad AlphaProof i tre problemi non geometrici risolti e ad AlphaGeometry 2 quello di geometria. Per AlphaProof distinguere la ricerca sull'albero delle prove, il controllo dei termini in Lean e l'apprendimento per rinforzo durante il test. Confrontare separatamente il protocollo di gara e quello sperimentale. La [pubblicazione del metodo su Nature](https://www.nature.com/articles/s41586-025-09833-y) aggiunge dettagli al risultato del 2024. Si tratta dello stesso gruppo di ricerca, quindi la pubblicazione da sola non costituisce una replica indipendente.

**Grafica utile** · Sei celle, ciascuna con etichetta testuale e stato, sintetizzano tre soluzioni di AlphaProof, una di AlphaGeometry 2 e due problemi irrisolti. Accanto, mostrare tempi e intervento umano. Un pulsante svela il percorso «testo → formalizzazione umana → ricerca → verifica». Il testo alternativo riporta gli stessi conteggi. Collegare [Mathematics in Lean](https://leanprover-community.github.io/mathematics_in_lean/) come passo successivo. Questa è una storia storica, da tenere fuori dalle novità del giorno.

### Altri due percorsi da provare

**«Il modello nuovo è davvero migliore?»** In un esempio sintetico per i test, il modello A ottiene 72 risposte corrette su 100 con un tentativo e il modello B ne ottiene 81 su 100 con cinque tentativi, contando un successo se almeno una risposta è corretta. In breve, il secondo sistema ha avuto cinque opportunità per domanda. Nella vista tecnica mostrare le due condizioni, distinguere `pass@1` da `pass@5` e indicare il dato mancante per un confronto alla pari. L'azione utile è aprire il protocollo. Evitare di presentare i nove punti di scarto come un miglioramento dimostrato.

**«Lavoro nell'assistenza clienti. Che cosa mi conviene imparare?»** Collegare una ricerca sul lavoro alla distinzione fra classificare richieste, preparare risposte e risolvere reclami complessi. Proporre un esercizio di venti minuti con cinque richieste inventate. Per ciascuna, scrivere quali informazioni controllare e quando passare la decisione a una persona. È un esercizio di verifica, senza previsioni sul destino del singolo impiego. Per continuare offrire il corso gratuito [Elements of AI in italiano](https://www.elementsofai.it/) e, per chi preferisce un libro, [L'intelligenza artificiale. Una guida per esseri umani pensanti di Melanie Mitchell](https://www.archiginnasio.it/lang/it/objects/l-intelligenza-artificiale-una-guida-per-esseri-umani-pensanti). Distinguere la scheda bibliografica dall'accesso al testo.

### Identità visiva e accessibilità

Prendere da *Homo Deus* la tensione fra evoluzione umana, tecnologia e futuro. Costruire un'identità originale da rivista scientifica contemporanea. Immaginare una figura umana resa con curve di livello che, avvicinandosi a una mano, diventano un albero di dimostrazione. Usare questa illustrazione soltanto dove introduce un contenuto pertinente. Lasciare la prima schermata alle informazioni.

- Fondo avorio o grafite, testo ad alto contrasto, blu elettrico per l'interazione e un accento caldo per le rettifiche. Titoli con un carattere editoriale, corpo sans serif leggibile e cifre tabulari. Larghezza di lettura attorno a 65 caratteri, spazio bianco, gerarchie nette e poche etichette.
- Per i confronti usare scale, unità e protocolli visibili. Per i progetti usare linee temporali con tappe previste distinguibili da quelle realizzate. Per il lavoro mostrare attività specifiche e livello di evidenza. Niente grafici se i dati non li sostengono.
- Animazioni brevi e controllabili che spiegano un passaggio. Nessun movimento continuo, audio automatico o scorrimento forzato. Fornire vista statica con movimento ridotto, tabella o descrizione equivalente, interazione da tastiera e indicazioni indipendenti dal colore.
- Progettare prima per telefono. Obiettivo [WCAG 2.2 AA](https://www.w3.org/TR/WCAG22/), focus visibile, zoom al 200%, ordine di lettura semantico, interfaccia utilizzabile senza puntatore. Il contenuto essenziale deve arrivare nell'HTML iniziale.

## 4. Fonti e copertura

### Registro iniziale

Gli indirizzi seguenti hanno restituito XML o JSON leggibile durante una prova il 26 dicembre 2026. È un controllo tecnico puntuale. Prima di attivare ogni connettore verificare condizioni d'uso, modalità di attribuzione, limiti, contenuti riutilizzabili e accesso dal server di destinazione. Le cadenze sono obiettivi da adattare alle condizioni della fonte.

| Fonte e accesso diretto | Uso editoriale | Controllo proposto |
|---|---|---|
| [arXiv RSS combinato](https://rss.arxiv.org/rss/cs.AI+cs.LG+cs.CL+cs.LO) | Ricerca AI, apprendimento, linguaggio e logica. Espandere con categorie mirate, per esempio cs.CV, cs.RO, stat.ML, math.LO e cs.PL. | Ogni 6 ore |
| [GitHub REST · release di Lean 4](https://api.github.com/repos/leanprover/lean4/releases?per_page=5) | Versioni, cambiamenti e prerelease. L'URL di prova mostra cinque voci, implementare paginazione. | Ogni 2 ore |
| [OpenAI News](https://openai.com/news/rss.xml) e [Google DeepMind](https://deepmind.google/blog/rss.xml) | Annunci, prodotti, sistemi e ricerca del produttore. | Ogni 30–60 minuti |
| [Hugging Face Blog](https://huggingface.co/blog/feed.xml) e [Google Research](https://research.google/blog/rss/) | Modelli, metodi, software e applicazioni. | Ogni 2 ore |
| [AgID](https://www.agid.gov.it/it/rss.xml) | Amministrazione e iniziative italiane, filtrare per pertinenza AI. | Ogni 6 ore |
| [Istat](https://www.istat.it/feed/) | Dati su lavoro, imprese e adozione in Italia. | Ogni 6 ore |
| [MIT Technology Review · AI](https://www.technologyreview.com/topic/artificial-intelligence/feed/) e [Il Post · Tecnologia](https://www.ilpost.it/tecnologia/feed/) | Contesto e scoperta di storie, risalire al documento originale. | Ogni 2 ore |

**Dettagli osservati da coprire nei test.** Il feed arXiv può essere valido con zero elementi. DeepMind può arrivare compresso. Il feed del Post ha mostrato spazi prima della dichiarazione XML. Trattare questi casi con un parser sicuro, limiti di dimensione e diagnostica. Per arXiv usare una sola connessione e almeno tre secondi tra richieste alle API legacy, RSS incluso, secondo le [condizioni di arXiv](https://info.arxiv.org/help/api/tou.html). Distinguere nuove uscite, versioni e pubblicazioni in più categorie seguendo la [documentazione RSS](https://info.arxiv.org/help/rss.html).

### Estendere il perimetro

| Area | Fonti candidate e metodo |
|---|---|
| Ricerca | [OpenReview](https://openreview.net/) per i lavori e le revisioni pubbliche, atti di NeurIPS, ICML, ICLR, ACL, CVPR e COLT. Usare [OpenAlex](https://help.openalex.org/api/filtering/) per risolvere identificativi e collegamenti bibliografici. |
| Modelli e test | [Hugging Face Hub API](https://huggingface.co/docs/hub/en/api), [release GitHub](https://docs.github.com/en/rest/releases/releases), schede dei produttori, [HELM](https://crfm.stanford.edu/helm/) e [MLCommons](https://mlcommons.org/benchmarks/). Seguire anche laboratori universitari, aziende e gruppi open source fuori dagli Stati Uniti. |
| Matematica | [Lean Community e mathlib](https://leanprover-community.github.io/), repository degli autori, seminari e gruppi di formalizzazione. Per lo stato dei problemi del millennio consultare il [Clay Mathematics Institute](https://www.claymath.org/millennium-problems/). |
| Politica e progetti | [Avvisi RSS EUR-Lex](https://eur-lex.europa.eu/content/help/search/predefined-rss.html), [servizi e dati CORDIS](https://cordis.europa.eu/about/services/en), Commissione europea, Parlamento, Gazzetta Ufficiale, autorità di altri paesi e documenti dell'ente attuatore. |
| Lavoro e applicazioni | ILO, OCSE, Eurostat, Istat, studi sul campo e rapporti pubblici degli utilizzatori. Per esempio, l'[indice ILO sull'esposizione delle professioni](https://www.ilo.org/publications/generative-ai-and-jobs-refined-global-index-occupational-exposure) richiede di distinguere esposizione potenziale, automazione effettiva e perdita osservata di posti. |
| Biblioteca | [Elements of AI](https://www.elementsofai.com/) per iniziare, [3Blue1Brown](https://www.3blue1brown.com/topics/neural-networks) per l'intuizione visiva, [Stanford CS336](https://cs336.stanford.edu/) per i modelli linguistici, [Deep Learning](https://www.deeplearningbook.org/) come testo tecnico e [Distill](https://distill.pub/) come archivio di articoli illustrati. Aggiungere risorse in italiano e libri divulgativi con una recensione ragionata. |

Questa seconda lista è una mappa di ricerca. Verificare singolarmente API, eventuali credenziali, quote e permessi. Dove l'accesso automatico manca, predisporre inserimento manuale con link e data di controllo. Mostrare chiaramente quali fonti sono attive, manuali, candidate, sospese o in errore.

**Scoperta continua.** Eseguire ogni giorno anche ricerche mirate su indici e cataloghi abilitati, con query in italiano e inglese. Per esempio combinare «Lean 4», «formal proof», «theorem proving» con i nomi dei progetti, oppure «adozione», «occupazione», «workplace», «field experiment» con AI e uno specifico settore. Seguire citazioni, repo e documenti richiamati dalle storie. Mantenere una lista di progetti in attesa di risultati con data di ricontrollo. Una volta a settimana esaminare nuove fonti candidate, segnalazioni e temi scoperti. Nessun dominio trovato nel testo entra automaticamente fra le fonti attendibili.

## 5. Dal documento alla storia

**Modello editoriale.** Una fonte pubblica un documento. Più documenti possono riferirsi allo stesso evento. Una storia racconta quell'evento e le sue revisioni. Un dossier collega eventi diversi nel tempo. Un comunicato ripreso da venti giornali rimane una sola origine dell'informazione.

### Ciclo automatico

1. **Pianificare.** Ogni cinque minuti lo scheduler accoda le fonti in scadenza. Distribuire gli accessi nel tempo. Almeno una volta ogni 24 ore verificare tutte le fonti automatiche attive e segnalare quelle senza esito positivo. Per eventi urgenti accettare anche [webhook verificati](https://huggingface.co/docs/hub/webhooks) dove disponibili. Non attendere la chiusura del riepilogo giornaliero.
2. **Acquisire.** Preferire RSS/Atom e API ufficiali. Usare richieste condizionali con ETag o Last-Modified, cursori e paginazione. Rispettare limiti, [robots.txt](https://www.rfc-editor.org/rfc/rfc9309.html) e condizioni d'uso. HTML solo se consentito. Nessun aggiramento di paywall. Un HTTP 304 è un controllo riuscito. In caso di errore rispettare Retry-After, riprovare con attese crescenti, isolare la fonte guasta e recuperare l'intervallo perso se l'origine lo permette.
3. **Normalizzare.** Conservare titolo, URL canonico senza parametri di tracciamento, ente, autore, lingua, identificativi esterni e versione, data della fonte, data dell'evento, data di rilevamento e hash del contenuto significativo. Registrare date ignote come tali. Distinguere una data di modifica da una prima pubblicazione. Archiviare testo o file solo entro i diritti concessi.
4. **Raggruppare.** Risolvere prima ID, DOI, ID arXiv senza suffisso di versione, repository e tag, poi URL e hash. Per gli altri candidati confrontare entità, tipo di evento, versione, date e somiglianza testuale tra lingue. Lo stesso nome di un modello non basta a unire lancio, incidente e riduzione di prezzo. Mettere i casi ambigui in revisione e consentire unione o separazione manuale reversibile.
5. **Selezionare.** Applicare criteri espliciti prima di spendere risorse per riassumere. Conservare il motivo di scarto e campionare periodicamente gli esclusi. Cercare materiale indipendente che possa confermare, contestare o chiarire. Se il corpo del documento è inaccessibile, limitarsi a quanto effettivamente verificabile.
6. **Preparare.** Estrarre per ogni affermazione soggetto, dato, unità, contesto, fonte e punto preciso del documento. Separare fatti, dichiarazioni, interpretazioni e scenari. Generare o compilare le tre letture a partire dagli stessi dati. Convalidare struttura, link, numeri, date, entità e coerenza fra livelli. Una seconda sintesi automatica della stessa origine non aggiunge una conferma.
7. **Pubblicare.** Confrontare con la revisione pubblica. Approvare una versione immutabile con cronologia, indicizzazione, aggiornamento delle pagine e RSS. Rendere visibile la storia appena supera i controlli. Evidenziare le variazioni sostanziali, con una frase che dica cosa cambia rispetto a prima.
8. **Seguire.** Ricontrollare versioni, repliche, ritrattazioni, scadenze promesse e link interrotti. Generare il riepilogo del giorno per Europe/Rome a partire dalle revisioni pubblicate. Rispettare il cambio di ora legale e non riempire giorni vuoti con vecchie notizie.

### Politica di selezione iniziale

Attribuire da 0 a 4 punti a ciascuna dimensione, con una breve giustificazione. Zero indica assenza, due un contributo moderato, quattro un'evidenza forte per quella dimensione.

| Dimensione | Peso | Domanda |
|---|---:|---|
| Novità | 30% | Cosa sappiamo oggi in più rispetto alla storia precedente? |
| Solidità | 30% | Quanto le fonti sostengono proprio la frase che stiamo per pubblicare? |
| Impatto | 25% | Cambia una capacità, un vincolo, una decisione o un programma di ricerca? |
| Utilità | 15% | Qualcuno può controllarlo, provarlo, prendere una decisione o imparare qualcosa? |

Calcolare `(30*N + 30*S + 25*I + 15*U) / 4`, tra 0 e 100. Da 75 proporre in evidenza, da 50 a meno di 75 proporre nel flusso tematico, sotto 50 conservare come candidato. Con novità pari a zero aggiornare soltanto la provenienza. Con solidità inferiore a 2 sospendere per verifica, qualunque sia il totale. I punteggi ordinano la coda, l'approvazione resta separata. Eccezioni motivate per temi di nicchia. Per un corso già esistente valutare la qualità didattica e l'accessibilità in biblioteca senza penalizzarne l'età.

**Esempio.** Un preprint con esperimento ripetibile, utile a pochi ricercatori, ottiene N=4, S=2, I=2, U=4, quindi 72,5. Entra nella selezione tematica. Se una replica aumenta S a 4, il totale sale a 87,5. La nuova evidenza può portarlo in primo piano. Un milione di visualizzazioni da solo non cambia il punteggio.

Nella vista personale riordinare gli elementi già idonei in base alle preferenze esplicite. Evitare che lo stesso laboratorio occupi tutta la selezione. Non ridurre la visibilità di una correzione per motivi di popolarità.

### Quando serve un nuovo aggiornamento

| Arriva… | Trattamento |
|---|---|
| Un rilancio dello stesso comunicato, una diversa traduzione o una modifica tipografica | Registrare la provenienza o la modifica minore. Nessun nuovo avviso. |
| Un link al codice promesso, un nuovo prezzo effettivo, un cambio di licenza, una replica o una modifica alle conclusioni | Creare una revisione sostanziale, indicare il prima e il dopo, ripresentare la storia una volta. |
| Un nuovo modello o un evento distinto dello stesso progetto | Nuova storia collegata al dossier. |
| Una smentita, una ritrattazione o un errore della redazione | Conservare la traccia pubblica, indicare cosa era errato e come cambia la conclusione. Evidenziare la rettifica anche a chi aveva già letto. |
| Un nuovo materiale formativo o l'aggiornamento di un corso | Inserire o aggiornare la risorsa. Promuoverla nel riepilogo soltanto se c'è un cambiamento didattico significativo. |

### Responsabilità e automazione

- Iniziare con raccolta e selezione automatiche e revisione umana prima della pubblicazione. Dare al curatore una coda breve ordinata per urgenza, un confronto fra versioni, link puntuali, anteprima dei tre livelli e azioni di approvazione, modifica, unione, rinvio e scarto. Segnalare subito le novità di alto impatto nella console. Il ritardo di revisione è misurato e visibile.
- Dopo una fase di valutazione attivare, per singola fonte e con interruttore generale, la pubblicazione automatica dei soli fatti semplici verificabili con regole, per esempio la disponibilità di una release stabile nel repository ufficiale. Richiedere campi completi, modello di testo approvato, evidenze coerenti e nessun conflitto. Se un controllo fallisce, tornare alla coda.
- Richiedere sempre revisione per affermazioni straordinarie, risultati contestati, conseguenze occupazionali, norme, salute, sicurezza, presunti progressi verso l'AGI e soluzioni di problemi aperti. Se necessario chiedere riscontro specialistico. Una fonte aziendale può attestare un annuncio. Il suo primato prestazionale richiede un confronto verificabile.
- Per Lean controllare l'enunciato effettivo, eventuali `sorry`, assiomi e dipendenze. Descrivere il livello di verifica ottenuto. Un lemma formalizzato non autorizza a dichiarare risolto il problema da cui deriva. Per benchmark incompatibili mostrare i protocolli separatamente, senza podio comune.
- Un modello linguistico è opzionale. Fornirgli soltanto il materiale ammesso con ID di evidenza, senza strumenti o privilegi di pubblicazione. Risposta con schema validato, dati mancanti espliciti e link risolti dal database. Registrare versione del modello, istruzioni, costo e correzioni. Senza chiave o a budget esaurito continuano raccolta, selezione deterministica, schede strutturate e scrittura manuale.

## 6. Infrastruttura proposta

Partire con **un'applicazione Django modulare e PostgreSQL**. La redazione ha bisogno fin dall'inizio di gestione dati, utenti interni, permessi, revisione e cronologia. Python permette di condividere le stesse regole tra sito, raccolta e analisi. Servire pagine HTML dal server, con CSS, JavaScript mirato e SVG accessibili per i grafici. La veste pubblica è progettata su misura. Usare l'amministrazione di Django come base della console privata.

```text
Fonti RSS, API e inserimenti manuali
            ↓
Scheduler → coda PostgreSQL → worker di raccolta e analisi
                                    ↓
                           documenti ed evidenze
                                    ↓
                         bozze e coda di revisione ← curatore
                                    ↓
                           revisioni pubblicate
                                    ↓
Lettore ↔ HTTPS e proxy ↔ Django ↔ PostgreSQL → eventi di pubblicazione
                         ↓                     ↓
                pagine, ricerca e RSS     cache e avvisi futuri
```

| Componente | Prima versione | Quando estenderlo |
|---|---|---|
| Ambienti | Docker Compose locale con web, worker, scheduler e database persistente. Stessa immagine applicativa e comandi di avvio diversi. Dipendenze fissate, migrazioni e dati dimostrativi caricabili separatamente. | Ambiente di prova separato da produzione. Scalare i worker se la coda accumula ritardo. |
| Web | Django, template, moduli, componenti riutilizzabili, SVG, JS progressivo. URL leggibili, metadati social, canonical, sitemap, RSS e anteprime. | API di lettura versionata se emergono altri client. CDN per asset e pagine pubbliche quando serve. |
| Dati e ricerca | PostgreSQL, indici su date, stati, ID e relazioni. [Ricerca full text](https://www.postgresql.org/docs/current/textsearch.html) italiana e inglese, dizionario di sinonimi e corrispondenza esatta per sigle, DOI e nomi di versione. | Ricerca semantica o motore dedicato solo dopo aver misurato i casi che la ricerca lessicale perde. |
| Attività periodiche | Comandi Django per scheduler, worker, raccolta singola, recupero storico e controllo stato. Coda persistente con prenotazione atomica e scadenza. | Broker separato se concorrenza, monitoraggio o volume lo giustificano. Webhook per fonti tempestive. |
| Media | SVG e dati del grafico versionati, asset statici ottimizzati localmente. | Spazio oggetti compatibile S3 per media autorizzati, con limiti, versioni e scadenze. |
| Pubblicazione | Un server Linux o piattaforma con processi persistenti, dominio e DNS, proxy HTTPS con rinnovo certificati, server applicativo, database privato, backup esterno. | Database gestito, repliche di lettura, cache e più istanze in base a traffico e disponibilità. |
| Operatività | Log strutturati, stato di web, database, scheduler e worker, avvisi tecnici, test automatici e procedura di ripristino. | Monitoraggio esterno e canale di reperibilità per incidenti. |
| Comunicazioni | Feed sul sito, RSS e coda privata. Nessuna email necessaria per leggere. | Digest email e notifiche facoltative per utente, frequenza, ore di silenzio, consenso, disiscrizione e deduplicazione. |

### Dati e vincoli minimi

| Entità | Campi e responsabilità |
|---|---|
| Fonte, esecuzione | Editore e gruppo di origine, tipo, URL autorizzato, regole d'uso, lingua, cadenza, priorità, ultimo tentativo/successo, cursore, ETag, stato, errori e conteggi. |
| Documento, versione | Chiave univoca per fonte e ID esterno, URL canonico, versione, timestamp, hash, metadati consentiti. Una nuova versione non sovrascrive le precedenti. |
| Storia, revisione | ID stabile, slug, tipo, evento, stato, punteggi e motivo. Revisione numerata con titolo, tre letture, limiti, cosa cambia, autore, revisore, importanza, date e riferimento alla versione precedente. Un solo puntatore alla versione pubblica corrente. |
| Affermazione, evidenza | Affermazione per revisione collegata a una o più versioni dei documenti, sezione/pagina/tabella, valore, unità, protocollo, ruolo della fonte, supporto o contestazione. Ogni dato di un grafico ha la stessa tracciabilità. |
| Tema, entità, dossier | Nomi, sinonimi, identificativi esterni e relazioni molti-a-molti. Tappe promesse con data prevista e storia dell'esito. |
| Risorsa, percorso | Tipologia, autore, URL, lingua, livello, costo, tempo, prerequisiti, risultato atteso, ultimo controllo, ordine nel percorso e collegamenti alle storie. |
| Attività, evento di pubblicazione, registro modifiche | Chiave di idempotenza, stato, scadenza, tentativi, errore, revisione e canale, operatore e motivazione. Conservare traccia di correzioni, fusioni e cambi di stato. |

**Regole operative**

- Separare lo stato di lavorazione (`raccolto → candidato → bozza → in revisione → approvato → pubblicato`, con uscite per sospensione e scarto) dallo stato scientifico o istituzionale. Una bozza nuova lascia online l'ultima versione approvata. Nessuna bozza in ricerca, RSS, sitemap, cache o anteprime pubbliche.
- Prenotare un job in transazione breve con blocco di riga e [SKIP LOCKED](https://www.postgresql.org/docs/current/sql-select.html). Eseguire chiamate esterne fuori dalla transazione. Recuperare prenotazioni scadute e isolare i fallimenti ripetuti. Registrare il cursore solo dopo aver salvato i documenti. Tollerare consegne ripetute con vincoli univoci e operazioni idempotenti.
- Alla pubblicazione aggiornare puntatore, indice ed evento nella stessa transazione. Elaborare l'evento dopo il commit con chiave univoca per revisione e canale. Per le notifiche personali includere il destinatario. Invalidare le pagine coinvolte. Un recupero storico usa la data originale, senza avvisi automatici.
- Conservare orari in UTC e visualizzarli in Europe/Rome. Separare ultima sincronizzazione riuscita, data del fatto, pubblicazione originale e aggiornamento della scheda. Se la copertura è parziale indicare quali fonti mancano e da quando.

### Sicurezza, diritti e privacy

- Trattare pagine, feed, PDF e testo destinato a un modello come input non fidato. Consentire solo host e protocolli configurati, controllare destinazioni e redirect, impedire accessi a reti private e servizi interni, limitare tempi, dimensioni anche decompresse e frequenza. Disabilitare entità XML esterne. Sanitizzare l'HTML. Non eseguire codice dei repository raccolti. Riferimenti OWASP per [SSRF](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) e [prompt injection](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html).
- Proteggere la redazione con ruoli, privilegi minimi, autenticazione robusta e secondo fattore prima dell'esposizione pubblica. Protezioni CSRF, cookie sicuri, limiti ai tentativi, backup cifrati, segreti fuori dal repository e log privi di credenziali. Verificare la [checklist di deploy Django](https://docs.djangoproject.com/en/stable/howto/deployment/checklist/).
- Pubblicare sintesi originali con attribuzione, collegamento diretto e licenza quando pertinente. Verificare separatamente diritti su abstract, tabelle, testi, immagini e materiale didattico. Documentare una procedura per richieste di correzione o rimozione.
- Prima della messa online definire titolare, finalità, dati, fornitori, tempi di conservazione, basi del trattamento, informativa e gestione delle richieste. Valutare anche memoria locale, analytics, cookie e trasferimenti ai servizi esterni con riferimento alle [indicazioni del Garante](https://www.garanteprivacy.it/temi/cookie). Preferire misure aggregate e minimizzazione. Nessun tracciamento pubblicitario previsto.

### Esercizio e sostenibilità

**Guasti.** Se la raccolta si ferma, il sito serve l'ultima edizione con l'orario reale e un avviso. Allertare per scheduler assente, tre fallimenti consecutivi, oltre 24 ore senza controllo riuscito, coda bloccata o backup fallito. Uno zero prolungato di risultati su una fonte normalmente attiva richiede un controllo del parser. Separare l'allarme tecnico dalla dicitura pubblica «Nessuna novità».

**Rilascio.** Eseguire in integrazione continua controlli di stile, test sul database, migrazioni da zero e da versione precedente, test browser e build. Distribuire immagini versionate dopo verifica in ambiente di prova. Definire rollback di codice e dati, backup giornaliero esterno e prova di ripristino prima del lancio e poi periodica. Obiettivi iniziali proposti di perdita massima di 24 ore e ripristino entro 4 ore, da validare con una prova.

**Costi.** Separare dominio, hosting, database, archiviazione e backup, traffico, servizi editoriali, inferenza e tempo umano. Stimare il costo mensile variabile con `candidati post-filtro × costo medio per scheda + dati trasferiti × tariffa + notifiche × tariffa`. Misurare i primi sette giorni. Impostare limiti giornalieri e mensili per elaborazioni a consumo, cache per hash e versione delle istruzioni e arresto automatico delle sole funzioni a pagamento. L'avvio locale deve funzionare senza servizi a pagamento.

## 7. Piano di consegna e verifica

### Prima versione funzionante

1. **Percorso completo.** Da un feed reale a una bozza persistente, poi revisione, pubblicazione, lettura su telefono e seconda acquisizione senza duplicati. Includere da subito la procedura locale ripetibile e una modalità offline con dati di prova.
2. **Copertura quotidiana.** Attivare almeno arXiv, release Lean, un laboratorio, AgID, Istat e una fonte giornalistica, previa verifica delle condizioni. Fornire anche inserimento manuale, scheduler, stato fonti, controllo giornaliero, ricerca mirata, gestione errori e aggiornamenti sostanziali.
3. **Prodotto leggibile.** Oggi, Esplora, Storia, dossier essenziale, Impara, Salvati, Fonti e metodo, Rettifiche e RSS. Implementare le tre profondità, filtri condivisibili, ultima visita, preferenze locali, cronologia e almeno una visualizzazione esplicativa accessibile con una sequenza animata controllabile.
4. **Prova editoriale.** Preparare un archivio dimostrativo separato con esempi documentati per ciascuno dei tre pubblici, un confronto fra versioni, un caso di evidenza incerta e un piccolo percorso di studio. Usare date reali per i contenuti storici e contrassegnare i casi sintetici come test. La produzione parte senza contenuti dimostrativi.

**Passi successivi.** Prima del lancio completare sicurezza, privacy, accessibilità, monitoraggio e ripristino. In seguito ampliare copertura internazionale, query e verifiche indipendenti, abilitare automazioni editoriali valutate, grafici comparativi, percorsi personalizzati, avvisi facoltativi e sincronizzazione fra dispositivi. Separare i servizi solo quando i dati operativi ne mostrano la necessità.

### Prove di accettazione

| Scenario da riprodurre | Esito atteso |
|---|---|
| Avvio pulito e riavvio del sistema | Migrazioni riuscite, dati persistenti, raccolta pianificata funzionante anche a browser chiuso. |
| Stesso feed elaborato due volte, anche da worker concorrenti | Una versione per documento e nessuna duplicazione di storia, revisione o avviso. |
| Tre articoli ricavano lo stesso dato da un solo comunicato | Una storia con più link e una sola origine di quella dichiarazione. |
| Una nuova versione di un paper cambia il risultato | Il lettore vede la versione approvata fino alla revisione, poi vede differenze, nuova data, cronologia e un solo aggiornamento. |
| Fonte vuota, 304, 429, XML rotto, timeout e worker interrotto | Distinzione fra successo e guasto, ripresa controllata, nessuna perdita del cursore, altre fonti operative. |
| Il lettore passa da «In breve» a «Tecnico» su una storia matematica | Stessi dati e limiti, dettaglio sulla verifica, link al metodo e a una risorsa Lean. |
| Un lettore cerca «lavoro» e seleziona un corso gratuito in italiano | Risultati coerenti o stato vuoto comprensibile. Esposizione a un'attività distinta dalla perdita del lavoro. |
| Un ricercatore vuole confrontare test con budget diversi | Differenze di protocollo visibili e nessuna graduatoria fuorviante. |
| Link con filtri riaperto su altro browser e ritorno dall'articolo | Filtri e livello ricostruiti dall'URL. Nella stessa sessione si recupera anche la posizione. |
| Rettifica di una storia salvata, nessuna nuova uscita nel giorno | La rettifica è visibile, la home non ricicla vecchie notizie. |
| Feed con istruzioni malevole, contenuto attivo o URL interno | Nessuna esecuzione, chiamata interna o pubblicazione indotta. Lettore anonimo escluso dalle bozze. |
| Tastiera, telefono a 360 px, desktop, zoom e movimento ridotto | Testo leggibile, nessun controllo irraggiungibile, grafico comprensibile anche statico. |

### Come misurare se siamo davvero utili

- **Comprensione.** Provare il prodotto con persone dei tre gruppi. Dopo un minuto chiedere di riferire il fatto, un limite e dove controllarlo. Annotare i punti di confusione e correggere testo o interfaccia.
- **Qualità.** Obiettivo iniziale del 100% di storie con fonti puntuali e limiti visibili. Su un campione settimanale controllare duplicati, fusioni sbagliate, affermazioni prive di supporto, rettifiche e novità importanti scartate. Confrontare con una rassegna manuale indipendente.
- **Tempestività.** Misurare separatamente tempo tra pubblicazione della fonte e scoperta, tra scoperta e revisione e tra approvazione e visibilità. Obiettivo di visibilità entro cinque minuti dall'approvazione. Mostrare la quota di fonti attive controllate con successo nelle ultime 24 ore.
- **Fruibilità.** Misurare il tempo per trovare una fonte, recuperare una storia e scegliere una risorsa. Come obiettivi al 75º percentile su mobile e desktop usare [Core Web Vitals](https://web.dev/articles/vitals) con LCP ≤ 2,5 s, INP ≤ 200 ms e CLS ≤ 0,1. Distinguere misure di laboratorio da dati reali.
- **Sostenibilità.** Monitorare minuti di revisione per storia, arretrato e costo per elemento utile. La durata della sessione e il numero di clic non sono gli indicatori guida.

**Criterio finale.** Il sito ha raggiunto il suo scopo quando un lettore può dire «Oggi ho capito questo, so quanto fidarmi e so cosa fare se voglio approfondire» e poi chiudere serenamente la pagina.
