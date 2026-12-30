# Redazione automatica: cinque agenti e una scrivania

Prepara storie complete a tre livelli, non soltanto schede. Funziona sul computer locale con un modello aperto: nessun
costo, nessun account e nessun testo inviato fuori. Si affianca alla [pubblicazione automatica](PUBBLICAZIONE-AUTOMATICA.md),
che continua a occuparsi dei fatti semplici.

## Chi fa che cosa

| Agente | Compito | Che cosa non può fare |
|---|---|---|
| **Cercatore** | Mette in ordine le notizie recenti per interesse di chi legge. Se la prima pagina è povera guarda fino a 45 giorni indietro, anche fra i documenti archiviati. | Ammettere una fonte esclusa dalle regole: può solo riordinare o scartare. |
| **Riscontri** | Cerca fra i documenti raccolti chi parla dello stesso fatto e distingue conferma, ripresa, contestazione e contesto. | Contare come conferma lo stesso editore, un aggregatore o un testo senza una frase precisa. |
| **Redattore** | Sceglie da 3 a 7 fatti, ciascuno legato a una frase numerata della fonte. Poi scrive titolo, domanda, risposta, limite e i tre livelli. | Usare un fatto senza frase: si perde prima della scrittura. |
| **Critico** | Prima le regole: numeri, nomi, ortografia, lingua, toni, attribuzione. Poi il modello giudica una frase alla volta e scrive che cosa aggiunge alla fonte. | Correggere da solo. Toglie una frase secondaria oppure rimanda al Redattore i soli campi respinti, una volta sola. |
| **Figure** | Sceglie fra dati a confronto, cronologia e meccanismo. Il disegno lo fa il sito. | Disegnare un numero che non sta nella frase citata. Se nessuna forma aiuta, non c'è figura. |

La **scrivania** (`apps/newsroom/agents/desk.py`) li fa lavorare in ordine e decide. È codice con regole fisse, non un modello.

## Che cosa succede alla fine

| Situazione | Livello 1 | Livello 2 |
|---|---|---|
| Tutti i controlli superati, tema non delicato | Bozza per una persona | Esce sul sito |
| Suicidio, autolesionismo, abusi, omicidi, disturbi alimentari | Nessuna bozza: la scrive una persona | Uguale |
| Tema delicato: lavoro, norme, sicurezza, salute, persone vulnerabili | Bozza per una persona | Bozza per una persona |
| Un'altra fonte contesta il fatto | Bozza per una persona | Bozza per una persona |
| Resta un dubbio del Critico su una frase centrale | Bozza con il dubbio in evidenza | Bozza con il dubbio in evidenza |
| Un campo viola le regole fisse anche dopo la correzione, o meno di tre fatti dimostrabili | Nessun testo, il motivo resta nel registro | Uguale |

Una storia uscita così porta l'etichetta «Scheda automatica». Se la approva una persona, l'etichetta non compare.

## Intervenire

In [Redazione](http://127.0.0.1:8000/redazione/#agenti) il riquadro **Redazione automatica** mostra le bozze pronte e l'ultimo
giro, passaggio per passaggio.

- **Metti in pausa** ferma sia le schede sia gli agenti.
- **Sospendi**, nella pagina della storia, la toglie subito dal sito, dal feed e dalla ricerca.
- **Rettifica** corregge un errore già uscito e lascia traccia pubblica.
- **Aggiorna l'interesse** cambia posizione e durata in prima pagina. La scelta di una persona non viene più ricalcolata.
- Una storia modificata, scartata o votata da una persona non viene più toccata dagli agenti.

## Interesse e durata in prima pagina

L'interesse va da 0 a 4 ed è separato dal punteggio. Nasce da regole leggibili in `apps/newsroom/interest.py`.

| Voto | Significato | Esempio |
|---|---|---|
| 4 | Tocca la vita di molti, o è una scoperta che si racconta a chiunque | Salute, scuola, musica |
| 3 | Conseguenza per un gruppo riconoscibile, o risultato scientifico importante | Problemi aperti di matematica |
| 2 | Aiuta a capire che cosa sa fare l'IA | Una nuova versione di un assistente molto usato |
| 1 | Per chi studia | Un metodo di addestramento |
| 0 | Per chi sviluppa | vLLM v0.36.0 |

- Sotto 2 una storia non apre la prima pagina: va in «Per chi sviluppa e per chi studia».
- Con almeno 6 novità le storie precedenti lasciano il posto (`AINEWS_MIN_TODAY`).
- Con meno novità restano le precedenti di maggior valore, fino a 45 giorni, con data ed etichetta «Conta ancora».
- Più una storia interessa, più lentamente scende: un punto al giorno con voto 4, cinque con voto 0.
- Se non basta, si aggiungono al massimo due storie vere dell'archivio, etichettate. Gli esempi sintetici mai.
- Sotto il minimo la pagina propone anche i percorsi di «Impara»: non invecchiano e non sono notizie travestite.
- Un fatto vecchio pubblicato oggi non passa per novità: conta la data del fatto.

## Installazione

```bash
scripts/setup-modello.sh       # circa 4 GB in .runtime/modello, con controllo delle impronte
```

```dotenv
AINEWS_AGENTS_ENGINE=locale    # spento · locale · claude
AINEWS_AGENTS_LEVEL=1          # 1 prepara bozze · 2 pubblica le storie non delicate
AINEWS_AGENTS_PER_CYCLE=2      # storie per giro
AINEWS_AGENTS_DAILY=4          # storie pubblicate in 24 ore
```

```bash
scripts/local.sh restart
scripts/local.sh manage redazione_automatica --proposte     # che cosa sceglierebbe, senza scrivere
scripts/local.sh manage redazione_automatica --massimo 1    # un giro subito
scripts/local.sh manage redazione_automatica --rifai 29     # riscrive una bozza degli agenti mai toccata da una persona
```

Il giro parte dopo quello delle schede semplici, ogni due ore, in un processo separato: raccolta e sito non aspettano.
Il modello si accende per il giro e poi libera la memoria.

Una notizia fermata non si ritenta per 14 giorni. Se cambia il modo di giudicare si aumenta `VERSION` in
`apps/newsroom/agents/critic.py`: i vecchi rifiuti restano nel registro ma non bloccano più.

| Componente | Licenza | Dove |
|---|---|---|
| llama.cpp | MIT | `.runtime/modello/env` |
| Qwen3.5-4B, 4 bit | Apache 2.0 | `.runtime/modello/modello.gguf` |
| Hunspell e dizionario italiano di LibreItalia | LGPL/GPL, GPL 3 | `.runtime/modello/env`, `.runtime/modello/dizionario` |

`claude` usa gli stessi agenti con l'API di Anthropic. È a pagamento e resta spento: serve anche `AINEWS_ASSISTANT=true`.

## Prove del 28 dicembre 2026

Computer con processore a 4 core, senza scheda grafica. Il modello scrive circa 3 token al secondo: una storia richiede
**da 14 a 20 minuti**. Per questo il giro prepara al massimo due storie.

| Notizia | Esito |
|---|---|
| Google, un milione di controlli della vista | Il Critico ha approvato 18 frasi su 18, ma una lettura umana ha trovato tre errori: «usato da un milione di volte», «milioni di controlli» invece di «oltre un milione», «nurse» non tradotto. Ora sono regole fisse e la stessa versione viene respinta. |
| Leader religiosi e IA, 66 interviste | Due versioni con una frase centrale esagerata. Ora arriva in Redazione come bozza con il dubbio segnalato. |

## Prove del 30 dicembre 2026

Primo giro completo sul sito acceso: quattro notizie, nessuna bozza. Il Critico dava lo stesso voto a tutte le righe. Il
metodo è stato misurato su frasi con risposta nota, metà vere e metà false:

| Metodo | Vere accettate | False respinte | Su una bozza vera |
|---|---|---|---|
| Tutte le righe insieme | 13 su 16 | 16 su 16 | 0 sostenute su 27 |
| Una frase alla volta | 12 su 16 | 15 su 16 | 14 su 27 |
| Una alla volta, dicendo prima che cosa aggiunge (in uso) | 9 su 11 | 8 su 9 | 12 su 18, con «triplicato» fermato a ragione |

La terza riga usa un solo articolo e 20 frasi: è un'indicazione, non una garanzia. Una frase falsa ogni tanto passa: la bozza
sulle chiese diceva «gli Stati Uniti stanno testando un chatbot» invece di «una chiesa americana».

Con il nuovo metodo tre notizie su tre sono arrivate in Redazione come bozze complete:

| Notizia | Ultimo giudizio | Figura | Che cosa ha trovato una lettura umana |
|---|---|---|---|
| Leader religiosi e IA | 22 frasi su 22 | Nessuna: due voci valide su tre necessarie | «Gli Stati Uniti stanno testando un chatbot»: è una sola chiesa |
| Chiedere all'IA quando si sta male | 24 su 24, dopo due correzioni | Meccanismo, 3 passi | «Al meno 35%» invece di «in meno del 35%»: ora è una regola fissa |
| L'IA nel percorso di cura | 13 su 13, dopo due correzioni | Meccanismo, 5 passi, ma su un altro aspetto della notizia | Una frase senza verbo; il limite ripete la risposta. Due rifacimenti respinti |

Tutte e tre hanno richiesto una correzione a mano: il livello 2 resta prematuro.

Riscontri ha trovato documenti vicini per 10 notizie recenti su 46, ma nessuna conferma dello stesso fatto: le fonti
raccolte raramente parlano della stessa notizia. La soglia non è stata abbassata.

## Che cosa se ne ricava

- Il modello trova e riassume bene i fatti. Sbaglia nelle sfumature: conseguenze che la fonte non dice, calchi dall'inglese.
- Il suo giudizio su se stesso non basta. Le regole fisse e una persona restano necessarie.
- **Per questo si parte dal livello 1.** Conviene passare al 2 solo dopo una ventina di bozze approvate quasi senza ritocchi.

