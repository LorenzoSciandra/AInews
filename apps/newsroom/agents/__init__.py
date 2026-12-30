"""Redazione automatica: cinque agenti con un compito ciascuno e una decisione finale fatta di regole.

    cercatore   sceglie che cosa merita una storia, fra ciò che abbiamo raccolto
    riscontri   cerca conferme e smentite indipendenti nelle altre fonti
    redattore   scrive la versione divulgativa e quella tecnica, frase per frase dalle fonti
    critico     prova a smontare il testo: numeri, nomi, citazioni, toni, affermazioni non sostenute
    figure      disegna una spiegazione visiva specifica, solo con dati presenti nella fonte

La decisione di pubblicare non è mai del modello: la prendono i controlli di `desk.py`, secondo il livello di
autonomia scelto. Ogni passaggio lascia una riga in `AgentRun`. Vedi `docs/REDAZIONE-AUTOMATICA.md`.
"""
