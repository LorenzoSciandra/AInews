# Confronto prima/dopo sui dati locali — 26 dicembre 2026

> **Correzioni del 26/12/2026, settima iterazione** (segnalate dal revisore).
> - Le tabelle di questa pagina sono state scritte a mano da una misura delle 17:07 UTC, ma `dopo.json` è stato
>   risalvato alle 17:18 UTC, dopo nuovi arrivi: per questo il JSON dice 1.174 documenti, 45 candidati e 59 esclusi
>   dove il testo dice 1.170, 44 e 56. I 3 esclusi in più sono segnalazioni di Hacker News arrivate nel frattempo.
>   Il confronto non era quindi sugli stessi ingressi.
> - Dei 134 documenti riclassificati, 131 sono JMLR senza data e 3 sono JAIR **con** data (30 settembre,
>   19 novembre e 25 novembre 2026): sono andati in archivio perché anteriori alla finestra della prima raccolta,
>   non perché senza data. La frase «arretrato senza data» qui sotto vale solo per i 131 JMLR.
> - Il confronto della settima iterazione è riproducibile: stesso backup in due database, stesso istante, tabelle
>   generate dai JSON. Vedi `CONFRONTO-20261226T180448Z-v6-v7.md` e il metodo nel README.

Stesso strumento, stesso database, prima e dopo le correzioni della sesta iterazione:
`scripts/local.sh manage misura_selezione --etichetta prima|dopo`. I dati completi sono in `prima.json` (16:49 UTC) e
`dopo.json` (17:07 UTC, dopo la rimisura completa). Fra le due misure il sito ha raccolto una storia nuova da
Hacker News: le storie recenti passano da 35 a 36.

## 1. Flusso dei documenti

Documenti raccolti: 1.170 (le fonti sono state aggiunte negli ultimi giorni, quindi «tutti» e «ultimi 7 giorni»
coincidono).

| Stato | Prima | Dopo | Che cosa è cambiato |
|---|---:|---:|---|
| Candidati (collegati a una storia) | 44 | 44 | — |
| Archivio | 910 | 1.044 | +134 articoli JMLR e JAIR dell'arretrato della prima raccolta |
| Rinviati per quota | 26 | 26 | — |
| Esclusi | 190 | 56 | −134: il filtro a parole chiave non si applica più alle riviste di ML |

Motivi degli esclusi dopo la correzione: 53 «fonte generalista senza riferimenti all'IA», 3 «pertinenza
aggiornata». Delle fonti di ricerca, oggi escludono solo le segnalazioni (Hacker News 33, Lex Fridman 8,
Latent Space 3, The AI Optimist 1).

I 134 articoli non diventano candidati: sono arretrato della prima raccolta (131 JMLR senza data, 3 JAIR con data anteriore alla finestra) e vanno in archivio, con il
motivo scritto. Da qui in poi i nuovi articoli di JMLR, JAIR e PMLR entrano senza filtro tematico.

Storie di attualità: 23 candidate, 12 sospese (11 prima), 1 pubblicata, 38 scartate. Nessuna decisione manuale,
bozza o revisione pubblicata è stata toccata. La bozza sulla storia Gemini/Cogentic è intatta.

## 2. Copertura della risonanza

| Storie recenti | Prima | Dopo |
|---|---:|---:|
| Candidate con misura | 23 su 23 | 23 su 23 |
| **Sospese con misura** | **0 su 11** | **12 su 12** |
| Pubblicata con misura | 1 su 1 | 1 su 1 |
| Esito della misura registrato | 0 su 35 | 36 su 36 (tutte «completa») |
| Storie con risonanza > 0 | 1 (falsa) | 5 (tutte sospese, tutte con solidità 1) |

Le 5 storie con risonanza sono segnalazioni di Hacker News: 1.987, 157, 131, 122 e 112 punti. Nessuna arriva a
3, quindi l'avviso «molto discussa, poco verificata» non scatta. Vedi «Taratura» più sotto.

## 3. Correttezza degli abbinamenti

Segnali esterni salvati, ultimo valore per documento e chiave:

| Giudizio | Prima | Dopo |
|---|---:|---:|
| Hacker News: release attribuita al progetto (**falso abbinamento**) | 1 | 0, invalidato |
| Hacker News: abbinamento per sottostringa, non verificabile | 3 | 0 (invalidati e rimisurati) |
| Hacker News: verificato, stessa chiave dell'indirizzo trovato e data compatibile | 0 | 10 |
| GitHub: stelle del repository del documento | 1 | 4 |

- **Falsi abbinamenti corretti: 1 su 1.** I 108 punti di vLLM 0.28.0 non sono più attribuiti a vLLM 0.36.0. La
  misura è invalidata e conservata con il motivo. Per la release 0.36.0 Hacker News oggi non ha discussioni.
- **Misure invalidate: 4.** Erano le 4 misure di Hacker News salvate prima della correzione. Tre sono state
  rimisurate con le regole nuove e hanno dato gli stessi valori (6, 3 e 2 punti): l'abbinamento era giusto, ma
  prima non si poteva dimostrare.
- **Eco fra fonti: 0 abbinamenti, prima e dopo.** Sui dati attuali nessuna storia recente è ripresa da un altro
  gruppo di fonti. Non è stato quindi possibile misurare la correttezza dell'eco sui dati reali. Le regole sono
  coperte dai test: archivio escluso, documenti vecchi esclusi, link rimossi, gruppi indipendenti.

## 4. Effetto sulla selezione del giorno

| | Prima | Dopo |
|---|---|---|
| Selezione con risonanza | 77, 22, 70, 69, 74, 26, 9, 16 | 77, 22, 70, 69, 74, 26, 9, 16 |
| Selezione senza risonanza | identica | identica |
| Storie entrate, uscite o spostate per la risonanza | 0 | 0 |

**Prima** l'unico bonus (+4 a vLLM 0.36.0) veniva da un falso abbinamento, e vLLM era già primo per valore.
**Dopo** nessuna candidata ha risonanza: le 5 storie con risonanza sono sospese, quindi fuori dalla selezione.

Oggi la risonanza non cambia la selezione. Con le due corsie, anche quando conterà potrà muovere al massimo metà
dei posti.

## 5. Che cosa rischiamo di perdere

1. **Un articolo di *Science* arrivato da Hacker News.** «Abandonment of safe medical advice by LLMs under
   patient resistance» (DOI 10.1126/science.ael6556, 131 punti) è sospeso con solidità 1, perché la fonte che
   l'ha portato è una segnalazione. L'originale invece è un articolo revisionato. È il caso descritto nella
   missione: un lavoro scientifico importante che il sistema vede, ma classifica male. Proposta: quando una
   segnalazione rimanda a un DOI o a un arXiv, collegare l'originale alla storia e ricalcolare la solidità su di
   esso. Va verificato prima quali metadati si possono leggere, e con quali condizioni.
2. **Il filtro tematico sulle riviste.** È risolto per JMLR, JAIR e PMLR: in un campione casuale di 25 articoli
   JMLR esclusi, 25 erano lavori di machine learning. Il filtro resta su arXiv: va campionato allo stesso modo.
3. **Rinviati con punteggio alto.** I migliori sono istituzionali: Istat «Forze di lavoro» (65), AgID «SPID» (65),
   poi un preprint di combinatoria (57,5). Il punteggio preliminare favorisce le istituzioni anche quando la
   notizia non riguarda l'IA: il concorso ISLP per poster statistici è secondo in selezione con 71,3.
4. **Possibili svolte.** Nessuna storia oggi supera la soglia dell'avviso (novità + impatto ≥ 7): il punteggio
   automatico dà al massimo 3 + 3. L'avviso servirà quando il curatore, o l'assistente, alza i punteggi.

## Taratura (prossimo passo, non fatta)

- Una sola piattaforma vale al massimo 2 punti di risonanza. Così 1.987 punti su Hacker News con solidità 1 non
  bastano per l'avviso «molto discussa, poco verificata», che richiede 3.
- Le soglie di Hacker News (50/200) e GitHub (50/300 stelle al giorno) restano quelle scelte a mano. Le misure
  ora conservate (indirizzo trovato, data, esito) permettono di tararle sul campione quotidiano.
- Il punteggio preliminare delle fonti istituzionali è il primo da rivedere, prima dei pesi della risonanza.
