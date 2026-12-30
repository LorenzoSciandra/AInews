"""Tassonomia iniziale: temi della sezione 2 con parole chiave in italiano e inglese."""

TOPICS = [
    {
        "slug": "modelli-agenti",
        "name": "Modelli, agenti e strumenti",
        "order": 1,
        "sensitive": False,
        "description": "Cosa posso fare oggi che prima non potevo fare?",
        "keywords": """language model
modello linguistico
modelli linguistici
llm
agent
agente
agenti
agentic
multimodal
multimodale
chatbot
gpt
gemini
claude
llama
mistral
open weights
open-weight
pesi aperti
fine-tuning
inference
inferenza
tool use
assistant
assistente""",
    },
    {
        "slug": "benchmark",
        "name": "Benchmark e valutazioni",
        "order": 2,
        "sensitive": False,
        "description": "Il confronto è equo? Si generalizza al mio compito?",
        "keywords": """benchmark
evaluation
evaluations
valutazione
valutazioni
leaderboard
pass@
swe-bench
mmlu
contamination
contaminazione
evals""",
    },
    {
        "slug": "ricerca",
        "name": "Paper, dati e metodi",
        "order": 3,
        "sensitive": False,
        "description": "Quale ipotesi cambia? Vale la pena replicare?",
        "keywords": """preprint
dataset
reinforcement learning
apprendimento per rinforzo
transformer
training
addestramento
neural network
rete neurale
reti neurali
replication
replica
interpretability""",
    },
    {
        "slug": "matematica",
        "name": "Matematica e ragionamento",
        "order": 4,
        "sensitive": True,
        "description": "Il risultato riguarda una gara, un lemma o un problema aperto?",
        "keywords": """lean
lean 4
mathlib
theorem
teorema
proof
proofs
dimostrazione
dimostrazioni
formal verification
formally verified
verifica formale
formalization
formalizzazione
autoformalization
olympiad
olimpiadi
imo
conjecture
congettura
theorem proving
mathematical reasoning
ragionamento matematico
isabelle
coq""",
    },
    {
        "slug": "agi-sicurezza",
        "name": "AGI, sicurezza e futuri",
        "order": 5,
        "sensitive": True,
        "description": "Quale capacità è osservata? Quali scenari restano plausibili?",
        "keywords": """agi
artificial general intelligence
superintelligence
superintelligenza
ai safety
sicurezza dell'ia
alignment
allineamento
red teaming
oversight
security oversight
misuse
catastrophic
rischi dell'ia
frontier model
modelli di frontiera""",
    },
    {
        "slug": "politica",
        "name": "Politica, regole e geopolitica",
        "order": 6,
        "sensitive": True,
        "description": "Chi ha deciso cosa, dove e da quando?",
        "keywords": """ai act
regolamento
regulation
legge
law
decreto
governo
government
commissione europea
european commission
parlamento
parliament
policy
garante
executive order
export control
linee guida
guidelines
pubblica amministrazione
strategia nazionale""",
    },
    {
        "slug": "infrastrutture",
        "name": "Piani, investimenti e infrastrutture",
        "order": 7,
        "sensitive": False,
        "description": "Il progetto annunciato è partito?",
        "keywords": """investimento
investimenti
investment
data center
datacenter
chip
gpu
supercomputer
supercalcolo
energia
energy
funding
finanziamento
miliardi
billion
pnrr
gigafactory""",
    },
    {
        "slug": "applicazioni",
        "name": "Applicazioni reali",
        "order": 8,
        "sensitive": False,
        "description": "Funziona in un contesto operativo?",
        "keywords": """sanità
health
healthcare
medicina
medical
clinical
clinico
ospedale
hospital
manufacturing
industria
deployment
in produzione
pilot
progetto pilota
robot
robotics
robotica
assistenza clienti
customer service""",
    },
    {
        "slug": "lavoro-societa",
        "name": "Lavoro, istruzione e società",
        "order": 9,
        "sensitive": True,
        "description": "Quali mansioni stanno cambiando? Chi ne beneficia?",
        "keywords": """lavoro
lavoratori
occupazione
occupazionale
employment
jobs
labor market
labour market
workforce
workers
competenze
skills
istruzione
education
studenti
students
scuola
società
society
disuguaglianza
inequality
mansioni
professioni
occupations""",
    },
    {
        "slug": "imparare",
        "name": "Imparare",
        "order": 10,
        "sensitive": False,
        "description": "Da dove parto e cosa saprò fare alla fine?",
        "keywords": """corso
course
tutorial
lezioni
lectures
libro
textbook
guida
notebook
learn lean
imparare""",
    },
]

# Sinonimi per la ricerca (espansione della query, in entrambe le lingue).
SYNONYMS = {
    "lavoro": ["occupazione", "impiego", "employment", "jobs", "workforce", "mansioni", "professioni"],
    "occupazione": ["lavoro", "employment", "jobs"],
    "matematica": ["mathematics", "teorema", "theorem", "dimostrazione", "proof", "lean"],
    "dimostrazione": ["proof", "theorem", "lean"],
    "ia": ["intelligenza artificiale", "artificial intelligence", "ai"],
    "ai": ["intelligenza artificiale", "artificial intelligence", "ia"],
    "modello": ["model", "modelli"],
    "benchmark": ["valutazione", "evaluation"],
    "valutazione": ["benchmark", "evaluation"],
    "sicurezza": ["safety", "security", "alignment"],
    "regole": ["regolamento", "regulation", "ai act", "legge"],
    "corso": ["course", "lezioni", "lectures"],
    "scuola": ["istruzione", "education", "studenti"],
    "agenti": ["agent", "agents", "agentic"],
}
