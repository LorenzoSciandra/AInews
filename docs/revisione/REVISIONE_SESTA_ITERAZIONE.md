# AI News · Revisione della sesta iterazione, 26 dicembre 2026

Ho verificato le correzioni. Ti chiedo di dedicare il prossimo intervento alla pubblicazione dei fatti e alla qualità dei dati che entrano nella selezione. Terrei per il passaggio successivo il collegamento automatico agli originali scientifici. Per ora manterrei invariati il peso della risonanza e il numero di fonti.

## Cosa ho confermato

- Sulla stessa copia del codice passano le 12 prove originali, i 170 test standard e i 27 test nel browser. Le 12 prove hanno una copia nella suite standard. Passano Ruff, i controlli Django e il controllo delle migrazioni mancanti.
- Il falso abbinamento dei 108 punti di vLLM è corretto. Ho trovato le quattro vecchie misure invalidate. Il rapporto ne mostra una perché aggrega per ultima misura di documento, tipo e chiave. Ho confrontato separatamente i dieci abbinamenti HN correnti con le identità dei documenti locali. Gli indirizzi corrispondono. Le date salvate sono compatibili, con il limite che per una segnalazione HN la data può essere quella del post.
- Le 12 storie sospese sono misurate e restano sospese. Le 36 storie recenti hanno esito registrato come completo. Le 5 con risonanza positiva sono tutte sospese. Con e senza bonus ritrovo gli stessi otto ID nello stesso ordine, 77, 22, 70, 69, 74, 26, 9 e 16. Nessun caso reale di eco tra gruppi. Questo campione non permette ancora di stimare il beneficio della risonanza.
- Bene la distinzione tra volume PMLR e singolo articolo, il recupero dei 134 documenti in archivio, il modulo con più evidenze e le note delle sei fonti nei quattro cataloghi tradotti. Ho verificato la rimessa in coda delle traduzioni nel percorso di aggiornamento tramite `bootstrap`. La bozza Gemini/Cogentic è ancora presente.

## 1. Prima della prossima pubblicazione

**Un fatto sostenuto soltanto da una smentita passa la validazione.** In [services.py](../../apps/newsroom/services.py#L101) il controllo sul sostegno effettivo scatta soltanto se tra le evidenze compare una fonte di segnalazione. Ho usato il modulo di modifica su una storia di un laboratorio, con un curatore di test. Ho impostato l'unica evidenza di «Il laboratorio ha rilasciato il modello» su «contestazione / contesta». Il salvataggio è riuscito e `publish_revision` ha pubblicato nel database di prova.

**Controllo sul pubblicato.** Nelle sette revisioni attualmente pubblicate in locale, comprese le dimostrazioni, ho controllato 22 affermazioni. Nessuna ha soltanto smentite. Tutte e quattro quelle classificate come fatti hanno almeno un sostegno formale. Solo una stima e uno scenario hanno esclusivamente contesto. È una verifica strutturale dei collegamenti, senza valutazione del merito scientifico.

Chiedo di mantenere la possibilità di salvare una bozza incompleta e di bloccare la pubblicazione di ogni fatto privo di almeno una fonte pertinente che lo sostenga. Controlla ruolo, posizione e provenienza per ciascuna affermazione. Mantieni il vincolo più severo sulle segnalazioni e mostra le contestazioni anche quando esiste un riscontro valido. Distingui una dichiarazione attribuita, un'interpretazione e uno scenario. Aggiungi anche il caso in cui si elimina dal modulo l'ultima fonte a favore. Rendi ripetibile il controllo in sola lettura per segnalare eventuali casi al curatore.

## 2. Prima di usare i punteggi per decidere cosa leggere

| Caso riprodotto | Correzione richiesta |
|---|---|
| Un dato HN di 36 ore, 240 punti, porta ancora il punteggio da 47,5 a 55,5. Succede sia dopo il solo ricalcolo locale sia dopo una ricerca senza riscontri. | In [resonance.py](../../apps/newsroom/resonance.py#L544) separa l'ora di ricalcolo dall'ora dell'osservazione per piattaforma e oggetto. Fai scadere il contributo dopo 24 ore anche se l'eco si aggiorna. Conserva lo storico necessario alla crescita GitHub. Un errore non rinnova la misura. |
| Cinque storie reali, ID 81, 79, 15, 9 e 43, riportano rispettivamente 2, 29, 2, 3 e 6 punti HN insieme a «Nessuna ripresa o discussione rilevata». Nella prova con solidità 3 appare anche «ignorata». | In [profile](../../apps/newsroom/resonance.py#L463) e nel riepilogo distingui «discussione trovata, sotto soglia», «nessun riscontro», «misura incompleta» e «dato scaduto». Mostra i conteggi anche quando il bonus è zero. Riserva «nessun riscontro» a una ricerca completa e recente. |
| Togliendo un link ordinario a testo invariato, il link continua a generare eco. Nella sequenza A → B → A resta corrente B, inclusi i suoi link. | In [ingest.py](../../apps/sources/ingest.py#L111) confronta con la versione corrente. Aggiorna i link normalizzati anche a testo invariato, registra le rimozioni e gestisci il ripristino di una versione già nota. Verifica l'idempotenza ripetendo A. |
| Una rettifica JMLR da +12% a −12% oppure da 90% a 10% resta in archivio come cosmetica. | In [cosmetic_change](../../apps/sources/ingest.py#L194) proteggi numeri, segni, decimali, unità e negazioni. Su un estratto breve il margine di 40 caratteri può azzerare il confronto. Usa una tolleranza sul finale solo in presenza di troncamento documentato. Mantieni verde la prova del punto aggiunto al titolo. |
| Un glossario aggiunto come semplice contesto genera da solo una ripresa indipendente. Un URL con `?ref=https://arxiv.org/abs/2501.12345` prende l'identità del paper. | Limita [le chiavi della storia](../../apps/newsroom/resonance.py#L164) e gli oggetti da misurare ai lavori pertinenti. Richiedi una relazione verificabile con l'originale. Per arXiv analizza host e percorso dell'URL, separando i riferimenti nel testo dall'identità del documento. |
| Il rapporto considera «verificata» una misura sintetica con URL e chiave concordi tra loro ma estranei al documento. | In [signal_matches](../../apps/newsroom/measure.py#L97) elimina l'autoconferma tramite `{s.key}`. Ricostruisci le chiavi ammissibili dalla versione misurata, compresi i repository realmente collegati. Registra ID, URL trovato, orario e motivo del giudizio. Per l'eco conserva l'ID del documento citante e la chiave, evitando di risalire al documento tramite titolo abbreviato. |

**Due decisioni da esplicitare.** Il messaggio dice che vengono escluse tutte le discussioni anteriori. Il codice e `DECISIONI.md` ammettono fino a un giorno di anticipo. La prova a −12 ore applica la regola più severa del messaggio. Con un orario preciso proporrei di scartare gli anticipi, con la sola data di indicare l'incertezza. Una data assente deve restare riconoscibile. Per la copertura, con una misura per giro ogni due ore e aggiornamento ogni sei, due storie vengono coperte, ma con quattro la più vecchia resta senza misura dopo sette giri. È una prova di carico in scala ridotta. Dai precedenza a chi non ha mai avuto una misura, poi alla misura più vecchia, e rendi visibile la coda.

## 3. Rendere riproducibile il confronto

[CONFRONTO.md](../misure/CONFRONTO.md) e [dopo.json](../misure/dopo.json) riportano rilevazioni diverse. La riclassificazione dei 134 documenti è confermata. La variazione netta degli esclusi nei file conservati è −131.

| Rilevazione UTC | Totale | Candidati | Archivio | Rinviati | Esclusi |
|---|---:|---:|---:|---:|---:|
| [prima.json](../misure/prima.json) 16:49 | 1.170 | 44 | 910 | 26 | 190 |
| Dopo dichiarato nel Markdown 17:07 | 1.170 | 44 | 1.044 | 26 | 56 |
| Dopo salvato nel JSON 17:18 | 1.174 | 45 | 1.044 | 26 | 59 |

I tre esclusi in più risultano su HN. Dei 134 riclassificati, 131 sono JMLR e 3 JAIR. Questi ultimi hanno una data di pubblicazione, rispettivamente 30 settembre, 19 novembre e 25 novembre 2026. Correggi la dicitura «tutti senza data». Per il prossimo confronto congela ID, versioni, istante e osservazioni esterne, esegui le due configurazioni sugli stessi input e genera le tabelle dai JSON con nomi univoci. Tieni separati gli arrivi successivi. Per il campione JMLR conserva anche metodo di estrazione, ID e giudizi. La pertinenza al machine learning e l'importanza per il lettore sono due valutazioni diverse.

## 4. Come proseguire dopo le correzioni

1. **Risali all'originale scientifico.** Parti dal documento locale 470. Il [record Crossref](https://api.crossref.org/works/10.1126/science.ael6556) indica un articolo di *Science* del 24 dicembre 2026. Il dato HN locale è del 26 dicembre alle 06:21 UTC. Mostra separatamente pubblicazione, segnalazione e acquisizione. Usa DOI o arXiv come proposta di collegamento con titolo, autori, versione e provenienza. Gestisci i duplicati, le rettifiche, le mancate corrispondenze e i conflitti. Un DOI da solo non certifica revisione paritaria, replica o sostegno a una specifica affermazione. Mantieni il controllo umano per solidità e pubblicazione. Parti dai metadati bibliografici e verifica separatamente le condizioni per gli abstract nella [documentazione Crossref](https://www.crossref.org/documentation/retrieve-metadata/rest-api/).
2. **Misura la centralità dell'IA.** Il concorso Istat è secondo con 71,3. L'IA compare nelle indicazioni per usare lo strumento nel concorso a tema libero. «Regolamento» e quattro temi fanno salire l'impatto. Confrontalo con un vero provvedimento sull'IA della stessa fonte. Distingui tema centrale, applicazione concreta e menzione accessoria prima di attribuire il punteggio. Mantieni l'affidabilità della fonte distinta dalla rilevanza dell'evento.
3. **Valuta la selezione con giudizi umani.** Per una settimana fai giudicare gli otto proposti e un campione di sospesi, rinviati ed esclusi, compreso arXiv, senza mostrare prima i punteggi. Riporta quanti degli otto meritavano spazio, quanti casi meritevoli emergono dal campione per stato e fonte e quali storie cambiano tra le due configurazioni. Un campione parziale non misura il richiamo sull'intero flusso. Per i picchi su una sola piattaforma prevedi un avviso al curatore separato dal bonus. L'avviso «possibile svolta» con soglia 7 è irraggiungibile dai soli punteggi iniziali, al massimo 3 + 3. Chiarisci se è destinato alla sola fase di revisione.

## Verifiche da restituire

Ho lasciato [15 casi ripetibili](prove_sesta_iterazione.py). Due controlli positivi passano e 13 casi falliscono, incluse varianti dello stesso difetto e le due decisioni sopra. Eseguili esplicitamente, perché la suite predefinita cerca in `tests/`.

```sh
.venv/bin/python -m pytest docs/revisione/prove_sesta_iterazione.py --tb=short
.venv/bin/python -m pytest docs/revisione/prove_risonanza.py
.venv/bin/python -m pytest
.venv/bin/python -m pytest -m browser
.venv/bin/ruff check
.venv/bin/python manage.py check
.venv/bin/python manage.py makemigrations --check --dry-run
```

Porta nella suite permanente i casi concordati e restituisci risultati sulla stessa versione, confronto riproducibile e controllo delle storie pubblicate. Mantieni intatte decisioni manuali e bozze. Per Substack resta aperta la verifica del riuso degli estratti prima del lancio. Mantieni manuali le fonti in attesa di autorizzazione.

Ho usato una copia del codice con database di test separati, dati locali in lettura e risposte simulate per le nuove prove. Ho verificato puntualmente il record Crossref. Restano fuori da questa verifica la suite di rete sulle fonti, Docker, l'installazione pulita, il ripristino dei backup e l'assistente con credenziali reali.
