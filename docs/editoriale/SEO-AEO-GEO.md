# AI News · Farsi trovare e citare

28 dicembre 2026 · versione 1.0 · discende dalla [strategia](STRATEGIA.md)

Riguarda i motori di ricerca e gli assistenti che rispondono citando pagine web. Il principio è uno: **una pagina che si legge bene e dice da dove viene ogni fatto è già la forma più citabile**. Non scriviamo una seconda versione per le macchine.

## Stato attuale

**Visibilità: nulla, e non misurabile.** Il sito gira su un computer locale e non è pubblico. Nessun motore o assistente può leggerlo, quindi la prova sulle domande qui sotto non è stata fatta. Mancano anche dati sui volumi di ricerca. Tutto ciò che segue è preparazione.

## Punteggio nei cinque strati

Da 0 a 3. È un giudizio basato sul codice e sulle pagine, non una misura di risultati.

| Strato | Voto | Che cosa c'è | Che cosa manca |
|---|---:|---|---|
| Contenuto estraibile | 3 | Domanda, risposta breve e limite in apertura; tre livelli; HTML leggibile senza JavaScript | Domanda e risposta breve di Cogentic sono in bozza, da approvare |
| Meritevole di citazione | 2 | Fonte accanto a ogni affermazione, stato delle evidenze, date, metodo e rettifiche pubblici | Un nome che firma (il campo è pronto); dati originali nostri; una sola storia di attualità |
| Dati strutturati | 3 | `NewsArticle` e `Article`, organizzazione, percorso di navigazione, citazioni, copertine in 16:9, 4:3 e 1:1 | Copertine per l'archivio: oggi solo l'attualità |
| Accesso | 2 | Sitemap, canoniche, cinque lingue, `llms.txt`, robots aperto a chi cita | Un indirizzo pubblico in HTTPS |
| Riconoscibilità | 0 | Il nome e il segno | Profili ufficiali, dominio, menzioni di altri. «AI News» è un nome generico |

## Che cosa è cambiato nel codice

- **Dossier per domanda indicizzabili.** Erano nella sitemap ma chiedevano di non essere indicizzati. Ora si indicizza la versione attuale; quelle superate restano consultabili e fuori dalla ricerca.
- **Dati strutturati** per domande, dossier e percorsi. L'editore rimanda alla pagina del metodo e a quella delle rettifiche. Le fonti ritrattate o segnalate non compaiono fra le citazioni.
- **`/llms.txt`**: che cos'è il sito, come leggere le etichette, quali pagine citare. Solo contenuti pubblicati e reali.
- **Titoli e descrizioni unici** per ogni pagina e lingua. La prima pagina dice di che cosa parla il sito.
- **Sitemap**: compaiono solo le lingue complete, con la data dell'ultima versione.
- **Copertine** in tre proporzioni per ogni storia di attualità, generate in locale con titolo, fonte e stato della prova.
- **Firma**: se si imposta un nome, compare nella storia e nei dati strutturati.
- **Pagina non trovata** con due vie d'uscita, al posto del testo predefinito in inglese.

## Che cosa dicono i documenti ufficiali

Verificati il 28 dicembre 2026. Alcune ricette diffuse non trovano riscontro.

| Ricetta diffusa | Che cosa risulta | Decisione |
|---|---|---|
| `llms.txt` migliora la presenza nelle risposte | Google [non lo usa per Search](https://developers.google.com/search/docs/fundamentals/ai-optimization-guide): non aiuta e non danneggia | Lo teniamo perché costa poco e spiega le etichette a chi lo legge. Nessuna aspettativa su Google |
| Serve uno schema speciale per l'IA | Google dice di no, stessa guida | Solo tipi veri, coerenti con ciò che si vede |
| Bisogna spezzare il testo in blocchi | Non è richiesto, stessa guida | Si scrive per chi legge |
| Aggiungere domande frequenti ovunque | Le domande fabbricate non aiutano nessuno | Solo domande seguite davvero |
| Bloccare Google-Extended toglie da Search | [Non incide su Search](https://developers.google.com/crawling/docs/google-extended): riguarda addestramento e uso fuori da Search | Decisione separata, qui sotto |

Per gli articoli Google [non impone proprietà obbligatorie](https://developers.google.com/search/docs/appearance/structured-data/article) e consiglia un autore con un indirizzo e immagini pertinenti in 16:9, 4:3 e 1:1, non loghi. Le [date visibili](https://developers.google.com/search/docs/appearance/publication-dates) devono coincidere con quelle nei dati strutturati.

## Chi può leggere il sito

Il file `robots.txt` ammette chi legge il sito per rispondere e citare, ed esclude chi raccoglie testi per addestrare modelli. Redazione, amministrazione e frammenti sono chiusi a tutti.

| Azienda | Per comparire nelle risposte | Per addestrare modelli | Su richiesta di una persona |
|---|---|---|---|
| [OpenAI](https://developers.openai.com/api/docs/bots) | `OAI-SearchBot` | `GPTBot` | `ChatGPT-User`, che può non seguire robots.txt |
| [Anthropic](https://support.claude.com/en/articles/8896518) | `Claude-SearchBot` | `ClaudeBot` | `Claude-User`, che lo segue |
| [Perplexity](https://docs.perplexity.ai/docs/resources/perplexity-crawlers.md) | `PerplexityBot` | dichiara di non farlo | `Perplexity-User`, che in genere lo ignora |
| Google | `Googlebot`; le funzioni generative di Search si regolano in Search Console | `Google-Extended` | — |

**La scelta.** Comparire nelle risposte e concedere i testi per l'addestramento sono due cose distinte. La prima resta aperta, la seconda è chiusa con queste righe:

```
User-agent: GPTBot
User-agent: ClaudeBot
User-agent: Google-Extended
Disallow: /
```

Per riaprirla basta `AINEWS_AI_TRAINING=true` in `.env`. Chi preferisce che i modelli futuri conoscano il sito ha un buon motivo per farlo. `Google-Extended` riguarda anche alcuni usi di Gemini fuori da Search. `robots.txt` è una richiesta, non una barriera.

## Sedici domande per cui vogliamo essere utili

Scelte dai contenuti e dai pilastri. **Non hanno volumi di ricerca**, perché non erano disponibili.

| # | Domanda | Pagina | Stato |
|---:|---|---|---|
| 1 | Quante prove dell'IA sono state verificate con Lean? | Dossier Lean | In bozza |
| 2 | Che cos'è Cogentic di Google? | Storia Cogentic | Rettifica in bozza |
| 3 | L'IA ha migliorato l'equilibrio di Nash approssimato? | Storia Cogentic | Rettifica in bozza |
| 4 | L'IA ha dimostrato la congettura di Erdős–Hajnal per i cammini? | Storia Cogentic | Pronta, un paragrafo tecnico |
| 5 | AlphaProof ha vinto l'oro o l'argento alle Olimpiadi del 2024? | Storia AlphaProof, archivio | Pronta |
| 6 | Come si verifica una dimostrazione con un programma? | Primi passi con Lean | Pronta |
| 7 | Come imparo Lean partendo da zero? | Primi passi con Lean | Pronta |
| 8 | Come funziona l'IA, senza formule? | Percorso senza formule | Pronta |
| 9 | Come si costruisce un modello linguistico dal codice? | Percorso dal codice | Pronta |
| 10 | Che differenza c'è fra preprint e articolo revisionato? | Fonti e metodo | Parziale |
| 11 | Come capisco se un annuncio sull'IA è stato verificato? | Fonti e metodo | Parziale |
| 12 | Un modello migliora davvero o è rumore nel benchmark? | Dossier del secondo pilastro | Domanda aperta, senza risposta |
| 13 | Quali compiti di lavoro sono già cambiati con l'IA? | Dossier del terzo pilastro | Domanda aperta, senza risposta |
| 14 | L'IA può dire che cosa ho, se sto male di notte? | Storia 26 | Solo candidata |
| 15 | Che cosa è successo oggi nell'IA? | Oggi | Dipende dal ritmo |
| 16 | Notizie sull'IA in italiano con le fonti | Oggi | Pronta |

## Che cosa fare, in ordine

1. **Approvare la rettifica di Cogentic**, che è in bozza con domanda, risposta breve e limite. Farsi citare con un errore è peggio che non farsi citare.
2. **Pubblicare il dossier Lean.**
3. **Decidere la firma.**
4. **Aprire il sito** su un dominio in HTTPS, con `AINEWS_SITE_URL` corretto. Gli esempi sintetici sono già fuori da sitemap e indice.
5. **Registrarlo** in Google Search Console e Bing Webmaster Tools, inviando la sitemap e verificando l'opzione sulle funzioni generative.
6. **Profili ufficiali**: appena esistono, si aggiungono in `.env`.

I punti 4, 5 e 6 richiedono account, spese o invii esterni: servono un'autorizzazione.

## Verifica trimestrale

La prima un mese dopo l'apertura, poi ogni tre mesi.

1. Porre le sedici domande ad almeno tre strumenti, in italiano e in una sessione senza cronologia.
2. Per ciascuna segnare data, strumento, fonti citate, se compariamo e **se l'attribuzione è corretta**.
3. Se una nostra dichiarazione diventa un fatto accertato nella risposta, avvicinare l'attribuzione al dato.
4. Eseguire `scripts/local.sh manage controllo_editoriale` e correggere le pagine segnalate.
5. Rileggere i documenti ufficiali: cambiano.

La misura che conta è la terza colonna, non il numero di citazioni.
