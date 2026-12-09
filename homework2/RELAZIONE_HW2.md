# Relazione HW2 – [nome gruppo]

Componenti: [nome cognome, matricola]

## 1. Workload esteso

| ID | Operazione | Tipo (R/W) | Frequenza stimata | Campi di filtro/ordinamento | Motivazione della stima (1 riga) |
|----|------------|------------|-------------------|-----------------------------|----------------------------------|
| OP1 | | | | | |

## 2. Modellazione a grafo (max 120 parole per elemento)

Diagramma: [file]

<!-- Ripetere la scheda seguente per ogni elemento del dominio. -->

Elemento del dominio 1 (es. Prodotto – Categoria):

Scelta (nodo / relazione / proprietà / label):

Alternativa scartata:

Operazioni che motivano la scelta:

Rischio al crescere dei dati (supernodi):

-------------------------------------------

Corrispondenza tra i modelli:

| Elemento MongoDB | Elemento Neo4j | Cosa cambia |
|------------------|----------------|-------------|
| | | |

## 3. Import (max 100 parole)

| Nodo/relazione | Numero di nodi/relazioni |
|----------------|--------------------------|
| | |

Eventuali trasformazioni e dati persi o duplicati:

## 4. Vincoli e indici

Vincoli definiti:

Cosa garantiva $jsonSchema e ora non è più garantito, e come lo si compensa:

| Indice | OP che lo usano | Neo4j Operatore prima → dopo | db hits prima → dopo | ms prima → dopo | File PROFILE |
|--------|-----------------|------------------------------|----------------------|-----------------|--------------|
| | | | | | |

## 5. Query in Cypher

| OP | File MongoDB | File Cypher | Più semplice da scrivere e perché (1 riga) |
|----|--------------|-------------|--------------------------------------------|
| | | | |

## 6. Analisi comparativa (max 600 parole)

### Somiglianze

### Differenze

### Esempi

### Vantaggi e limiti

### Prestazioni delle query

### Un'idea diffusa smentita o ridimensionata dai nostri dati

## 7. Riflessione critica e uso dell'AI (max 250 parole)

Parti in cui è stata usata l'AI:

Un suggerimento rifiutato e perché:

Cosa cambieremmo nel modello MongoDB dell'homework 1:
