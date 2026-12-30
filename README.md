# AI News

Sito editoriale che seleziona poche notizie sull'intelligenza artificiale e le racconta a tre profondità
(**In breve**, **Capire**, **Tecnico**), con la fonte vicino a ogni affermazione. La raccolta dalle fonti è
automatica. L’installazione locale seleziona e pubblica schede attribuite ogni due ore. In Redazione puoi
cambiare l’intervallo, mettere in pausa, correggere e sospendere una storia. L’automazione è facoltativa nelle
nuove installazioni. Vedi la [guida alla pubblicazione automatica](docs/PUBBLICAZIONE-AUTOMATICA.md).
Cinque agenti locali e gratuiti preparano anche storie complete, dalla ricerca alla figura: vedi la
[redazione automatica](docs/REDAZIONE-AUTOMATICA.md).

La specifica è in [ainews.md](ainews.md); le scelte fatte durante lo sviluppo sono in [docs/DECISIONI.md](docs/DECISIONI.md).

## Lingue, indicizzazione e canali della redazione

La home sceglie la lingua del browser. Il selettore in alto permette di passare tra italiano, inglese, francese, spagnolo e tedesco. Le traduzioni automatiche operano in locale. La [guida operativa](docs/LINGUE-SEO-FONTI.md) spiega come aggiornare i cataloghi, preparare il dominio per i motori di ricerca e gestire le fonti automatiche e manuali.

## Voce, strategia e controllo editoriale

I documenti in `docs/editoriale/` si leggono in quest'ordine: [brief](docs/editoriale/BRIEF.md),
[voce](docs/editoriale/VOCE.md), [strategia](docs/editoriale/STRATEGIA.md) con il
[calendario](docs/editoriale/calendario-2026-12-29.csv), [ricerca e citazione](docs/editoriale/SEO-AEO-GEO.md),
[controllo](docs/editoriale/QA-EDITORIALE.md).

```bash
scripts/local.sh manage controllo_editoriale --bozze             # storie, bozze, pagine della sitemap, pilastri
scripts/local.sh manage controllo_editoriale --uscita FILE.md    # lo stesso rapporto in un file
```

Il comando è in sola lettura. Gli stessi avvisi compaiono in Redazione su ogni bozza: segnalano, non bloccano.
`robots.txt` ammette chi cita ed esclude chi addestra modelli: `AINEWS_AI_TRAINING=true` riapre anche a questi.
`AINEWS_EDITOR_NAME` e `AINEWS_EDITOR_URL` fanno comparire una firma nelle storie; vuoti, firma la redazione.
`/llms.txt` descrive il sito agli strumenti che lo leggono e contiene solo contenuti pubblicati e reali.

## Che cosa serve

- Linux o macOS con `bash`, `curl` e `tar`.
- [uv](https://docs.astral.sh/uv/) (gestisce Python 3.12 e le dipendenze bloccate in `uv.lock`).
  Installazione senza privilegi di amministratore: `curl -LsSf https://astral.sh/uv/install.sh | sh` (finisce in `~/.local/bin`).
- Nient'altro: lo script installa PostgreSQL 17 da conda-forge dentro `.runtime/`, senza toccare il sistema.
  In alternativa si può usare Docker Compose (vedi sotto).

## Avvio rapido (provato)

```bash
scripts/local.sh setup      # dipendenze, PostgreSQL locale, .env con segreti casuali, migrazioni, registro fonti
scripts/local.sh curatore   # crea l'account di redazione (la password è chiesta a terminale, non finisce nei log)
scripts/local.sh start      # database + sito + worker + scheduler in background
```

- Sito: <http://127.0.0.1:8000/>
- Redazione: <http://127.0.0.1:8000/redazione/>
- Arresto: `scripts/local.sh stop` · Stato e salute delle fonti: `scripts/local.sh status`

I dati restano in `.runtime/pgdata` e sopravvivono a `stop`/`start` e al riavvio del computer.
I log sono in `.runtime/logs/` (formato JSON, segreti mascherati).

### Migrazioni

`scripts/local.sh start` applica le migrazioni ogni volta. A mano: `scripts/local.sh manage migrate`.

### Account di redazione senza terminale interattivo

```bash
umask 077
DJANGO_SUPERUSER_USERNAME=curatore DJANGO_SUPERUSER_EMAIL=curatore@localhost \
DJANGO_SUPERUSER_PASSWORD="$(python3 -c 'import secrets;print(secrets.token_urlsafe(18))')" \
  scripts/local.sh manage createsuperuser --noinput
scripts/local.sh manage changepassword curatore   # poi scegli una password tua
```

Il login della redazione si blocca per 15 minuti dopo 5 tentativi falliti dallo stesso indirizzo.

## Raccolta dalle fonti

- **Automatica**: lo scheduler fa un giro ogni 5 minuti, accoda le fonti in scadenza secondo la loro cadenza e
  garantisce **almeno un controllo ogni 24 ore** per ogni fonte attiva; il worker esegue le raccolte.
- **Singola fonte, subito**: `scripts/local.sh manage fetch_source deepmind` (più slug separati da spazi), oppure il
  pulsante «Esegui ora» in *Redazione → Fonti e salute*.
- **Recupero storico** (solo release GitHub, più pagine): `scripts/local.sh manage fetch_source github-lean4 --backfill`.
- **Modalità offline ripetibile** (nessuna rete): `scripts/local.sh manage ingest_offline` legge
  `fixtures/snapshot-2026-12-26/`, un'istantanea reale con data e provenienza dichiarate in `MANIFEST.json`.
  Ripeterla non crea duplicati e non altera lo stato di salute delle fonti.
- **Controllo della salute**: `scripts/local.sh manage check_health` (esce con codice 1 se ci sono allarmi).
- **Verifica dei link della sezione Impara**: `scripts/local.sh manage check_resources` (parte anche ogni settimana in automatico).

Il registro delle fonti, con condizioni d'uso verificate e note, è in `apps/sources/seed.py` e si ricarica con
`scripts/local.sh manage bootstrap` (idempotente; non tocca lo stato operativo).

### Raccolta anche a computer acceso ma senza terminale

`scripts/local.sh start` lascia i processi in background anche chiudendo il browser o il terminale, ma non
sopravvive al riavvio. Per farli ripartire da soli all'accesso ci sono unità systemd «utente» in
`deploy/systemd/` (non attivate automaticamente):

```bash
scripts/local.sh stop
mkdir -p ~/.config/systemd/user && cp deploy/systemd/*.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now ainews-db ainews-web ainews-worker ainews-agenti ainews-scheduler
loginctl enable-linger "$USER"   # facoltativo: anche senza sessione aperta
```

Con il computer spento non si raccoglie nulla: al riavvio la garanzia delle 24 ore recupera le fonti scadute.
Per una raccolta davvero continua serve un servizio sempre acceso (vedi docs/DECISIONI.md).

## Dati dimostrativi (facoltativi)

```bash
scripts/local.sh manage load_demo    # archivio storico AlphaProof/IMO 2024 + esempi sintetici dichiarati
scripts/local.sh manage purge_demo   # li toglie
```

L'archivio storico e gli esempi sintetici sono separati dall'attualità e non entrano nel feed RSS. In «Oggi» possono
comparire al massimo due storie dell'archivio, etichettate, quando ci sono poche novità. Gli esempi sintetici mai: sono
etichettati come tali su ogni pagina.

## Pubblicare la prima storia

1. *Redazione → Coda*: scegli un candidato (c'è il motivo per cui è in coda e la spiegazione del punteggio).
2. **Modifica**: scrivi i tre livelli, le affermazioni con la loro natura (fatto, dichiarazione, misura
   indipendente, stima, scenario, interpretazione) e l'evidenza (versione del documento e punto preciso).
3. **Punteggi**: novità, solidità, impatto, utilità da 0 a 4, ciascuno con il suo perché.
4. **Anteprima** dei tre livelli, poi **Approva e pubblica**. I controlli bloccano la pubblicazione se mancano campi,
   evidenze o numeri coerenti fra i livelli, se la solidità è sotto 2 o se un tema delicato non è stato confermato.
5. La storia appare in «Oggi», nella ricerca e nel feed `/feed.xml`. Ogni modifica successiva è una nuova revisione
   numerata (aggiornamento, modifica minore o rettifica), con confronto pubblico fra versioni.

## La giornata del curatore

- **Coda → Selezione del giorno**: da 5 a 10 storie su cui lavorare, prima gli aggiornamenti di storie già
  pubblicate, poi le candidate migliori (al massimo due per gruppo di origine e tre per tema, come in Oggi).
  Per ogni storia: l'originale fra i documenti raccolti (o che cosa c'è al suo posto), l'età della fonte, da quanto
  è in coda, perché è stata scelta e **che cosa la blocca**, in quattro gruppi che possono valere insieme:
  *Manca l'originale*, *Da scrivere* (i sei campi vuoti, ciascuno con il link al punto del modulo), *Verifica
  rafforzata richiesta* (anche quando la storia è completa: la conferma di una persona non è mai data per scontata)
  e *Pronta per la decisione* (controlli superati; pubblica sempre una persona). Sotto, i prerequisiti di rete per i
  metadati DOI e il controllo delle revoche (spenti: i collegamenti restano proposte).
- **Dossier di preparazione** (scheda della storia): differenze fra le versioni dei documenti, estratti consentiti
  con il limite e le condizioni della fonte (sempre «solo estratto», mai il testo integrale), riferimenti
  all'originale, affermazioni già pubblicate, contestazioni e domande aperte. Nessun servizio a pagamento: riusa il
  materiale dell'assistente.
- **Edizione di oggi**: «Chiudi l'edizione» quando la giornata è decisa, anche con zero pubblicazioni. In «Oggi» il
  lettore vede solo lo stato (*raccolta incompleta*, *revisione ancora in corso*, *edizione chiusa*), mai titoli o
  dettagli delle proposte.
- **Domande**: i dossier per domanda (sotto).
- **Campione**: ogni giorno dieci documenti fra i *rinviati per capacità* e gli *esclusi come non pertinenti*.
  Per ciascuno scegli «meritava», «giusto lasciarlo fuori» o «non so»; puoi riammetterlo come candidato.
  Dopo almeno 8 giudizi la pagina dice se alzare il limite di candidati di una fonte o rivedere le parole chiave.
- **Valutazione alla cieca** (l'elenco della giornata si salva alla prima apertura ed è lo stesso per tutti i
  revisori e tutte le sessioni): ogni giorno gli otto proposti (con e senza risonanza) e un campione di sospese,
  rinviati, esclusi e lavori arXiv rimasti fuori, in ordine casuale e **senza punteggi né provenienza**, che
  compaiono solo dopo il giudizio («merita spazio oggi?»). `scripts/local.sh manage valuta_selezione` riassume
  Precision@8 per configurazione, casi meritevoli per gruppo e fonte, storie presenti in una sola configurazione e
  tempi di scoperta. Un campione parziale non misura il richiamo sull'intero flusso.
- **Misure**: tempo dal rilevamento all'approvazione, minuti di scrittura per storia (misurati dal modulo di
  modifica, senza JavaScript), fusioni e fusioni annullate, rettifiche, quante storie proposte arrivano in pagina.

Stati dei documenti raccolti: *candidato*, *rinviato* (oltre il limite di una raccolta: rientra se cambia o quando
si libera posto, decade dopo 7 giorni), *escluso* (non pertinente), *archivio* (già vecchio alla prima raccolta,
conservato come contesto). Per riclassificare i dati raccolti prima di questa distinzione:

```bash
scripts/local.sh manage ricalcola_selezione --prova   # mostra che cosa cambierebbe
scripts/local.sh manage ricalcola_selezione           # applica; non tocca il lavoro fatto a mano
```

## «Oggi» in un minuto e dossier per domande

- **Lettura rapida.** Da 0 a 3 novità prima dell'approfondimento della prima. Con una sola storia la copertina è la
  storia stessa: il titolo compare una volta. Ogni voce ha la domanda del lettore (se c'è, altrimenti il titolo), la
  risposta più breve, la fonte, la data del fatto distinta da quella di pubblicazione, il livello di evidenza
  (*Verificato*, *Dichiarato*, *Contestato*), il *Dubbio aperto* e l'accesso diretto a In breve, Capire e Tecnico.
  Tutto viene dalla stessa revisione pubblicata: tre campi facoltativi del modulo (*domanda del lettore*, *risposta
  più breve corretta*, *limite principale*), con gli stessi controlli sui numeri; vuoti, si usano il sommario e la
  prima frase di «Cosa resta incerto». Le rettifiche stanno in copertina e in cima alla pagina.
- **Dossier per domande** (`/domande/<slug>/`, da Dossier, Esplora, dalla storia e da Oggi): la risposta di oggi, la
  data dell'ultima verifica delle fonti, la notizia che l'ha cambiata, il dubbio principale, il prossimo controllo,
  le prove (affermazioni di revisioni pubblicate di storie collegate, mai bozze né esempi sintetici), le tappe e la
  storia «Prima pensavamo / Ora sappiamo / Questa è la prova». Le versioni pubblicate sono immutabili e restano
  leggibili (`?versione=N`). Una nuova fonte, un segnale o una nuova revisione pubblica su una storia collegata
  mettono il dossier in revisione: la risposta cambia solo con una nuova versione approvata in Redazione → Domande.
  Domande e versioni si scrivono nell'amministrazione.

```bash
scripts/local.sh manage prepara_dossier_lean   # prima domanda, come bozza, dalla revisione pubblicata di Cogentic
scripts/local.sh manage tempi_redazione --uscita docs/misure/TEMPI-REDAZIONE-…md   # osservato e simulato
```

Attenzione: `scripts/local.sh manage` rilegge `.env`, quindi `POSTGRES_DB=… scripts/local.sh manage …` usa
comunque il database principale. Per una copia: `set -a; source .env; set +a; POSTGRES_DB=copia .venv/bin/python
manage.py …`, e controllare il nome del database prima di scrivere.

## Risonanza: che cosa circola davvero

Oltre ai quattro punteggi editoriali, ogni storia recente (candidate, in lavorazione, pubblicate **e sospese**) ha
una **risonanza** da 0 a 4, ricalcolata ogni 2 ore:

- **eco interna** (senza rete): quante fonti *indipendenti* del registro rimandano allo stesso documento negli
  ultimi 7 giorni. Contano solo le riprese recenti: l'archivio, il recupero storico e un documento pubblicato
  prima della finestra non contano, e un link tolto dalla fonte smette di contare;
- **Hacker News**: la discussione con più punti il cui indirizzo, normalizzato, dà **la stessa chiave** del
  documento (mai un confronto per sottostringa) e che non è anteriore al documento. Il punteggio usa i punti; i
  commenti si mostrano come contesto. Si conserva l'indirizzo trovato, così ogni abbinamento è verificabile;
- **Hugging Face Daily Papers**: voti della comunità sui paper arXiv;
- **GitHub**: crescita delle stelle al giorno, con il collegamento al repository da cui viene la crescita.

Le chiavi distinguono una **release** dal suo progetto (`release:vllm-project/vllm@v0.36.0` non è
`repo:vllm-project/vllm`): le stelle si misurano sul progetto, le discussioni sulla release precisa.

Ogni misura registra il proprio esito (trovato, nessun riscontro, errore, non applicabile) e la Redazione mostra
data e copertura. **Un errore di rete non è disinteresse**: «solida ma ancora ignorata» compare solo dopo una misura
esterna completa. Le visualizzazioni non sono pubbliche per quasi nessuna piattaforma e non vengono stimate.

La risonanza **non cambia** novità, solidità, impatto e utilità, non rende pubblicabile nulla e non tocca le
sospensioni. Serve a tre cose:

- **selezione del giorno in due corsie**: metà dei posti va al solo valore editoriale e la popolarità non può
  toglierli; gli altri seguono il valore più un peso limitato (`weight` = 4 punti per livello, al massimo 16 su 100)
  che vale solo se la misura ha meno di 24 ore e la storia è nella finestra di 7 giorni;
- **recupero dei rinviati**: fino a 5 documenti al giorno *rinviati per capacità* che almeno due fonti
  indipendenti stanno riprendendo;
- **avvisi in Redazione**: *molto discussa, poco verificata* (risonanza ≥ 3, solidità ≤ 1); *picco su una sola
  piattaforma* (Hacker News ≥ 200 punti, Hugging Face ≥ 80 voti o GitHub ≥ 300 stelle al giorno, osservati da meno
  di 24 ore, solidità ≤ 2): è un avviso separato dal bonus, perché una piattaforma da sola vale al massimo 2 punti;
  *possibile svolta da verificare* (novità + impatto ≥ 7, solidità ≤ 2), **solo dopo il punteggio del curatore**:
  i punteggi automatici arrivano al massimo a 3 + 3; *solida ma ancora ignorata*.

**Dati scaduti e coda delle misure.** Ogni osservazione esterna vale 24 ore dall'ora in cui è stata fatta, per
piattaforma e oggetto; un errore non rinnova la misura. La Redazione distingue «trovato sotto soglia», «nessun
riscontro», «misura incompleta» e «dato scaduto»: «nessuna ripresa o discussione rilevata» compare solo dopo una
ricerca completa e recente. Le storie si misurano in coda: prima le mai misurate, poi quelle con il dato più vecchio,
30 per giro; la pagina «Misure» mostra quante sono in attesa.

Soglie e pesi sono in `AINEWS["RESONANCE"]` (`ainews/settings.py`); i segnali esterni si spengono con
`AINEWS_RESONANCE_NETWORK=false`.

```bash
scripts/local.sh manage shell -c "from apps.newsroom.resonance import refresh; print(refresh())"   # a mano
scripts/local.sh manage misura_selezione --etichetta oggi   # flusso, copertura, abbinamenti, selezione con e senza risonanza
scripts/local.sh manage ricalcola_selezione --solo-riviste  # riapplica solo la regola sulle riviste di ML
```

Le misure sono salvate in `docs/misure/` (JSON, con impronta del codice e degli ingressi).

**Confronto riproducibile fra due versioni del codice** (stessi ingressi, stesso istante, senza rete):

```bash
scripts/local.sh backup                                           # oppure un backup esistente
scripts/local.sh restore backup/FILE.dump ainews_confronto_a      # un database di prova per versione
POSTGRES_DB=ainews_confronto_a AINEWS_RESONANCE_NETWORK=false \
  scripts/local.sh manage misura_selezione --istante 2026-12-26T18:04:48Z --ricalcola-risonanza --etichetta A
# … lo stesso con l'altra versione del codice e un altro database …
scripts/local.sh manage confronta_misure docs/misure/A.json docs/misure/B.json --uscita docs/misure/CONFRONTO-A-B.md
```

`confronta_misure` dice se gli ingressi coincidono (documenti, versioni, segnali) e genera le tabelle dai soli JSON.
Una misura sul database in uso con `--istante` nel passato tiene separati gli arrivi successivi
(`arrivati_dopo_l_istante`). Confronti salvati: `docs/misure/CONFRONTO-20261226T180448Z-v6-v7.md` (settima
iterazione), `CONFRONTO-20261226T180448Z-v7-centralita.md` e, con le sue correzioni, `CONFRONTO.md` (sesta).

Per giudicare un campione di documenti con un metodo ripetibile:
`scripts/local.sh manage campione_documenti --fonte jmlr --stato archivio --motivo "prima escluso" -n 20 --nome X`.

## Livelli di evidenza scientifica e conferme

Lo stato delle evidenze distingue i casi che la selezione non deve confondere:

| Caso | Stato | Solidità iniziale |
|---|---|---|
| Preprint (arXiv) | «Preprint non revisionato» | 2 |
| Articolo di rivista con revisione paritaria (JMLR, JAIR) | «Pubblicato con revisione paritaria» | 3 |
| Uscita di un volume di atti (PMLR) | «Volume di atti di conferenza pubblicato»: attesta il volume, non valuta i singoli lavori | 2 |
| Risultato replicato da altri | «Replica indipendente»: lo decide il curatore, con la fonte della replica | — |
| Possibile svolta non ancora verificata | avviso in Redazione dopo il punteggio del curatore (novità + impatto ≥ 7, solidità ≤ 2) | — |

Le riviste e gli atti di machine learning non passano dal filtro a parole chiave: in un campione di 25 articoli JMLR
che il filtro scartava, tutti e 25 erano lavori di machine learning. Un secondo campione, riproducibile (20 su 131, seme fisso,
`docs/misure/campione-jmlr-20261226.json`), dà 14 lavori di ML e 6 incerti (ottimizzazione e statistica), nessuno
estraneo. La pertinenza al machine learning non è l'importanza per il lettore: quella colonna resta al curatore.

**Conferme e smentite.** Ogni affermazione si controlla per tipo, ruolo, posizione e provenienza delle evidenze:

| Tipo | Che cosa serve per approvare |
|---|---|
| Fatto, misura indipendente | una fonte originale (non una segnalazione) che la **sostiene**, con ruolo «primaria» o «conferma» |
| Dichiarazione attribuita | una fonte originale che la sostiene, anche come «ripresa» della stessa origine |
| Stima, interpretazione, scenario | almeno un'evidenza che la sostiene o la chiarisce (anche «contesto») |

Una smentita non è una conferma: le sole contestazioni non fondano nulla, e una contestazione resta visibile come
avviso. Newsletter, social, interviste e aggregatori non bastano mai da soli. Togliere dal modulo l'ultima fonte a
favore si può (la bozza si salva incompleta), ma la revisione non si pubblica finché non se ne aggiunge un'altra.
Controllo in sola lettura su quanto è già pubblicato:
`scripts/local.sh manage controlla_affermazioni` (con `--anche-superate` anche le revisioni precedenti).

## Originale scientifico: DOI e arXiv

Nella scheda di ogni storia, «Cerca nei registri» propone il collegamento all'originale per ogni DOI o
identificativo arXiv che si trova **nell'indirizzo** del documento, **nei suoi link** o **negli identificativi
dichiarati dalla fonte**. I DOI citati nel testo e i link di un documento che collega più di due lavori (una
bibliografia) non diventano proposte. La scheda mostra separati:

- **pubblicazione** dell'originale (Crossref per i DOI, arXiv per i preprint);
- **segnalazione** da parte della fonte che ce l'ha fatto scoprire;
- **acquisizione** da parte della nostra raccolta.

E segnala che cosa controllare: titolo che somiglia poco a quello della storia (probabile lavoro citato), rettifiche
registrate, originali in conflitto, versione pubblicata dichiarata da arXiv. Il curatore conferma o respinge;
**la conferma non cambia solidità, livello di evidenza o pubblicazione**: un DOI non certifica revisione paritaria,
replica o sostegno a una specifica affermazione. Si salvano solo i metadati bibliografici, mai l'abstract.
Crossref si interroga senza registrazione e senza indirizzo email (accesso pubblico, cache di 30 giorni); l'API
arXiv con l'eccezione documentata della fonte arXiv (una richiesta ogni 3 secondi), dopo aver cercato fra i
documenti già raccolti.

```bash
scripts/local.sh manage collega_originali                 # trova gli identificativi delle storie recenti, senza rete
scripts/local.sh manage collega_originali --storia 78 --rete   # legge i registri per una storia
scripts/local.sh manage collega_originali --rete --segui-confermati   # ricontrolla anche i DOI confermati
```

## Centralità dell'IA

Per le fonti generaliste (istituzioni, giornali, segnalazioni) il punteggio preliminare distingue se l'IA è
**il tema** (nel titolo), **un'applicazione concreta** (più riferimenti, già all'inizio del testo) o **una menzione
accessoria** (un riferimento a metà o in fondo, assente dal titolo). Nel terzo caso l'impatto non si attribuisce
all'IA e vale 1. È rilevanza dell'evento, distinta dall'affidabilità della fonte: la solidità non cambia. Per
laboratori, archivi di ricerca, riviste e repository l'IA è il tema per definizione.

```bash
scripts/local.sh manage ricalcola_punteggi --prova   # che cosa cambierebbe nelle storie aperte
scripts/local.sh manage ricalcola_punteggi           # applica; non tocca le storie già valutate dal curatore
```

## Spiegazioni visive

Ogni revisione può avere una **spiegazione visiva** specifica della notizia (campo nel modulo di modifica, con tre
modelli pronti). Quando c'è, prende il posto della curva decorativa in copertina, sia in «Oggi» sia nella pagina
della storia. Tre tipi, per le domande più frequenti del lettore:

- `benchmark` — *questo risultato è davvero migliore?* Barre, soglie e, se si indica quanti problemi conta il test,
  il margine dovuto al caso (calcolo indicativo e dichiarato: errore standard di una proporzione). Se le condizioni
  di prova sono diverse, la figura lo dice.
- `prova` — *come si arriva a una dimostrazione verificata?* Ogni passo ha uno stato: fatto, dichiarato dalla fonte,
  solo in parte, non indicato, assente.
- `meccanismo` — *come funziona?* Da 2 a 6 passi, con eventuali cicli («se fallisce si torna al passo 2»).

La figura è completa anche senza JavaScript e ha un testo equivalente; «Rivedi passo per passo» la ripercorre
solo a comando, e con movimento ridotto non anima nulla. Le etichette sono testo HTML, quindi restano leggibili
sul telefono. I numeri disegnati (valori, soglie, numero di problemi) devono comparire nelle affermazioni con
evidenza, altrimenti la revisione non si pubblica. La spiegazione fa parte della revisione: entra nel confronto
fra versioni e nella cronologia.

Per l'archivio dimostrativo caricato prima di questa funzione: `scripts/local.sh manage shell -c "from
apps.newsroom.demo import add_demo_explainers; add_demo_explainers()"` (pubblica una modifica minore sulle due
storie dimostrative).

## Redazione assistita (facoltativa, spenta)

L'assistente prepara una bozza nei tre livelli con affermazioni legate alle evidenze: ogni affermazione deve
riportare una citazione che si trova parola per parola nel testo raccolto, altrimenti viene scartata. Indica
possibili conferme o contraddizioni fra i documenti raccolti, propone una grafica quando ci sono numeri
confrontabili e può proporre una spiegazione visiva: la tiene solo se è valida e ogni suo numero è sostenuto dalle
affermazioni con citazione verificata. **Non pubblica mai**: la bozza va controllata e approvata come le altre. Non sovrascrive una
bozza già modificata a mano. Ogni bozza ha un costo, per questo è spento.

```bash
uv sync --extra ai                       # libreria Anthropic
ant auth login                           # oppure imposta ANTHROPIC_API_KEY
# in .env:
AINEWS_ASSISTANT=1                       # pulsante «Prepara la bozza con l'assistente» nella scheda della storia
AINEWS_ASSISTANT_DAILY=5                 # facoltativo: bozze preparate ogni mattina per la selezione del giorno
scripts/local.sh manage prepara_bozze --prova   # elenca le storie che preparerebbe, senza chiamate
```

Modello predefinito `claude-opus-5-5` (`AINEWS_ASSISTANT_MODEL`), sforzo `high` (`AINEWS_ASSISTANT_EFFORT`).
L’automatismo dei link al codice è separato e spento. con `AINEWS_AUTO_MINOR=1`, quando su una storia già
pubblicata compare il link al codice (testo invariato), il sito pubblica da solo una modifica minore non annunciata
con il link. Non vale per i temi delicati né se c'è una bozza aperta.

## Prove automatiche

```bash
uv run pytest                      # suite locale, ripetibile, senza rete (371 prove)
uv run pytest -m network           # prova separata contro le fonti reali (15 prove)
uv run playwright install chromium # una volta sola
uv run pytest -m browser           # telefono e computer in Chromium; schermate in docs/schermate/ (35 prove)
uv run ruff check .                # controllo statico
```

Le sei prove del revisore sono in `tests/test_revisione.py`, le dodici sulla risonanza in
`tests/test_revisione_risonanza.py`, le quindici della sesta revisione in `tests/test_revisione_sesta.py`; i file
originali restano in `docs/revisione/` e si eseguono anche da lì
(`uv run pytest docs/revisione/prove_sesta_iterazione.py docs/revisione/prove_risonanza.py`).
Le schermate della lavagna interattiva e dei percorsi illustrati sono in `docs/schermate/lavagna/`.
Il confronto delle versioni precedenti è in `docs/schermate/confronto/`.

La suite crea e distrugge un database di prova: serve PostgreSQL acceso (`scripts/local.sh db-start`).
Per eseguire più parti insieme, dai a ciascuna un nome diverso (`POSTGRES_DB=ainews_p1 uv run pytest tests/…`).

## Backup e ripristino

```bash
scripts/local.sh backup                                   # backup/ainews-AAAAMMGGTHHMMSSZ.dump (permessi 600)
scripts/local.sh restore backup/FILE.dump ainews_prova    # prova di ripristino in un database NUOVO
scripts/local.sh restore backup/FILE.dump ainews_prova --sostituisci   # elimina e ricrea il database di prova specificato
scripts/local.sh stop && scripts/local.sh restore backup/FILE.dump ainews --sostituisci   # ripristino vero
```

Il database va sempre indicato. Il database in uso (`POSTGRES_DB`, qui `ainews`) si sovrascrive solo con
`--sostituisci` e a sito, worker e scheduler fermi; prima del ripristino ne viene salvata una copia in
`backup/prima-del-ripristino-….dump`, così l'operazione si può annullare.

## Docker Compose (alternativa, non provata qui)

In questo ambiente Docker non era disponibile, quindi i file sono scritti ma non collaudati:

```bash
cp .env.example .env    # imposta DJANGO_SECRET_KEY e POSTGRES_PASSWORD
docker compose up -d --build
docker compose exec web python manage.py createsuperuser
docker compose down     # i dati restano nel volume dbdata
```

## Struttura

| Cartella | Contenuto |
|---|---|
| `apps/sources` | registro fonti, client HTTP prudente, robots.txt, parser, acquisizione e salute |
| `apps/newsroom` | storie, revisioni immutabili, affermazioni ed evidenze, pipeline, console di redazione |
| `apps/jobs` | coda persistente su PostgreSQL, worker e scheduler |
| `apps/public` | pagine pubbliche, ricerca e filtri, RSS, grafiche |
| `apps/library` | risorse e percorsi di «Impara», con verifica periodica dei link |
| `fixtures/` | istantanea reale dei feed per la modalità offline |
| `tests/` | prove automatiche |
| `docs/` | decisioni, schermate del collaudo |
| `docs/editoriale/` | direzione creativa, voce, strategia e calendario, ricerca, controllo editoriale |

## Lettura, grafica e canali social · 27 dicembre 2026

Vedi [studio e linee guida](docs/brand/STUDIO.md), [identità visiva](docs/brand/AI-News-Identita.pdf) e [revisione della versione 7](docs/revisione/REVISIONE_SETTIMA_ITERAZIONE.md).

- Il sito usa la spiegazione approvata quando presente. In alternativa `apps/public/visuals.py` sceglie una figura basata su contenuti compatibili. Il caso Cogentic comprende una spiegazione delle verifiche e un confronto dei due limiti in «Capire». Per le storie senza dati adatti resta la curva tematica. Rigenera gli SVG con `python scripts/visuals.py`.
- Nei Salvati si può rivelare la risposta dopo aver provato a ricordare, quindi chiedere un ripasso tra 24 ore. I promemoria sono locali e compaiono alla visita successiva dei Salvati. Non partono messaggi. Se cambia la revisione, il ripasso torna in evidenza.
- In assenza di novità giornaliere l'apertura predefinita segnala il passaggio alla settimana se contiene storie. Il filtro esplicito `?finestra=24h` resta rigoroso.
- La ricerca locale di DOI e arXiv è pianificata ogni giorno. Le richieste ai registri sono opzionali tramite `AINEWS_ORIGINALS_NETWORK=true` oppure il pulsante in Redazione. Gli originali confermati o respinti vengono esclusi dai successivi giri automatici.
- La sessione di valutazione congela gli elementi mostrati per la giornata. Il campo `quota_decisi` conserva la quota sui soli voti definitivi. `precision_at_8` ha valore solo per liste di otto decisioni definitive per revisore, configurazione e giorno.

### Preparazione dei materiali

Con `AINEWS_SOCIAL_EXPORT=true` (predefinito) l'evento di pubblicazione accoda `prepare_social` sul worker locale per ogni revisione di attualità. In seguito alla traduzione il worker completa le lingue mancanti. Il rendering usa Chromium senza accesso di rete, file tipografici locali e la versione pubblicata. Sono esclusi bozze, archivio, esempi sintetici e recuperi storici. Ogni lingua richiede un catalogo completo dei testi necessari alla storia. I file non costituiscono un'approvazione delle traduzioni. Un testo che non entra nel formato provoca un errore esplicito, senza tagliare le qualifiche o le avvertenze.

In ambiente locale Playwright è già nel gruppo di sviluppo. Per un ambiente senza dipendenze di sviluppo usare `uv sync --frozen --no-dev --extra social` e installare Chromium nel contesto dell'utente worker. Web e worker devono condividere `.runtime/social/`. Il Compose aggiornato prevede il volume dedicato.

```sh
.venv/bin/python -m playwright install chromium --only-shell
scripts/local.sh manage prepara_social --storia 43
scripts/local.sh manage prepara_social --storia 43 --lingua it
```

Ogni pacchetto registra in `tempi.json` secondi di generazione e dimensione (circa 1 secondo per lingua sulla storia
Cogentic, più l'avvio di Chromium). Ogni settimana `rotate_social` toglie i pacchetti delle revisioni non più
pubblicate dopo 30 giorni: quelli della versione pubblicata restano sempre. Senza `--storia` si rigenerano tutte le storie di attualità pubbliche. Il percorso è `.runtime/social/<id-revisione>/<lingua>/`. Il download dalla scheda di Redazione richiede personale autenticato. L’anteprima JPEG per la condivisione è pubblica per la sola revisione corrente. L'indice delle anteprime e i pacchetti si aggiornano alla revisione successiva. Le copie già distribuite devono essere corrette separatamente.

Impostare `AINEWS_SITE_URL` sul dominio pubblico HTTPS e rigenerare i pacchetti al lancio. Fino ad allora le didascalie rinviano alla fonte, mentre `fonti.json` conserva anche l'indirizzo locale per il collaudo. Le variabili opzionali `AINEWS_INSTAGRAM_URL`, `AINEWS_LINKEDIN_URL`, `AINEWS_YOUTUBE_URL` e `AINEWS_BLUESKY_URL` accettano gli indirizzi HTTPS dei profili già verificati dalla redazione e li espongono nel footer e nei dati strutturati. Riavviare i processi dopo aver modificato la configurazione.

`scripts/brand_kit.py` esporta guida, avatar e banner utilizzando le schermate di riferimento in `docs/brand/`. `scripts/video_cogentic.py` esporta l'esempio verticale e gli SRT locali con FFmpeg e libx264. Il video è un esempio editoriale specifico in italiano, separato dalla preparazione automatica delle immagini. Nessun programma invia file ai social.
