# AI News · Voce

28 dicembre 2026 · versione 1.0 · discende dal [brief](BRIEF.md)

Serve a chi scrive, a chi traduce e alla redazione assistita. Se hai poco tempo, vai agli [esempi](#esempi-a-coppie): trova il caso più vicino al tuo e segui quello. Le regole che si possono verificare da sole sono in `apps/newsroom/qa.py` e compaiono come avvisi in Redazione. Le stesse regole entrano nelle istruzioni dell'assistente, quando è acceso.

## Quattro qualità

**Precisi, non pedanti.** Diciamo il numero, l'unità e a che cosa si riferisce. Lasciamo al livello Tecnico ciò che non cambia la comprensione. *Se esageriamo:* sembriamo un verbale.

**Sobri, non freddi.** Il fatto regge da solo, senza aggettivi. Apriamo con una domanda o un caso che una persona riconosce. *Se esageriamo:* sembriamo un ufficio stampa istituzionale.

**Franchi sui limiti, non scettici per posa.** Ogni storia dice che cosa manca per esserne sicuri. Se un risultato è solido, lo diciamo con la stessa chiarezza. *Se esageriamo:* ogni notizia sembra una bufala.

**Chiari, non semplificatori.** Usiamo parole comuni e spieghiamo i termini che servono. Non togliamo la condizione che rende vera la frase. *Se esageriamo:* la frase è facile e sbagliata.

## La voce resta, il tono cambia

| Contesto | Tono |
|---|---|
| Titolo | Il fatto e chi lo afferma. Niente attese create ad arte |
| In breve | Asciutto. Chi, che cosa, quanto è verificato |
| Capire | Più lento e concreto. Un esempio prima della definizione |
| Tecnico | Denso ma leggibile. Unità, condizioni, identificativi |
| Che cosa resta incerto | Piano. Il dubbio è un'informazione, non una scusa |
| Nessuna novità | Sereno. Lo diciamo e lasciamo andare chi legge |
| Pagina non trovata | Pratico. Una causa probabile, due strade |
| Problema tecnico | Che cosa non funziona e che cosa funziona ancora |
| Rettifica | Diretto. Che cosa era sbagliato, che cosa è vero, come cambia la conclusione |
| Dati e riservatezza | Letterale. Che cosa resta sul dispositivo, che cosa arriva al server |
| Percorsi di studio | Incoraggiante senza complimenti. Quanto serve sapere prima e che cosa saprai fare dopo |
| Social | Una domanda per scheda. Il limite resta nella stessa scheda del risultato |
| Risposta a una segnalazione | Grata e concreta. Che cosa abbiamo controllato e che cosa faremo |
| Notizie su danni a persone | Più sobrio del solito. Nessuna figura giocosa, nessun ripasso a quiz |

## Parole

**Usiamo**

- *rivendica, dichiara, attribuisce, stima*: quando il risultato lo dice chi l'ha prodotto.
- *verificato*: solo se sappiamo da chi e come.
- *sconosciuto, non indicato*: quando la fonte tace. Non significa zero.
- *sistema, modello, programma*: il nome della cosa, non «l'intelligenza artificiale» in generale.
- *rettifica* per un errore, *aggiornamento* per un fatto nuovo. Non sono sinonimi.

**Evitiamo**

- *rivoluzionario, epocale, dirompente, senza precedenti*: promettono più di quanto una fonte dimostri.
- *il modello capisce, pensa, vuole*: diciamo che cosa fa e come è stato misurato.
- *secondo gli esperti, gli studi dimostrano*: diciamo chi, con il collegamento.
- *in un mondo in cui, è importante notare, in conclusione*: riempitivo.
- *per la prima volta, il miglior risultato*: ammessi solo se la fonte lo dice e c'è un'affermazione collegata.

**Termini tecnici.** Li teniamo se il lettore li ritroverà altrove (*benchmark*, *preprint*, *token*) e li spieghiamo alla prima comparsa. Le sigle in «In breve» si sciolgono sempre.

## Grammatica e stile

| Scelta | Regola |
|---|---|
| Persona | «tu» a chi legge, «noi» solo per le scelte della redazione |
| Lunghezza | Frasi di 15–25 parole. Oltre 38 arriva un avviso |
| Forma | Attiva, con il soggetto che compie l'azione |
| Maiuscole | Solo la prima parola del titolo e i nomi propri |
| Numeri | In lettere fino a dieci nel discorso, in cifre per misure, date e confronti |
| Decimali | Virgola in italiano: 0,31 |
| Date | Giorno del fatto e giorno della pubblicazione, mai confusi. Evita «oggi» e «ieri» in una storia che resta |
| Virgolette | «caporali» per citazioni e termini. Il testo fra virgolette è di altri e resta com'è |
| Trattino lungo | Da evitare. Punto o virgola |
| Punto esclamativo, emoji | Mai |
| Elenchi | Quando le voci sono davvero parallele. Un ragionamento sta in un paragrafo |

## Esempi a coppie

Le frasi «Così» segnate con ● sono già sul sito. Le altre sono proposte. Le frasi «Non così» sono scritte per mostrare l'errore.

**1. Titolo di una dichiarazione**
Non così: *L'IA di Google risolve otto problemi matematici irrisolti*
Così: *Google: un sistema di agenti basato su Gemini rivendica nuove dimostrazioni in otto problemi di matematica* ●
Il verbo dice che il risultato è dichiarato. «Risolve» lo darebbe per accertato.

**2. Titolo breve**
Non così: *Otto problemi, una sola IA: ecco che cosa è successo*
Così: *Google rivendica otto dimostrazioni trovate con l'IA*
Più corto non vuol dire più vago.

**3. Sommario**
Non così: *Un risultato che potrebbe cambiare la matematica per sempre.*
Così: *Risultati annunciati dal produttore; controllo in Lean 4 o da esperti, senza dettaglio per singolo risultato.* ●
Il sommario porta il dubbio principale, non l'enfasi.

**4. Primato**
Non così: *Il miglior risultato precedente era 1/3.*
Così: *La garanzia classica era 1/3; un lavoro recente, citato nello stesso post, arriva a circa 0,31.*
È un errore vero, trovato in una nostra storia. Vedi il [controllo editoriale](QA-EDITORIALE.md#che-cosa-ha-trovato-sui-testi-esistenti).

**5. Dato mancante**
Non così: *Nessuna delle prove è stata verificata con Lean.*
Così: *Il post non dice quali risultati siano passati da Lean e quali solo dalla lettura di esperti.* ●
Se la fonte non lo dice, il numero è sconosciuto. Non è zero.

**6. Spiegazione in «Capire»**
Non così: *Un equilibrio ε-approssimato è un profilo di strategie con rimpianto limitato da ε.*
Così: *Un fattore 1/5 significa che nessun giocatore guadagna più di 1/5 cambiando strategia.* ●
La definizione formale va nel livello Tecnico.

**7. Capacità di un sistema**
Non così: *Il modello capisce la geometria come un matematico.*
Così: *Il sistema ha risolto il problema di geometria della gara; il resoconto non misura altri tipi di problema.*
Che cosa ha fatto, e fin dove arriva la prova.

**8. Lavoro**
Non così: *L'IA cancellerà il 40% dei posti nell'assistenza clienti.*
Così: *Lo studio stima quanti compiti cambiano, non quanti posti si perdono.*
Un compito esposto non è un posto perso.

**9. Nessuna novità**
Non così: *Ops, oggi è tutto tranquillo! Torna presto.*
Così: *Nessuna novità dalla tua ultima visita. Puoi chiudere la pagina.* ●
Finire è un buon risultato.

**10. Elenco vuoto**
Non così: *Nessun elemento.*
Così: *Non hai ancora salvato storie. Usa il pulsante «Salva» su una storia per ritrovarla qui.* ●
Che cosa manca e come rimediare.

**11. Problema tecnico**
Non così: *Si è verificato un errore.*
Così: *La memoria locale è disattivata: le preferenze non possono essere ricordate. Lettura, ricerca e filtri funzionano comunque.* ●
Che cosa non va e che cosa resta disponibile.

**12. Pagina non trovata**
Non così: *Errore 404.*
Così: *Questa pagina non c'è. L'indirizzo può contenere un errore, oppure la storia non è pubblica.* ●
Non diciamo mai se esiste una bozza.

**13. Dati personali**
Non così: *La tua privacy ci sta a cuore.*
Così: *Interessi, salvati e cronologia di lettura restano nella memoria locale del tuo browser.* ●
Un fatto controllabile al posto di una promessa.

**14. Rettifica**
Non così: *Abbiamo migliorato la formulazione di un passaggio.*
Così: *Avevamo scritto che il miglior risultato precedente era 1/3. La fonte cita anche un lavoro recente che arriva a circa 0,31. Il miglioramento annunciato resta, ma è più piccolo di quanto avevamo indicato.*
L'errore si nomina, poi si dice che cosa cambia.

**15. Chi siamo**
Non così: *Siamo il punto di riferimento per l'informazione sull'IA.*
Così: *AI News seleziona poche storie e le racconta a tre profondità, con la fonte vicino a ogni affermazione.* ●
Che cosa troverai, non quanto siamo bravi.

**16. Limiti del metodo**
Non così: *Monitoriamo tutto il web per non farti perdere nulla.*
Così: *Nessun insieme di fonti copre tutto il web. Qui trovi quali fonti leggiamo, a quali condizioni, quando le abbiamo controllate l'ultima volta e come scegliamo che cosa pubblicare.* ●

**17. Scheda per i social**
Non così: *8 problemi risolti dall'IA. Il numero 5 ti stupirà*
Così: *Quante delle otto prove sono state verificate con Lean? La fonte non lo specifica.*
Il limite sta nella stessa scheda, perché la scheda può girare da sola.

**18. Risposta a una segnalazione**
Non così: *Grazie per il feedback, lo terremo in considerazione.*
Così: *Hai ragione: la fonte riporta 0,31. Abbiamo pubblicato la rettifica, la trovi in cima alla storia.*
Si scrive solo dopo aver controllato e pubblicato.

## Glossario per le traduzioni

Questi termini hanno un significato preciso nel nostro metodo. In ogni lingua se ne usa uno solo. I cataloghi in `apps/public/locales/` fanno fede; un test blocca i termini più delicati.

| Italiano | Inglese | Francese | Spagnolo | Tedesco |
|---|---|---|---|---|
| Dichiarazione del produttore | Developer claim | Déclaration du développeur | Declaración del desarrollador | Angabe des Entwicklers |
| Preprint non revisionato | Preprint, not peer reviewed | Prépublication sans évaluation par les pairs | Preprint sin revisión por pares | Preprint ohne Peer-Review |
| Pubblicato con revisione paritaria | Published after peer review | Publié après évaluation par les pairs | Publicado con revisión por pares | Nach Peer-Review veröffentlicht |
| Replica indipendente | Independent replication | Réplication indépendante | Replicación independiente | Unabhängige Replikation |
| Atto ufficiale | Official document | Acte officiel | Acto oficial | Amtliches Dokument |
| Stima | Estimate | Estimation | Estimación | Schätzung |
| Contestato | Disputed | Contesté | Cuestionado | Umstritten |
| Ritrattato o smentito | Retracted or refuted | Rétracté ou démenti | Retractado o desmentido | Zurückgezogen oder widerlegt |
| Rettifica | Correction | Rectification | Corrección | Korrektur |
| In breve | In brief | En bref | En breve | Kurzfassung |
| Capire | Explained | Comprendre | Entender | Erklärt |
| Tecnico | Technical | Technique | Técnico | Fachdetails |

In tedesco si dà del «Sie», in francese del «vous», in spagnolo del «tú».

## Prova di tenuta

Punteggi da 1 a 5 assegnati rileggendo la revisione 48 (Cogentic). Sono un giudizio, non una misura. Sotto 3 il testo è fuori voce.

| Qualità | Voto | Perché |
|---|---:|---|
| Precisi, non pedanti | 2 | «In breve» presenta 1/3 come miglior risultato precedente, mentre il Tecnico riporta 0,31 |
| Sobri, non freddi | 4 | Nessun aggettivo di troppo; manca una domanda in apertura |
| Franchi sui limiti | 5 | Dice quale controllo manca e chi ha risultati simili |
| Chiari, non semplificatori | 4 | Buon esempio sull'equilibrio; «Cosa è cambiato» ha una frase di 41 parole |

Il voto basso viene da un errore di fatto, non dallo stile: per questo i fatti si controllano prima della voce.

## Come cambia questo documento

Lo aggiorna chi cura il sito, quando due testi approvati contraddicono una regola o quando un avviso sbaglia più spesso di quanto aiuti. Cambia insieme `apps/newsroom/qa.py`, che applica le stesse regole.

| Versione | Data | Che cosa cambia |
|---|---|---|
| 1.0 | 28 dicembre 2026 | Prima stesura, sui testi già pubblicati |
