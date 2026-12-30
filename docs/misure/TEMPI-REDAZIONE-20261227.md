# Tempi editoriali: prima e dopo la selezione con i blocchi (27/12/2026 12:10 UTC)

Database: `ainews`. Comando: `manage.py tempi_redazione`.

## Osservato (dati reali registrati)

- Storie di attualità pubblicate per la prima volta: **1**; dalla rilevazione alla pubblicazione: 0.6 h.
- Sessioni di scrittura con il tempo registrato dal modulo: **0**: nessun tempo umano misurato finora.
- Giudizi alla cieca registrati: **0**.
- Selezione di oggi: 8 storie. Con la regola di prima («bozza pronta», conferma della verifica rafforzata data per scontata) risultavano pronte **0**. Con i blocchi espliciti: da scrivere 8, verifica rafforzata richiesta 5, manca l'originale 0, pronte per la decisione 0; conferma umana ancora da dare: 5.

| # | Storia | Blocchi | Originale | Fonte di | In coda da | Corsia |
|---:|---|---|---|---:|---:|---|
| 1 | vllm v0.36.0 (storia 77) | scrivere | vLLM: vllm v0.36.0 | 49.8 h | 21.3 h | valore |
| 2 | HAT-RAG: A Hierarchical Agentic Retrieval-Augmented Generation Framewo (storia 70) | scrivere, verifica | arXiv: HAT-RAG: A Hierarchical Agentic Retrieval-Augmented G | 115.0 h | 24.2 h | valore |
| 3 | Adversarial Hiring (storia 69) | scrivere, verifica | arXiv: Adversarial Hiring | 99.3 h | 24.2 h | valore |
| 4 | AI is making cyber crime cheaper. Can Australian businesses catch up? (storia 74) | scrivere, verifica | The Conversation: AI is making cyber crime cheaper. Can Aust | 329.5 h | 22.2 h | valore |
| 5 | Feeling sick at 3am? What AI can and can’t tell you (storia 26) | scrivere | The Conversation: Feeling sick at 3am? What AI can and can’t | 64.2 h | 24.7 h | valore |
| 6 | Concorso internazionale ISLP per poster statistici – 2026-2027 (storia 22) | scrivere, verifica | Istat: Concorso internazionale ISLP per poster statistici –  | 97.5 h | 24.7 h | valore |
| 7 | Bringing real-time security oversight to AI agents (storia 9) | scrivere, verifica | Google DeepMind: Bringing real-time security oversight to AI | 118.1 h | 24.7 h | valore |
| 8 | Embedding-free topic discovery in Google Shopping (storia 97) | scrivere | Google Research: Embedding-free topic discovery in Google Sh | 116.2 h | 0.0 h | valore |

Con questi numeri non si può dire quanto tempo risparmia una persona: servono sessioni reali di scrittura e decisione, che il modulo registra da sé (campo `secondi` del registro).

## Simulato (percorso scritto, non tempo umano)

Per sapere che cosa blocca ciascuna delle 8 proposte:

| Percorso | Pagine aperte | Tempo del server (mediana di 3 giri) |
|---|---:|---:|
| Prima: coda, poi scheda e modulo di ogni storia | 17 | 2512 ms |
| Dopo: la sola coda, con blocchi e link al campo | 1 | 347 ms |

Il percorso «prima» usa la coda di oggi, che calcola anche i blocchi: il suo tempo è quindi un po' sovrastimato. La simulazione conta pagine e millisecondi del server; non misura il tempo di lettura né la qualità della decisione. Gira in una transazione annullata: l'utente temporaneo e ogni scrittura spariscono alla fine.
