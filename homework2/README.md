# Progetto Data Management Systems: ClinicalTrials.gov e Neo4j

**Gruppo 5:** Ferdinando Paparo (IE22700107), Pasquale Piccolo (IE22700104), Gabriele Pannuto (IE22700110)

Modellazione a grafo in Neo4j 5 Community del database `clinical_trials_db` costruito in
Homework 1, riscrittura delle query in Cypher (`OP2`, `OP4`, `OP5`, `OP7`, `OP8`),
definizione di vincoli e indici con verifica `PROFILE`, ed equivalenza/confronto con MongoDB.
Le scelte progettuali e i risultati sono documentati in [RELAZIONE_HW2.md](RELAZIONE_HW2.md).

## Struttura di `homework2/`

| Cartella o file | Contenuto |
|---|---|
| `RELAZIONE_HW2.md` | La relazione di Homework 2, sul modello fornito per la consegna |
| `README.md` | Questo file: come eseguire tutto da zero, in ordine |
| `requirements.txt` | Dipendenze Python (`pymongo`, `neo4j`, `tqdm`) |
| `Immagini/` | Diagramma del modello a grafo (`Grafo.png`) e vista di esempio (`bloom-visualisation.png`) |
| `mongodb/` | Implementazione MongoDB delle operazioni a grafo `OP7` e `OP8` (`op7.py`, `op8.py`, [README](mongodb/README.md)) |
| `neo4j/import/` | Script Python `load_neo4j.py` per importare il grafo da MongoDB con verifica automatica dei 7 conteggi |
| `neo4j/schema/` | Vincoli di unicità (`vincoli.cypher`), indice secondario (`indici.cypher`) e audit post-import (`controlli.cypher`) |
| `neo4j/queries/` | Query Cypher `OP2.cypher`, `OP4.cypher`, `OP5.cypher`, `OP7.cypher`, `OP8.cypher` |
| `neo4j/profile/` | Output `PROFILE` prima/dopo gli indici e guida di riproduzione ([README](neo4j/profile/README.md)) |

## Prerequisiti

Tutti i comandi vanno eseguiti dalla **radice del repository** con l'ambiente virtuale
`.venv` di Homework 1 (con `neo4j`, `pymongo` e `tqdm` installati) e il database
MongoDB `clinical_trials_db` già popolato come indicato in `homework1/README.md`.

## Come eseguire tutto da zero, in ordine

### 1. Attivare l'ambiente virtuale e verificare le dipendenze (`neo4j`, `pymongo`, `tqdm`)

**Windows (PowerShell):**

```powershell
.venv\Scripts\activate
pip install -r homework2/requirements.txt
```

**macOS / Linux (bash/zsh):**

```bash
source .venv/bin/activate
pip install -r homework2/requirements.txt
```

### 2. Avviare MongoDB e Neo4j

**Windows (PowerShell) e macOS / Linux (bash/zsh):**

```bash
docker compose -f homework1/docker-compose.yml up -d
```

*(Per l'installazione di Docker — Desktop su Windows/macOS o Engine su Linux — vedere `homework1/README.md`. In alternativa è possibile usare installazioni locali di MongoDB su `mongodb://localhost:27017` e Neo4j 5 Community su `bolt://localhost:7687`, eseguendo nei passi 4–6 `cypher-shell` direttamente senza `docker exec`.)*

*(Su macchine con 8 GB di RAM, prima dell'import si può ridurre temporaneamente in memoria la
cache WiredTiger di MongoDB a 512 MB senza modificare `docker-compose.yml`:
`docker exec clinicaltrials_mongo mongosh admin --quiet --eval "db.adminCommand({ setParameter: 1, wiredTigerEngineRuntimeConfig: 'cache_size=512M' })"`.)*

### 3. Importare il grafo in Neo4j (crea i 4 vincoli e verifica i 7 conteggi)

**Windows (PowerShell):**

```powershell
$env:NEO4J_PASSWORD = "clinicaltrials2026"
.venv\Scripts\python homework2/neo4j/import/load_neo4j.py --svuota
```

**macOS / Linux (bash/zsh):**

```bash
NEO4J_PASSWORD=clinicaltrials2026 .venv/bin/python homework2/neo4j/import/load_neo4j.py --svuota
```

Con `--svuota` lo script cancella tutti i nodi e gli archi prima di importare.

In alternativa, senza `--svuota`, per importare o riprendere un import già iniziato senza cancellare i dati esistenti:

**Windows (PowerShell):**

```powershell
$env:NEO4J_PASSWORD = "clinicaltrials2026"
.venv\Scripts\python homework2/neo4j/import/load_neo4j.py
```

**macOS / Linux (bash/zsh):**

```bash
NEO4J_PASSWORD=clinicaltrials2026 .venv/bin/python homework2/neo4j/import/load_neo4j.py
```

Variabili d'ambiente facoltative, con il valore predefinito: `MONGO_URI` (`mongodb://localhost:27017`),
`MONGO_DB` (`clinical_trials_db`), `NEO4J_URI` (`bolt://localhost:7687`), `NEO4J_USER` (`neo4j`),
`NEO4J_DATABASE` (`neo4j`).

Al termine lo script verifica automaticamente i conteggi di nodi e relazioni rispetto a MongoDB
(259.037 `Studio`, 457.361 `Centro`, 59.391 `Sponsor`, 78.807 `TermineMalattia`,
1.310.516 `SI_SVOLGE_PRESSO`, 407.890 `PARTECIPA_A`, 2.112.295 `INDICIZZATO_CON`).

### 4. Eseguire i controlli di integrità post-import (attese 0 violazioni su tutte le righe)

**Windows (PowerShell):**

```powershell
[Console]::OutputEncoding = $OutputEncoding = New-Object System.Text.UTF8Encoding $false
Get-Content homework2/neo4j/schema/controlli.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026
```

**macOS / Linux (bash/zsh):**

```bash
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 < homework2/neo4j/schema/controlli.cypher
```

### 5. Creare l'indice secondario composto su `Centro(country, city)`

**Windows (PowerShell):**

```powershell
[Console]::OutputEncoding = $OutputEncoding = New-Object System.Text.UTF8Encoding $false
Get-Content homework2/neo4j/schema/indici.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026
docker exec clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 "CALL db.awaitIndexes(300);"
```

**macOS / Linux (bash/zsh):**

```bash
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 < homework2/neo4j/schema/indici.cypher
docker exec clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 "CALL db.awaitIndexes(300);"
```

### 6. Eseguire le query Cypher (`OP2`, `OP4`, `OP5`, `OP7`, `OP8`)

**Windows (PowerShell):**

```powershell
[Console]::OutputEncoding = $OutputEncoding = New-Object System.Text.UTF8Encoding $false
Get-Content homework2/neo4j/queries/OP2.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{malattia: 'neoplasms', stato: 'RECRUITING', minPartecipanti: 100, pagina: 1}"
Get-Content homework2/neo4j/queries/OP4.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{paese: 'United States', citta: 'Boston', malattia: null}"
Get-Content homework2/neo4j/queries/OP5.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{sponsor: 'incyte'}"
Get-Content homework2/neo4j/queries/OP7.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{nct: 'NCT03392025', pagina: 1}"
Get-Content homework2/neo4j/queries/OP8.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{partenza: 'incyte', arrivo: 'stanforduniversity'}"
```

**macOS / Linux (bash/zsh):**

```bash
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{malattia: 'neoplasms', stato: 'RECRUITING', minPartecipanti: 100, pagina: 1}" < homework2/neo4j/queries/OP2.cypher
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{paese: 'United States', citta: 'Boston', malattia: null}" < homework2/neo4j/queries/OP4.cypher
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{sponsor: 'incyte'}" < homework2/neo4j/queries/OP5.cypher
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{nct: 'NCT03392025', pagina: 1}" < homework2/neo4j/queries/OP7.cypher
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{partenza: 'incyte', arrivo: 'stanforduniversity'}" < homework2/neo4j/queries/OP8.cypher
```

### 7. Prove MongoDB di OP7/OP8 e riproduzione dei `PROFILE`

- Per le prove di equivalenza su MongoDB (`op7.py` e `op8.py`, inclusa la paginazione di `NCT05750823`), seguire [mongodb/README.md](mongodb/README.md).
- Per rigenerare tutti i piani `PROFILE` prima e dopo la creazione di vincoli e indice secondario, seguire [neo4j/profile/README.md](neo4j/profile/README.md).