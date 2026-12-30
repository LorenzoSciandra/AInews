# AI News · Strategia dei contenuti

28 dicembre 2026 · versione 1.0 · discende dal [brief](BRIEF.md) · il [calendario](calendario-2026-12-29.csv) la mette in pratica

## Posizione

**Missione.** Far capire che cosa cambia davvero nell'intelligenza artificiale, e quanto se ne può essere sicuri.

**Promessa.** In un minuto capisci che cosa è cambiato e quanto puoi fidarti. Se torni tra un mese, ritrovi la domanda che ti interessava e vedi se la risposta è cambiata.

**In una frase.** Aiutiamo chi legge in italiano a farsi un'idea fondata sull'IA, pubblicando poche storie con la fonte accanto a ogni affermazione e domande seguite nel tempo, a differenza delle rassegne che riportano ogni annuncio con lo stesso peso.

La seconda metà della frase è la nostra ipotesi sul settore. Non è stata svolta un'analisi dei concorrenti.

## Quattro pilastri

Ogni tema del sito appartiene a un solo pilastro. La corrispondenza è in `apps/newsroom/qa.py`; `controllo_editoriale` conta la copertura.

### 1. Che cosa è stato davvero dimostrato

*Temi: matematica, ricerca, benchmark.* Risultati matematici, scoperte, misure: chi li afferma e come sono stati controllati.

**Perché noi.** È il punto in cui lo stato delle evidenze conta di più, e la matematica verificata da un programma è un caso in cui il controllo si può mostrare.
**Contenuto portante.** Il dossier «Quante prove sono state verificate con Lean?», oggi in bozza.
**Attorno.** Cogentic, AlphaProof, verifica formale, preprint e revisione paritaria, repliche, ritrattazioni.

### 2. Che cosa si può fare oggi

*Temi: modelli e agenti, applicazioni, infrastrutture.* Capacità disponibili, con condizioni, costi e limiti d'uso.

**Perché noi.** Il confronto onesto fra modelli richiede stesso compito, stessi tentativi e stesso costo. Il sito ha già le figure per mostrarlo.
**Contenuto portante.** Il dossier «Il nuovo modello migliora davvero sul compito che mi interessa?», aperto in Redazione e ancora senza risposta.
**Attorno.** Rilasci, agenti, strumenti aperti, costo d'uso, salute, sicurezza informatica.

### 3. Che cosa cambia per le persone

*Temi: lavoro e società, politica, AGI e sicurezza.* Compiti, diritti, regole, rischi.

**Perché noi.** È la domanda più vicina a chi non è del settore, e quella in cui stime e fatti si confondono di più.
**Contenuto portante.** Il dossier «Quali attività di un mestiere sono già cambiate con l'IA?», aperto in Redazione e ancora senza risposta.
**Attorno.** Selezione del personale, uffici pubblici, regole europee, scuola, stime sull'occupazione.

### 4. Come si impara

*Tema: imparare.* Percorsi per chi vuole capire o provare.

**Perché noi.** Una notizia capita bene fa nascere una domanda di studio. Il percorso è il passo successivo.
**Contenuto portante.** I tre percorsi già pubblicati: IA senza formule, modelli linguistici dal codice, primi passi con Lean.
**Attorno.** Ripassi, risorse gratuite, esercizi brevi, concorsi e scuole.

### Copertura al 28 dicembre

Solo attualità. Una storia con temi di pilastri diversi conta in ciascuno.

| Pilastro | Pubblicate | In coda |
|---|---:|---:|
| Che cosa è stato davvero dimostrato | 1 | 21 |
| Che cosa si può fare oggi | 1 | 14 |
| Che cosa cambia per le persone | 0 | 9 |
| Come si impara | 0 | 3 |

L'unica storia di attualità pubblicata, Cogentic, copre i primi due. Il vuoto più importante è il terzo pilastro: la coda ha già il materiale, manca una scelta. La copertura orienta la scelta fra due storie ugualmente solide. Non cambia il punteggio e non giustifica una storia debole.

## Quattro formati

| Formato | A che cosa serve | Durata | Quando sceglierlo |
|---|---|---|---|
| Storia a tre livelli | Una novità | Breve, poi archivio | C'è un originale e si può dire che cosa è cambiato |
| Dossier per domanda | Una risposta che evolve | Lunga | La stessa domanda torna in più storie |
| Percorso di studio | Imparare in ordine | Lunga | Un tema ricorrente richiede basi |
| Rettifica | Correggere | Immediata | Un fatto pubblicato è sbagliato. Ha sempre la precedenza |

La settimana in cinque minuti, prevista dalla roadmap, arriva quando ci saranno abbastanza dossier aggiornati.

## Ritmo e capacità

La roadmap prevede 45 minuti al giorno per una persona e **al massimo due storie** su cui lavorare in ogni sessione. È un tetto, non una quota.

Quanto tempo richieda davvero una storia non è noto: finora non è stata registrata nessuna sessione di scrittura reale ([rilevazione](../misure/TEMPI-REDAZIONE-20261227.md)). Il calendario parte quindi da un'ipotesi prudente, **una storia e un lavoro di durata lunga a settimana**, e lascia libere le altre sessioni. Dopo due settimane si corregge con i minuti veri.

Ordine di ogni sessione:

1. Rettifiche e segnalazioni.
2. Giudizio alla cieca sulla selezione.
3. Una storia da approfondire, con la domanda del lettore scritta per prima.
4. Solo se avanza tempo, il lavoro lungo della settimana.

Se non c'è una storia solida, non si pubblica: il sito lo dice già con serenità.

## Dall'idea alla revisione

Scoperta → **domanda del lettore** → bozza → controllo → approvazione → pubblicazione → verifica a scadenza → rettifica o chiusura.

| Passaggio | Chi | Quando è finito |
|---|---|---|
| Scoperta e ordinamento | Il programma | La selezione del giorno è pronta |
| Domanda del lettore | Chi cura | Una frase con il punto interrogativo, prima della bozza |
| Bozza | Chi cura, con l'assistente se acceso | Tutti i campi pieni, ogni affermazione collegata |
| [Controllo](QA-EDITORIALE.md) | Chi cura | Nessun avviso «da risolvere» lasciato senza una decisione |
| Approvazione | Chi cura, **dopo aver riletto** | Pubblicata |
| Traduzioni tecniche | Da assegnare | Termini del [glossario](VOCE.md#glossario-per-le-traduzioni) rispettati |

Oggi tutti i ruoli umani sono della stessa persona. Il rischio è approvare il proprio testo senza rileggerlo: per le storie delicate conviene lasciar passare una notte fra bozza e approvazione.

**Quando rivedere.** Un dossier quando cambia una storia collegata, e comunque ogni tre mesi. Un percorso ogni sei mesi. Una storia non si riscrive: si aggiorna con una nuova revisione oppure si rettifica.
**Quando chiudere.** Un dossier si chiude se la domanda ha una risposta stabile, e la pagina resta. Non si cancella nulla di pubblicato.

## Come misuriamo

Le soglie sono quelle della roadmap. Nessuna è stata ancora misurata con lettori.

| Domanda | Misura | Obiettivo iniziale |
|---|---|---|
| Hanno capito? | Dopo 24 ore: «Che cosa è cambiato?» e «Che cosa sarebbe sbagliato concludere?» | Almeno 3 su 4 per gruppo |
| Trovano la fonte? | Tempo per trovarla, a pagina aperta | Entro un minuto |
| È sostenibile? | Minuti per storia, distinti fra lettura, scrittura e verifica | Dentro i 45 minuti al giorno |
| Copriamo ciò che conta? | Confronto con una rassegna indipendente | Da stabilire dopo la prima settimana |
| Tornano per la risposta? | A chi torna: «che cosa ha cambiato la conclusione?» | Da stabilire |

Visite e condivisioni non sono un obiettivo. Il sito non ha tracciatori e questa strategia non ne richiede.

## Che cosa manca

- **Dati di ricerca.** Non sappiamo quante persone cercano le domande scelte: nessuno strumento era disponibile. L'ordine è un giudizio editoriale.
- **Analisi dei concorrenti.** Non fatta.
- **Tempi reali di lavoro.** Da misurare nelle prime due settimane.
- **Lettori.** Nessuna prova svolta. Il primo gruppo previsto è di dodici persone.

## Domande aperte

1. I quattro pilastri vanno bene? In particolare: la politica sta con lavoro e società, oppure merita un posto suo?
2. Il ritmo di una storia a settimana è realistico?
3. Chi controlla le traduzioni tecniche?
