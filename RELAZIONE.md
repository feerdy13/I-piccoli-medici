––
# Relazione – [nome gruppo]
Componenti: [nome cognome, matricola]

## Dominio e applicazione (max 150 parole)

## 1. Operazioni e workload
| ID  | Operazione | Tipo (R/W) | Frequenza stimata (A/M/B) | Campi di filtro/ordinamento | Motivazione della stima (1-2 righe) |
|-----|------------|------------|-------------------|-----------------------------|----------------------------------|––
| OP1 |            |            |                   |                             |                                  |

## 2. Modellazione (max 120 parole per relazione)
Relazione 1:
Cardinalità:
Scelta:
Alternativa scartata (eventuale):
Operazioni che motivano la scelta:
Rischio al crescere dei dati:
Esempio:
-------------------------------------------
Relazione 2:
Cardinalità:
Scelta:
Alternativa scartata (eventuale):
Operazioni che motivano la scelta:
Rischio al crescere dei dati:
Esempio: 
-------------------------------------------

Relazione 3:
Cardinalità:
Scelta:
Alternativa scartata (eventuale):
Operazioni che motivano la scelta:
Rischio al crescere dei dati:
Esempio: 
-------------------------------------------

## 3. Validazione (max 100 parole)
Per ogni collezione, spiegare i vincoli imposti nel validatore e il motivo di ciascuno, ad esempio, quale errore nei dati previene. Indicare anche un vincolo che si è deciso di non imporre, e perché.
Esempio di inserimento rifiutato: [file] → [regola violata] → [messaggio d'errore]
Vincolo NON imposto e motivo:


## 4. CRUD (max 80 parole)
| Operazione | File | OP di riferimento (sezione 1) |
|------------|------|-------------------|
Coerenza dei dati duplicati:



## 5. Indici (max 100 parole per indice)
| Indice | OP servite | Stage prima → dopo | docsExamined prima → dopo | keysExamined | nReturned | ms prima → dopo | File explain |
|--------|------------|--------------------|---------------------------|--------------|-----------|-----------------|--------------|

Indici composti – ordine dei campi (se ESR):
Indice scartato (e perchè):


## 6. Query e aggregation
Per ogni pipeline: | Stage | Ruolo (1 riga) |
L'ordine degli stage influisce sulle prestazioni? (1 riga)


## 7. Riflessione critica e uso dell'AI (max 250 parole)
Parti in cui è stata usata l'AI:
Un suggerimento rifiutato e perché:
La decisione di cui siamo meno convinti:
