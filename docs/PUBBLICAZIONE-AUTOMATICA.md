# Pubblicazione automatica e gestione delle eccezioni

Dal 28 dicembre 2026 la configurazione sul computer locale esegue un ciclo di selezione ogni **due ore**. La raccolta continua anche quando nessuno apre il sito. Il browser può restare chiuso. Il computer, PostgreSQL, lo scheduler e il worker devono essere attivi. Per funzionare a computer spento serve un’installazione su un server sempre acceso.

## Cosa fare in Redazione

La [pagina di controllo locale](http://127.0.0.1:8000/redazione/#automazione) richiede un account del personale. Non occorre svuotare la coda, approvare tutte le proposte o chiudere ogni giorno l’edizione.

- **Intervallo in ore** accetta un intero da 1 a 24 e viene salvato nel database. Ha precedenza sul valore iniziale di configurazione. Il prossimo controllo si calcola dall’ultimo giro completato.
- **Metti in pausa** ferma le nuove schede automatiche lasciando attiva la raccolta. Un giro già in transazione può terminare prima che la pausa venga registrata. **Riprendi** riabilita la selezione al prossimo giro utile.
- **Schede da controllare** evidenzia i segnali aperti sulle schede automatiche. Nell’ultima esecuzione si vedono anche i motivi delle esclusioni. L’assenza di una nuova pubblicazione può essere il risultato corretto.
- **Sospendi** sulla pagina della storia nasconde la scheda, anche dal feed, dalla ricerca e dal collegamento diretto. **Rendi di nuovo pubblica** ripristina la revisione precedente. Per correggere un errore scegliere **Rettifica**, scrivere cosa era sbagliato e pubblicare la nuova revisione. Le copie già scaricate dai lettori restano sui loro dispositivi.
- Una storia scartata, sospesa, modificata da una persona o già pubblicata non viene riscritta dal ciclo. Una modifica alla fonte può aprire un avviso. Il riconoscimento di un ritiro esplicito all’inizio del titolo dell’originale sospende la scheda se è ancora automatica. Anche un avviso grave del registro su un DOI confermato può sospenderla, se il controllo esterno è configurato. La scomparsa di un elemento da un feed, da sola, non dimostra un ritiro.
- La chiusura manuale dell’edizione blocca nuove schede per il resto della giornata italiana. Chiudere solo se lo si desidera.
- Nell’amministrazione Django, la proprietà **pubblicazione automatica dei fatti semplici** permette di escludere una fonte anche mantenendola nella raccolta. L’aggiunta di una fonte sconosciuta richiede anche un profilo compatibile nel codice.

## Quali notizie passano

1. **Raccolta.** Lo scheduler esamina le scadenze ogni cinque minuti. L’accesso a ciascuna fonte conserva il proprio intervallo, i limiti per dominio e le attese richieste dopo errori. Cambiare la frequenza della selezione non impone nuove richieste alle fonti con intervalli più lunghi.
2. **Identità e affidabilità.** La scheda richiede un originale univoco. Si confrontano URL del feed, sito, editore, tipo, ruolo e gruppo con il registro controllato. Servono un’acquisizione riuscita da rete, un controllo positivo nelle ultime 24 ore, nessun errore consecutivo, condizioni di accesso ammesse e un collegamento HTTPS sul dominio previsto. Si tengono fuori esempi, file locali, recuperi storici, documenti senza data, futuri o più vecchi di cinque giorni. Titolo, versione corrente e affermazione iniziale devono corrispondere.
3. **Rilevanza.** La graduatoria usa novità e solidità al 30% ciascuna, impatto al 25% e utilità al 15%, con voti da 0 a 4. La soglia iniziale è 55/100, con novità almeno 3, solidità e impatto almeno 2. Il punteggio è ricalcolato sulla versione acquisita. L’IA deve essere centrale. Le discussioni social non aggiungono punti alla pubblicazione automatica. Il voto misura la priorità e non è una probabilità di verità.
4. **Esclusioni.** Si saltano casi ambigui di raggruppamento, contestazioni, conflitti, segnalazioni di aggiornamento aperte, temi sensibili e documenti senza un modello di spiegazione adatto. Le bozze dell’assistente e quelle modificate a mano non entrano nella pubblicazione automatica. Le verifiche rafforzate restano riservate alle persone.
5. **Scrittura.** Un insieme di regole locali prepara titolo, fatto, contesto, limite, tre livelli, collegamento e, per le release compatibili, un confronto guidato. Il testo passa dagli stessi controlli strutturali della pubblicazione manuale. Un articolo di ricerca può essere segnalato per il suo argomento senza presentare la tesi degli autori come risultato indipendente. Per un preprint è verificabile il deposito. Per un rilascio è verificabile la disponibilità. Un aumento di prestazioni richiede prove ulteriori.
6. **Quantità.** Al massimo cinque nuove schede in una finestra mobile di 24 ore, due per gruppo di origine. Ogni giro esamina fino a 250 candidate recenti, ordinate per punteggio e data. Al massimo due sono versioni di strumenti per chi sviluppa. A parità di regole vengono prima le notizie con più interesse per chi legge. Non esiste un minimo da raggiungere.
7. **Pubblicazione.** Una transazione conserva revisione, fonte, versione, punteggi, motivi e regole applicate. L’indice e il feed usano le storie pubbliche. Il worker prepara traduzioni e materiali social locali quando configurati. L’etichetta «Scheda automatica» distingue questi contenuti anche nei materiali destinati alla condivisione. Nessun accesso agli account social.

### Perimetro iniziale

| Documenti | Trattamento |
|---|---|
| vLLM, PyTorch, Transformers, Lean | Release stabili con tag del tipo X.Y.0 e pagina coerente con il repository. Un tema sensibile può escludere anche una release. |
| arXiv, incluse le ricerche mirate, JMLR e JAIR | Scheda bibliografica con argomento riconoscibile e indicazioni su come valutare il lavoro. |
| Google Research, DeepMind, Hugging Face, AgID e Istat | Segnalazione attribuita della pubblicazione pertinente, con fonte diretta. Esclusi gli articoli ospitati su blog di terzi e i temi delicati riconosciuti. |
| Newsletter, podcast, Hacker News, The Conversation, volumi PMLR | Utili alla scoperta. Questi canali non attivano da soli la pubblicazione. |

Queste regole privilegiano la precisione e possono lasciare fuori fatti importanti. L’estrazione è deterministica e si basa sui dati disponibili nel feed. Non verifica scientificamente ogni studio, non legge tutto il web e non scrive da sola inchieste o valutazioni su lavoro, salute e norme. Parole chiave e filtri possono sbagliare. Le soglie sono iniziali. Per tararle, confrontare periodicamente un campione di pubblicazioni ed esclusioni con una rassegna indipendente. Registrare errori reali, duplicati e notizie mancate separatamente.

Le storie complete, con più livelli e una figura, le prepara la [redazione automatica](REDAZIONE-AUTOMATICA.md). Usa la stessa pausa e lo stesso intervallo.

## Installazione e diagnostica

Nell’installazione locale è già attivo. Per un nuovo ambiente configurare nel file `.env` le seguenti variabili.

```dotenv
AINEWS_AUTO_PUBLISH=true
AINEWS_AUTO_PUBLISH_HOURS=2
```

Dopo aver caricato il registro con `bootstrap`, abilitare i profili iniziali una sola volta. Il comando di abilitazione riattiva anche profili disabilitati a mano. Non inserirlo nello scheduler.

```bash
scripts/local.sh manage migrate
scripts/local.sh manage pubblica_automatico --abilita-fonti
scripts/local.sh manage pubblica_automatico
scripts/local.sh restart
scripts/local.sh status
```

Senza opzioni `pubblica_automatico` simula la selezione sulle candidate esistenti senza modificare storie, code o orari, anche se la pubblicazione è spenta. Con `--esegui` applica le regole e rispetta pausa, intervallo e chiusura dell’edizione. Per disabilitare a livello server impostare `AINEWS_AUTO_PUBLISH=false` e riavviare. Il riavvio applicativo mantiene PostgreSQL attivo. Utilizzarlo a coda libera.

La pubblicazione dei link al codice e la generazione di bozze con un servizio a pagamento sono opzioni separate, lasciate spente. Il controllo remoto dei registri DOI è anch’esso facoltativo e spento in locale. Per una verifica strutturale delle fonti eseguire `scripts/local.sh manage controlla_affermazioni`. I log di worker e scheduler sono sotto `.runtime/logs/`.

## Prima verifica sul sito locale

Il 28 dicembre alle 11.35 italiane il worker ha pubblicato [la release di vLLM](http://127.0.0.1:8000/storia/vllm-v0360-6323c4/) partendo dal documento in versione 452. Il punteggio era 76,3. L’evento della fonte è del 25 dicembre. Le altre 23 proposte esaminate sono rimaste private. Una successiva revisione minore ha semplificato la spiegazione, mantenendo la cronologia e senza generare un secondo annuncio. La bozza 84 su Cogentic è rimasta separata. Il risultato di una singola esecuzione non misura la qualità nel tempo.

[Schermate della verifica in modalità chiara e scura](schermate/automazione/)

## Controlli eseguiti il 28 dicembre

- La suite iniziale contava 263 test standard. Alla fine sono passati 286 test standard nella suite completa e due prove aggiuntive, poi incluse nel file permanente. Le 25 prove di automazione sono passate anche insieme. I nuovi casi verificano fra l’altro due cicli con orologio simulato, quattro worker concorrenti, mancata pubblicazione di bozze umane e sospensione di un originale ritirato.
- Sono passati 35 test Chromium e 15 prove di rete. Il controllo operativo del registro indicava 20 fonti su 20 raggiunte nelle ultime 24 ore. La suite di rete contatta 15 di queste fonti.
- Sul sito locale, homepage e articolo sono stati provati nelle cinque lingue a 320, 360, 390, 768 e 1280 pixel. Nessun errore JavaScript o scorrimento orizzontale nelle combinazioni verificate. Gli ZIP delle cinque lingue della revisione 119 sono leggibili e contengono l’indicazione della generazione automatica.
- Ruff, controllo Django, controllo migrazioni mancanti e verifica strutturale delle 39 affermazioni su 14 revisioni, incluse le superate, sono passati. Queste prove non equivalgono a una verifica scientifica indipendente o a una valutazione editoriale a lungo termine.
- Backup del database prima degli interventi in `backup/ainews-20261228T102657Z.dump`. Copia del codice precedente in `backup/prima-automazione-28/progetto.tar.gz`.
