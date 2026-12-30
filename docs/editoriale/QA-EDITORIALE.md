# AI News · Controllo editoriale

28 dicembre 2026 · versione 1.0 · applica [voce](VOCE.md) e [strategia](STRATEGIA.md)

Serve a trovare errori prima che arrivino a chi legge. **Un controllo resta se trova qualcosa.** Se in sei mesi non segnala nulla di utile, si toglie.

## Chi decide

Una sola persona per storia: chi approva risponde di ciò che esce. Il programma segnala, non corregge e non pubblica. Riconosce parole, non significati, quindi può sbagliare in entrambe le direzioni. **Nessun avviso non vuol dire nessun errore.**

## I passaggi, in ordine

Prima quelli che possono fermare una storia. Lo stile si guarda solo su un testo vero.

| # | Passaggio | Domanda | Esito | Chi lo fa |
|---:|---|---|---|---|
| 1 | Mandato | A quale domanda risponde? A quale pilastro appartiene? | Ferma | Persona, con avviso |
| 2 | Fatti e attribuzione | La fonte dice proprio questo? Chi lo afferma? Il primato regge? | **Ferma** | Persona, con avviso |
| 3 | Struttura e chiarezza | Il fatto è nelle prime righe? Le sigle sono spiegate? | Segnala | Avviso |
| 4 | Testo automatico | Ci sono riempitivi, frasi tutte uguali, fonti senza nome? | Segnala | Avviso e lettura |
| 5 | Voce | Promette troppo? Attribuisce una mente al sistema? | Segnala | Avviso |
| 6 | Ricerca e citazione | Titolo breve, sommario, pagina indicizzabile? | Si corregge subito | Avviso e comando |
| 7 | Rilettura finale | La capirebbe chi non ne sa nulla? Che cosa concluderebbe di sbagliato? | **Ferma** | Persona |

«Ferma» è una regola per chi cura, non un blocco del programma. I blocchi automatici restano quelli di prima: campi obbligatori, affermazioni collegate, verifica rafforzata per i temi delicati. Gli avvisi nuovi non impediscono di pubblicare.

## Il secondo passaggio, per esteso

È quello che trova gli errori peggiori. Cinque minuti, con la fonte aperta accanto.

1. Per ogni numero, trovare la frase nella fonte. Controllare a che cosa si riferisce.
2. Per ogni confronto «prima → dopo», cercare se la fonte cita qualcosa di più recente.
3. In un elenco unito da «e», controllare che la frase valga per ciascun elemento.
4. Per ogni «primo» o «migliore», trovare chi lo dice.
5. Confrontare i tre livelli: lo stesso fatto deve avere lo stesso valore.

Le regole 2, 3 e 5 vengono dagli errori trovati qui sotto.

## Strumenti

- **In Redazione**: gli avvisi compaiono nella bozza, con il nome del passaggio e del campo.
- **Su tutto il sito**: `scripts/local.sh manage controllo_editoriale`. Con `--bozze` include le bozze, con `--uscita FILE` salva il rapporto. È in sola lettura.
- **Nell'assistente**: se acceso, riceve le stesse regole di voce prima di scrivere.

## Che cosa ha trovato sui testi esistenti

Una storia di attualità, una storica, cinque esempi sintetici e una bozza. È un campione minuscolo: serve a tarare i controlli, non a giudicare il lavoro.

### Due errori di fatto nella storia Cogentic, già pubblicata

**1. Il miglior risultato precedente non era 1/3.** «In breve» e «Capire» lo presentano così. La [fonte](https://research.google/blog/mathematical-proof-discovery-with-gemini/) dice che la garanzia era arrivata a 1/3 «and very recently ~0.31». Il livello Tecnico della stessa storia riporta 0,31, quindi i livelli si contraddicono. *Trovato dall'avviso sui primati.*

**2. L'esponente L_N[1/3] vale per la fattorizzazione, non per il logaritmo discreto.** Il Tecnico li unisce. Per il logaritmo discreto il post descrive un risultato diverso, nei campi finiti di caratteristica piccola: da n^O(log n) a n^o(log n). *Trovato rileggendo la fonte. L'avviso segnalava la frase, ma non poteva vedere questo errore.*

«Il primo dal 1971», segnalato anch'esso, è invece nella fonte: manca solo l'affermazione collegata.

**Testo della rettifica**, già inserito nella bozza e da rileggere:

> **Nota.** Avevamo scritto che il miglior risultato precedente sull'equilibrio approssimato era 1/3. La fonte cita anche un lavoro recente che arriva a circa 0,31: il miglioramento annunciato resta, ma è più piccolo di quanto avevamo indicato. Nel livello Tecnico avevamo inoltre attribuito al logaritmo discreto l'esponente L_N[1/3], che la fonte riferisce solo alla fattorizzazione.
>
> **In breve.** «…un equilibrio approssimato con fattore 1/5 nei giochi a due giocatori: la garanzia classica era 1/3, e un lavoro recente citato nello stesso post arriva a circa 0,31.»
>
> **Capire.** «…un fattore 1/5 significa che nessun giocatore guadagna più di 1/5 cambiando strategia. I metodi precedenti garantivano 1/3 e, di recente, circa 0,31.»
>
> **Tecnico.** «…fattorizzazione: primo algoritmo dimostrato con esponente L_N[1/3], «molto più lento» dei metodi pratici secondo gli stessi autori; logaritmo discreto in campi finiti di caratteristica piccola: da n^O(log n) a n^o(log n).»

La storia pubblicata non è cambiata. La bozza 84 contiene ora la rettifica, la domanda del lettore, la risposta breve, due affermazioni nuove per i primati e la spiegazione visiva che aveva già. È tradotta nelle cinque lingue. Manca solo la conferma della verifica rafforzata, che spetta a una persona.

### Un'approvazione da rifare

Il registro mostra che la revisione 48 è stata compilata, valutata e pubblicata nello stesso secondo, durante una prova automatica del 26 dicembre. Il sito dichiara che ogni storia è approvata da una persona. **Va riletta per intero da chi cura**, insieme alla rettifica.

### Gli altri avvisi

| Passaggio | Avvisi | Che cosa valgono |
|---|---:|---|
| Mandato | 8 | Domanda del lettore vuota: il campo è nuovo |
| Fatti e attribuzione | 11 | 3 sulla storia Cogentic, ripetuti nella bozza; 2 su AlphaProof; 3 sugli esempi sintetici |
| Struttura | 2 | La stessa frase di 41 parole, nella revisione pubblicata e nella bozza |
| Testo automatico | 0 | Da tenere d'occhio |
| Voce | 0 | Da tenere d'occhio |
| Ricerca | 11 | Titolo breve o sommario mancanti |

I due avvisi su AlphaProof erano fondati. Il titolo dava per accertato un risultato che la scheda classifica come dichiarazione del produttore. «Per la prima volta sistemi automatici…» andava oltre la [fonte](https://deepmind.google/discover/blog/ai-solves-imo-problems-at-silver-medal-level/), che riferisce il primato ai propri sistemi. La correzione è nella bozza 106.

Due passaggi non hanno trovato nulla. Restano perché servono soprattutto quando l'assistente sarà acceso. **Se a fine giugno 2027 sono ancora a zero, vanno tolti.**

### Nelle traduzioni e nelle pagine

- Alcune etichette dicevano altro. «Ritrattato o smentito» in inglese era diventato «Retreated or denied»; uno dei termini in tedesco parlava di un tasso fisso. Tutti i testi dell'interfaccia sono stati riletti nelle quattro lingue e circa 300 per lingua corretti, più le storie Cogentic e AlphaProof (nelle parti cambiate) e il percorso su Lean. Restano traduzione automatica solo gli esempi di prova, che non sono pubblici. Una rilettura di madrelingua resta utile.
- Un secondo giro ha trovato errori più gravi, sfuggiti al primo, in biblioteca, schede delle fonti e storia AlphaProof: «gara umana» resa con «razza umana», Gemini diventato «Gémeaux», «Inglese» tradotto «changements climatiques». Corretti circa 200 testi per lingua. Una prova automatica controlla ora nomi propri e numeri; il senso delle frasi va comunque riletto da una persona.
- La pagina sul metodo non spiegava che la popolarità ordina la selezione del giorno, pur non entrando nel punteggio editoriale. Ora lo dice.
- Tutte le pagine della sitemap rispondono, sono indicizzabili e hanno titolo e descrizione propri.

### Termini cambiati

- **«Questa è la prova»**, nei dossier, stava anche sopra semplici dichiarazioni. In un sito che parla di dimostrazioni l'ambiguità pesa: ora è **«Su che cosa si basa»**. La formula precedente veniva dalla revisione.
- In inglese il menu diceva «Topics» e i testi «dossiers». Ora è «Dossiers» ovunque.

## Quando diventa un problema di metodo

- Lo stesso avviso su tre storie di fila: si corregge il modulo o la regola, non la quarta storia.
- Un avviso ignorato a ragione tre volte: la regola è sbagliata. Si cambia in `qa.py` e in VOCE.md.
- Un errore segnalato da chi legge: si aggiunge qui la classe di errore, e un controllo solo se può trovarla.

## Registro

| Data | Storia | Errore | Chi l'ha trovato | Che cosa è cambiato |
|---|---|---|---|---|
| 28/12/2026 | 43 | Primato superato dalla stessa fonte | Avviso | Regole 2 e 5 |
| 28/12/2026 | 43 | Risultato esteso a un caso diverso | Lettura della fonte | Regola 3 |
