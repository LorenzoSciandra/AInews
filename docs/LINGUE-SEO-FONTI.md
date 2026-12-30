# Lingue, indicizzazione e fonti di AI News

## Cosa vede il lettore

Aprendo la home, il sito usa la preferenza salvata oppure cerca la prima lingua disponibile in `Accept-Language`, comprese le varianti regionali. In assenza di una corrispondenza usa l’italiano. Il menu nella testata permette di cambiare lingua anche senza JavaScript. Conserva pagina, filtri e livello di lettura. La scelta esplicita dura un anno in un cookie di prima parte. Gli indirizzi interni mantengono la lingua del link condiviso.

L’italiano conserva gli URL esistenti. Le altre edizioni sono in [/en/](http://127.0.0.1:8000/en/), [/fr/](http://127.0.0.1:8000/fr/), [/es/](http://127.0.0.1:8000/es/) e [/de/](http://127.0.0.1:8000/de/). Ogni edizione offre il proprio `feed.xml`. La ricerca comprende anche titoli tradotti, sintesi e nomi dei temi. La lingua di una risorsa in Impara continua a descrivere il corso o il libro originale. La redazione resta in italiano.

## Nuove pubblicazioni

Il sito legge i cataloghi JSON in `apps/public/locales` sul server. L’installazione locale ha i modelli in `.runtime/translation`. Dopo una pubblicazione, anche minore, il worker riceve un’attività `translate_public`. Esporta le revisioni pubbliche e gli altri testi visibili, traduce i segmenti mancanti e sostituisce ogni catalogo in modo atomico. Il sito legge il nuovo catalogo senza riavvio. I file devono essere scrivibili dal worker e condivisi con il processo web. Includerli nel backup insieme al database, soprattutto dopo correzioni manuali.

I modelli Argos vengono eseguiti con CTranslate2 e SentencePiece. Il percorso passa dall’italiano all’inglese e poi dall’inglese alle altre lingue. La traduzione viene indicata come automatica e si può tornare all’originale. Le cifre devono restare nella stessa sequenza. Questo controllo non verifica significato, simboli, unità o attribuzioni. **Rivedere sempre i titoli, le negazioni, le formule e le citazioni prima del lancio**, soprattutto per i contenuti tecnici. Le traduzioni non modificano le revisioni approvate. I titoli bibliografici e quelli dei documenti esterni rimangono riconoscibili in originale.

Quando cambia il registro delle fonti (note, licenze, eccezioni), `bootstrap` accoda la stessa attività: le note delle fonti non restano in italiano nelle edizioni tradotte.

**Correzioni manuali del 26 dicembre 2026.** Le note delle sei fonti aggiunte nelle ultime due iterazioni sono state scritte a mano in inglese, francese, spagnolo e tedesco. La traduzione automatica dava errori che cambiano il senso: «collana» diventava «necklace», gli «atti» di una conferenza «acts», «scraping» diventava «gratter», «raspar» o «Schaben», e un indirizzo veniva alterato in `rss.xml` → `rsss.xml`. In spagnolo «feed» veniva tradotto con «alimentación» o «pienso» (mangime) anche in sette note già pubblicate, corrette nello stesso modo. Prima del lancio conviene rivedere tutte le note di «Fonti e metodo» con un glossario fisso (feed, scraping, crawler, robots.txt, preprint, atti).

Se un testo manca, resta in italiano. Quando mancano parti del corpo principale di una storia, la sua variante resta fuori dalla sitemap e riceve `noindex`. Per rivedere il risultato, cercare il testo italiano come chiave nel file della lingua e sostituire solo il valore. La generazione incrementale conserva le correzioni finché il testo italiano resta nel catalogo. Non modificare i file durante una generazione.

### Installazione su un altro computer

I cataloghi esistenti funzionano senza scaricare alcun modello. Per tradurre le pubblicazioni future, dopo aver preparato il database del sito, eseguire dalla cartella del progetto con un solo processo di traduzione attivo.

```bash
scripts/setup-lingue.sh
.venv/bin/python manage.py catalogo
.runtime/translation/venv/bin/python scripts/traduci.py
```

Per aggiornare i cataloghi dopo modifiche ai modelli HTML o alla biblioteca bastano gli ultimi due comandi. Al primo avvio riavviare web e worker per rilevare il nuovo ambiente. Per sospendere le traduzioni impostare `AINEWS_LOCAL_TRANSLATION=false` e riavviare i processi. La funzione è indipendente dall’assistente redazionale. Il download iniziale richiede rete, la traduzione lavora in locale.

### Aggiungere una lingua

Scegliere una coppia dall’inglese verso la nuova lingua nell’[indice dei modelli Argos](https://github.com/argosopentech/argospm-index). Verificare condizioni e disponibilità. Il programma usa pacchetti con `sentencepiece.model` e cartella `model`. Installare il pacchetto con `scripts/setup-lingue.sh en_XX-V_V`, sostituendo il codice in minuscolo e la versione con quelli effettivi. Per il portoghese, ad esempio, generare il catalogo con `.runtime/translation/venv/bin/python scripts/traduci.py en pt`, rivederlo e aggiungere `AINEWS_EXTRA_LANGUAGES=pt=Português` a `.env`. Riavviare web e worker. Verificare anche la localizzazione delle date in Django. Lingue con scrittura da destra a sinistra richiedono un adattamento grafico. Non tutte le lingue hanno un modello compatibile.

## Lancio sul dominio pubblico

1. Configurare il dominio HTTPS in `AINEWS_SITE_URL`, l’host in `DJANGO_ALLOWED_HOSTS` e l’origine completa in `DJANGO_CSRF_TRUSTED_ORIGINS`. Impostare `DJANGO_DEBUG=false` e `AINEWS_SECURE_COOKIES=true`. Usare `AINEWS_BEHIND_HTTPS_PROXY=true` solo se il proxy di fiducia gestisce correttamente l’intestazione del protocollo. Eseguire `.venv/bin/python manage.py check --deploy` e controllare i risultati. Eliminare ogni riferimento a localhost dalla configurazione pubblica.
2. Verificare che gli URL pubblici restituiscano HTML completo anche senza JavaScript. Controllare i tag `canonical`, i [rimandi reciproci tra lingue](https://developers.google.com/search/docs/specialty/international/localized-versions) e il titolo visibile. Su un eventuale CDN rispettare `Vary` per lingua e cookie, evitando di memorizzare il reindirizzamento personale della home.
3. Controllare [robots.txt](http://127.0.0.1:8000/robots.txt), [sitemap generale](http://127.0.0.1:8000/sitemap.xml) e [sitemap News](http://127.0.0.1:8000/news-sitemap.xml). Le pagine sintetiche, le bozze, i filtri di ricerca e le pagine personali non sono nella sitemap. La [sitemap News](https://developers.google.com/search/docs/crawling-indexing/sitemaps/news-sitemap) usa la prima pubblicazione nelle ultime 48 ore. Una revisione non rinnova la data. Il limite corrente è di 1.000 voci News, incluse le lingue. Se il sito cresce oltre tale soglia o la sitemap generale si avvicina a 50.000 URL, dividere le mappe in più file.
4. Verificare il dominio in [Google Search Console](https://search.google.com/search-console/) e [Bing Webmaster Tools](https://www.bing.com/webmasters/), quindi inviare le due sitemap. Validare un articolo per lingua con il [test dei risultati avanzati](https://search.google.com/test/rich-results). I dati [NewsArticle e Article](https://developers.google.com/search/docs/appearance/structured-data/article) descrivono titolo, date, lingua, redazione, sezioni e fonti. Le figure sono disegnate dal sito. Manca ancora una copertina fotografica o illustrata per la condivisione di ciascun articolo.
5. Monitorare URL scoperti, pagine indicizzate, motivi di esclusione, query e clic per lingua. [Chiedere una scansione](https://developers.google.com/search/docs/crawling-indexing/ask-google-to-recrawl) delle pagine principali dopo il lancio. La scansione può richiedere giorni o settimane. L’invio di una sitemap non garantisce indicizzazione o posizione.

## Nuovi canali

La pagina [Fonti e metodo](http://127.0.0.1:8000/fonti/) mostra la modalità di ogni fonte. Su un database già inizializzato usare `.venv/bin/python manage.py bootstrap --new-sources-only` per inserire le fonti mancanti senza riscrivere biblioteca o configurazioni esistenti.

| Canale | Raccolta | Criterio |
| --- | --- | --- |
| [Hacker News](https://news.ycombinator.com/rss) | Ogni ora | Titoli e link del feed, filtro IA, nessuna importazione dei commenti. Il feed non copre tutti i post. Si rispetta la [pausa di 30 secondi](https://news.ycombinator.com/robots.txt). |
| [Lex Fridman Podcast](https://lexfridman.com/podcast/) | Ogni 6 ore | Ultime 12 puntate del feed ufficiale, filtro per titolo. Nessun download di audio o trascrizioni. |
| [GitHub Releases](https://docs.github.com/en/rest/releases/releases) | Ogni 3 ore per Transformers, vLLM e PyTorch | Dieci release recenti per progetto. Lean 4 conserva la cadenza precedente. Distinguere le anteprime dalle versioni stabili. |
| Reddit | Manuale | r/MachineLearning e r/LocalLLaMA. Prima di automatizzare serve un accesso conforme alle [regole API](https://support.reddithelp.com/hc/en-us/articles/16160319875092-Reddit-Data-API-Wiki). |
| LinkedIn | Manuale | Stanford HAI e Hugging Face. L’[API dei post](https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api) richiede permessi specifici. |
| [Latent Space · AINews](https://latent.space/feed) | Ogni 6 ore | Feed Substack: solo titolo, link e un estratto di 600 caratteri (le condizioni di Substack vietano scraping e copie di porzioni significative). Il riepilogo AINews di smol.ai esce ora qui: `news.smol.ai/rss.xml` è fermo al 9 settembre 2026. Segnalazione, non fonte primaria. |
| [The AI Optimist](https://www.theaioptimist.com/feed) | Ogni 12 ore | Newsletter Substack di opinione (Declan Dunn) su IA e lavoro creativo, stesse regole. Verificare che sia la newsletter intesa. |
| [The Batch](https://www.deeplearning.ai/the-batch/) | Manuale | Nessun feed; condizioni d'uso solo personali e non commerciali, robots.txt esclude i crawler di IA. Chiedere a DeepLearning.AI un consenso scritto prima di automatizzare. |
| [JMLR](https://jmlr.org/jmlr.xml) | Ogni giorno | Rivista con revisione paritaria, accesso aperto. Il feed indica solo l'anno: vale la data del primo rilevamento. Nessun filtro a parole chiave: una rivista di machine learning è pertinente per definizione (25 su 25 nel campione degli esclusi). Un ritocco cosmetico a un articolo archiviato non lo fa rientrare. |
| [JAIR](https://www.jair.org/) | Ogni giorno | Rivista con revisione paritaria, accesso aperto (feed OJS con date). |
| [PMLR](https://proceedings.mlr.press/feed.xml) | Ogni giorno | Un elemento per volume di atti (ICML, COLT, AISTATS, CoRL…): stato «Volume di atti di conferenza pubblicato», solidità 2. Attesta l'uscita del volume, non la valutazione di un singolo lavoro (la revisione segue le regole di ciascuna conferenza, vedi le [FAQ PMLR](https://proceedings.mlr.press/faq.html)). I record di volume non riportano autori. |
| Nature Machine Intelligence | Candidata | nature.com risponde 503 al nostro programma di raccolta anche per robots.txt: non lo aggiriamo. Chiedere l'accesso a Springer Nature. |
| OpenReview (ICLR, TMLR) | Candidata | L'API chiede una verifica anti-bot: serve un accesso autorizzato. |
| ACL Anthology, NeurIPS Proceedings | Manuale | Nessun feed. |
| YouTube | Manuale | Lex Fridman e 3Blue1Brown. Il [robots.txt](https://www.youtube.com/robots.txt) esclude il percorso dei feed video. Per un’integrazione autorizzata valutare le [notifiche ufficiali](https://developers.google.com/youtube/v3/guides/push_notifications) con un endpoint pubblico. |

In Redazione → Inserimento manuale scegliere il canale, inserire il link diretto e la data di controllo. Una segnalazione social o un’intervista parte con solidità 1 e richiede una verifica. Ogni affermazione che si basa su questi canali blocca l’approvazione finché una fonte originale non la **sostiene** (ruolo «primaria» o «conferma», posizione «supporta»). Una contestazione non è una conferma: non sblocca nulla e resta visibile. Collegare un documento originale e controllare la corrispondenza delle prove. Il software verifica la presenza del riferimento, la redazione ne valuta la qualità. Una ripresa della stessa notizia su due piattaforme non costituisce una conferma indipendente.

## Substack: disponibilità del feed e usi consentiti

Le due cose vanno tenute separate.

- **Disponibilità.** Le pubblicazioni Substack espongono un feed RSS pubblico in `/feed`. Per Latent Space e The AI Optimist il feed è raggiungibile e robots.txt lo consente (è escluso solo `/feed/private`). La pagina di aiuto di Substack sui feed RSS ha risposto 403 al nostro programma il 26 dicembre 2026: non l'abbiamo letta e non riprovata.
- **Usi consentiti.** Le [condizioni d'uso](https://substack.com/tos) (aggiornate il 6 ottobre 2026) vietano di fare crawling, scraping o spidering di qualsiasi pagina, con mezzi manuali o automatici, e di copiare o conservare porzioni significative dei contenuti. Vietano anche di copiare o distribuire contenuti altrui senza il consenso del titolare. I contenuti restano degli autori. La licenza concessa agli altri utenti vale «nei limiti delle funzionalità di Substack». Le condizioni non nominano feed RSS, aggregatori né citazioni brevi con attribuzione.

Che cosa facciamo: leggiamo solo il feed, non visitiamo le pagine, conserviamo titolo, link e un estratto di 600 caratteri. Il limite è tecnico. **Prima del lancio pubblico va chiarito il permesso di riuso dell'estratto**, con gli autori o con Substack. Fino ad allora l'estratto serve alla redazione per decidere, e sul sito si pubblicano solo sintesi originali con link. Gli editori non sono stati contattati.

## Registri bibliografici (non sono fonti)

Crossref e l'API arXiv non alimentano la raccolta: si interrogano solo dalla scheda di una storia, o con
`collega_originali --rete`, per proporre il collegamento all'originale scientifico. Il sito non pubblica nulla di
quanto leggono finché il curatore non lo usa in una revisione.

- **Crossref (api.crossref.org):** uso pubblico senza registrazione; i metadati sono descritti come quasi tutti
  liberi da diritti e riutilizzabili per qualunque scopo, mentre gli abstract possono avere diritti di editori o
  autori. Salviamo solo i metadati bibliografici, mai l'abstract. Nessun indirizzo email nelle richieste (accesso
  pubblico, limite di 5 ricerche di DOI al secondo; noi ne facciamo al massimo una al secondo, con cache di 30
  giorni). Fonte: documentazione Crossref sulla REST API, letta il 26/12/2026.
- **API arXiv:** stessa eccezione documentata della fonte arXiv (condizioni d'uso dell'API, una richiesta ogni 3
  secondi), usata solo se l'identificativo non è già fra i documenti raccolti.

I testi della Redazione sono solo in italiano: queste funzioni non aggiungono testi pubblici da tradurre.
