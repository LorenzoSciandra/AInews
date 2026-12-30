# AI News · Riscontro sulle ultime due iterazioni

Grazie per il report. Condivido la scelta di separare diffusione e solidità delle evidenze. Prima di ampliare il registro vorrei però sistemare alcune anomalie che cambiano quali storie arrivano in redazione e quali affermazioni si possono approvare.

Il revisore ha confermato 156 test standard sull’ultima versione e il controllo statico. I 27 test nel browser sono stati rieseguiti sulla versione immediatamente precedente all’aggiunta delle tre fonti scientifiche. Le 20 fonti automatiche risultano controllate con successo nelle ultime 24 ore. Sono disponibili 12 ulteriori prove mirate, tutte attualmente rosse, nel file [prove_risonanza.py](prove_risonanza.py). Per riprodurle dalla radice del progetto basta eseguire

```bash
.venv/bin/python -m pytest -q docs/revisione/prove_risonanza.py --tb=short
```

## 1. Correzioni prioritarie

**Approvazione delle affermazioni.** In un database di prova, con solidità portata a 3, una dichiarazione sostenuta esclusivamente da Latent Space è stata correttamente bloccata. Aggiungendo una seconda fonte con ruolo `contestazione` e posizione `contesta`, l’approvazione è riuscita. In `apps/newsroom/services.py`, funzione `validate_revision`, oggi basta che una fonte esca dall’insieme `DISCOVERY`. Per ogni affermazione fattuale che si basa su una segnalazione chiederei almeno un riferimento pertinente che la sostenga, con ruolo e posizione coerenti. La smentita deve restare visibile. Verifica anche il percorso dal modulo di redazione, che gestisce soltanto la prima evidenza e permette di impostare il ruolo.

**Attribuzione della risonanza.** L’unico punteggio positivo del primo giro è un falso abbinamento. I [108 punti e 43 commenti su Hacker News](https://news.ycombinator.com/item?id=49492067) riguardano vLLM **0.28.0**. Il database li ha attribuiti a **0.36.0**. In `apps/newsroom/resonance.py`, `link_key` riduce entrambe le versioni al repository e `hn_signal` confronta sottostringhe. Separa l’identità della release da quella del progetto, confronta URL normalizzati completi e considera la data della discussione. Per le stelle GitHub conserva il collegamento al repository da cui proviene la crescita. Oggi, con due repository, la crescita può appartenere a uno e il link all’altro. Invalida le misure errate già salvate e ricalcola i risultati. Un nuovo giro da solo può rileggere i vecchi valori.

## 2. Copertura, tempo e raccolta

- **Storie sospese.** Tutte le 11 storie recenti di attualità con solidità 1 e stato sospeso erano senza misura. Il test esistente imposta il punteggio a mano su una candidata. Verifica il percorso reale dall’ingestione fino all’avviso «molto discussa, poco verificata», mantenendo la sospensione e il blocco editoriale.
- **Finestra temporale.** L’indice dell’eco usa la data di acquisizione. Al controllo comprendeva 910 documenti di archivio su 1.170, di cui 85 con link in uscita. Una citazione di quattro mesi fa acquisita oggi produce un punto. Una storia uscita dalla finestra può conservare il bonus di 16 punti. Escludi l’arretrato dalle riprese recenti, gestisci i link rimossi e fai scadere il bonus anche in fase di ordinamento.
- **Misure mancanti.** Un timeout può generare «solida ma ancora ignorata». Distingui assenza di dati, errore, misura sotto soglia e assenza di riscontri. Rendi visibili data e copertura. Il giro parte ogni 2 ore, le misure di rete sono previste dopo 6 ore per un massimo di 30 storie per giro. I commenti HN sono mostrati, mentre il punteggio dipende dai punti. Allinea report e documentazione.
- **Robustezza.** Un URL valido lungo più di 300 caratteri può produrre un errore PostgreSQL su `Signal.key` e interrompere il giro. Allinea i limiti, evita collisioni da troncamento e isola gli errori per singolo elemento.
- **JMLR.** Nel test, aggiungere un punto al titolo di un articolo senza data, già archiviato, lo rende candidato. Mantieni la classificazione storica nelle correzioni cosmetiche. Per gli aggiornamenti sostanziali registra la ragione del rientro.
- **PMLR e JAIR.** Distingui l’uscita di un volume dalla valutazione di un singolo lavoro. Le [FAQ PMLR](https://proceedings.mlr.press/faq.html) descrivono le aspettative sulla revisione dei paper. Nessuno dei 336 record di volume locali riporta autori. Per JAIR risultano 7 elementi archiviati e 3 esclusi, su 10 acquisiti. Per JMLR il 45% di esclusioni è un dato da campionare, da solo non misura quanti lavori importanti abbiamo perso.
- **Lingue.** Le note delle sei nuove fonti sono ancora in italiano in tutte e quattro le edizioni tradotte. Aggiorna i cataloghi anche quando cambia il registro e verifica le pagine pubbliche.

## 3. Consegna che ti chiedo

Mantieni manuali o in attesa le fonti che richiedono un accesso autorizzato. Per Substack documenta separatamente la disponibilità dei [feed RSS](https://support.substack.com/hc/en-us/articles/360038239391-Is-there-an-RSS-feed-for-my-publication) e gli usi consentiti dalle [condizioni](https://substack.com/tos). L’estratto di 600 caratteri è una scelta tecnica. Prima del lancio va chiarito il permesso di riuso. Non contattare gli editori per mio conto senza conferma.

Mandami l’esito delle 12 prove aggiuntive, dei test standard e del browser sulla stessa versione. Includi il confronto prima e dopo sui dati locali, indicando copertura, falsi abbinamenti corretti, storie recuperate e variazioni nella selezione. Mantieni intatte le decisioni manuali, le bozze e le revisioni pubblicate. Solo dopo questo controllo passerei alla taratura dei pesi e all’aggiunta di altre fonti.
