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
| `slides.pptx` | Presentazione del confronto sperimentale tra MongoDB e Neo4j |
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

## Scelta della modalità di esecuzione

Seguire i passi 1–7 scegliendo la modalità **Con Docker** oppure **Senza Docker**. Nei passi 2, 4, 5 e 6 usare i comandi della modalità scelta. L'attivazione dell'ambiente Python e l'importazione del grafo sono comuni a entrambe le modalità.

| Modalità | Software necessario |
|---|---|
| Con Docker | Docker Desktop su Windows/macOS oppure Docker Engine con Compose su Linux. MongoDB e Neo4j vengono eseguiti nei container definiti in `homework1/docker-compose.yml`. |
| Senza Docker | MongoDB Community Server 7.0 e `mongosh` già predisposti per HW1, Neo4j 5 Community, versione 5.23 o successiva della serie 5.x (preferibilmente 5.26 LTS), e gli strumenti `neo4j`, `neo4j-admin` e `cypher-shell` disponibili nel PATH. Per Neo4j 5 usare Java 17, configurato secondo le istruzioni della distribuzione. |

Per l'installazione locale scegliere una distribuzione **Neo4j 5 Community, versione 5.23 o successiva della serie 5.x**, preferibilmente **5.26 LTS**, ed estrarla in una cartella dedicata. Aggiungere la sua directory `bin` al PATH dei terminali usati per queste prove. Per MongoDB seguire [il README principale di Homework 1](../homework1/README.md).

Le guide ufficiali descrivono installazione, configurazione di Java e avvio per ciascun sistema operativo. Selezionare la versione 5 del manuale per la distribuzione utilizzata.

- [Docker](https://docs.docker.com/get-docker/)
- [Download delle distribuzioni Neo4j](https://neo4j.com/deployment-center/)
- [Requisiti di sistema e versioni Java](https://neo4j.com/docs/operations-manual/current/installation/requirements/)
- [Neo4j su macOS](https://neo4j.com/docs/operations-manual/current/installation/osx/)
- [Neo4j su Windows](https://neo4j.com/docs/operations-manual/current/installation/windows/)
- [Neo4j su Linux da archivio](https://neo4j.com/docs/operations-manual/current/installation/linux/tarball/)
- [Cypher Shell](https://neo4j.com/docs/operations-manual/current/cypher-shell/)

Le connessioni utilizzate sono `mongodb://localhost:27017` per MongoDB e `bolt://localhost:7687` per Neo4j. I comandi Cypher usano il database `neo4j`, l'utente `neo4j` e la password `clinicaltrials2026` prevista dal file Compose.

Mantenere attiva la stessa istanza MongoDB in cui è stato caricato `clinical_trials_db` durante HW1. Le directory dei dati delle installazioni locali e dei container sono distinte. Passando da una modalità all'altra, occorre caricare i dati nell'istanza scelta.

## Come eseguire tutto da zero, in ordine

### 1. Attivare l'ambiente virtuale e verificare le dipendenze (`neo4j`, `pymongo`, `tqdm`)

**Windows PowerShell**

```powershell
.\.venv\Scripts\Activate.ps1
pip install -r homework2/requirements.txt
```

**macOS / Linux (bash/zsh)**

```bash
source .venv/bin/activate
pip install -r homework2/requirements.txt
```

### 2. Avviare MongoDB e Neo4j

**Con Docker — macOS/Linux e Windows PowerShell**

Dalla radice del repository eseguire:

```bash
docker compose -f homework1/docker-compose.yml up -d
```

**Senza Docker**

Avviare MongoDB nella stessa modalità e con la stessa directory dati utilizzate in HW1. Se il servizio locale è già attivo sulla porta `27017`, proseguire con l'avvio di Neo4j.

Se per HW1 è stato usato l'avvio manuale in `data/local_mongo/`, aprire un secondo terminale nella **radice del repository** ed eseguire:

```bash
mongod --dbpath homework1/data/local_mongo --bind_ip 127.0.0.1 --port 27017 --wiredTigerCacheSizeGB 2
```

Lasciare aperto il terminale del server. Il percorso deve contenere il database `clinical_trials_db` già caricato. Verificare la connessione dal terminale principale:

```bash
mongosh "mongodb://localhost:27017/" --quiet --eval "db.adminCommand({ ping: 1 })"
```

La risposta deve contenere `ok: 1`.

Per una nuova installazione locale di Neo4j, prima del primo avvio, impostare la password dell'utente `neo4j` con il comando seguente. Eseguirlo con gli strumenti della distribuzione Neo4j 5 installata e la relativa directory `bin` nel PATH.

```bash
neo4j-admin dbms set-initial-password clinicaltrials2026
```

Il comando imposta la password iniziale su una nuova istanza. Se Neo4j è già stato avviato e configurato, usare le credenziali esistenti sostituendo `clinicaltrials2026` nei comandi successivi e nel valore di `NEO4J_PASSWORD` al passo 3.

Per avviare manualmente Neo4j, aprire un ulteriore terminale con gli strumenti Neo4j nel PATH ed eseguire:

```bash
neo4j console
```

Attendere il completamento dell'avvio e lasciare aperto il terminale durante le prove. Se Neo4j è già attivo come servizio con Bolt sulla porta `7687`, proseguire con la verifica della connessione.

Dal terminale principale, nella radice del repository, verificare l'accesso a Neo4j:

```bash
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 "RETURN 1 AS connessione;"
```

La risposta deve contenere `connessione` con valore `1`.

Avviare una sola istanza per ciascuna porta. Per passare dai container alle installazioni locali, arrestare prima i servizi del progetto con `docker compose -f homework1/docker-compose.yml stop`. Per il passaggio inverso, arrestare prima i server locali.

**Riduzione facoltativa della cache MongoDB**

Su macchine con 8 GB di RAM, prima dell'importazione si può ridurre temporaneamente in memoria la cache WiredTiger a 512 MB. La modifica vale per l'istanza MongoDB attualmente in esecuzione.

**Con Docker — macOS/Linux e Windows PowerShell**

```bash
docker exec clinicaltrials_mongo mongosh admin --quiet --eval "db.adminCommand({ setParameter: 1, wiredTigerEngineRuntimeConfig: 'cache_size=512M' })"
```

**Senza Docker — macOS/Linux e Windows PowerShell**

```bash
mongosh "mongodb://localhost:27017/admin" --quiet --eval "db.adminCommand({ setParameter: 1, wiredTigerEngineRuntimeConfig: 'cache_size=512M' })"
```

### 3. Importare il grafo in Neo4j (crea i 4 vincoli e verifica i 7 conteggi)

I comandi seguenti sono comuni alle modalità con Docker e senza Docker. Lo script legge il database MongoDB già caricato e invia nodi e relazioni alla connessione Neo4j configurata.


**Windows PowerShell**

```powershell
$env:NEO4J_PASSWORD = "clinicaltrials2026"
.venv\Scripts\python homework2/neo4j/import/load_neo4j.py --svuota
```

**macOS / Linux (bash/zsh)**

```bash
NEO4J_PASSWORD=clinicaltrials2026 .venv/bin/python homework2/neo4j/import/load_neo4j.py --svuota
```

Con `--svuota` lo script cancella tutti i nodi e gli archi prima di importare.

In alternativa, senza `--svuota`, per importare o riprendere un import già iniziato senza cancellare i dati esistenti:

**Windows PowerShell**

```powershell
$env:NEO4J_PASSWORD = "clinicaltrials2026"
.venv\Scripts\python homework2/neo4j/import/load_neo4j.py
```

**macOS / Linux (bash/zsh)**

```bash
NEO4J_PASSWORD=clinicaltrials2026 .venv/bin/python homework2/neo4j/import/load_neo4j.py
```

Variabili d'ambiente facoltative, con il valore predefinito: `MONGO_URI` (`mongodb://localhost:27017`),
`MONGO_DB` (`clinical_trials_db`), `NEO4J_URI` (`bolt://localhost:7687`), `NEO4J_USER` (`neo4j`),
`NEO4J_DATABASE` (`neo4j`).

Al termine lo script verifica automaticamente i conteggi di nodi e relazioni rispetto a MongoDB
(259.037 `Studio`, 457.361 `Centro`, 59.391 `Sponsor`, 78.807 `TermineMalattia`,
1.310.516 `SI_SVOLGE_PRESSO`, 407.890 `PARTECIPA_A`, 2.112.295 `INDICIZZATO_CON`).

Questi valori si riferiscono al dataset documentato nella relazione. Con un download aggiornato i conteggi possono variare. Lo script calcola i valori attesi dal MongoDB utilizzato e li confronta con quelli del grafo importato.

### 4. Eseguire i controlli di integrità post-import (attese 0 violazioni su tutte le righe)

**Con Docker — Windows PowerShell**

```powershell
[Console]::OutputEncoding = $OutputEncoding = New-Object System.Text.UTF8Encoding $false
Get-Content homework2/neo4j/schema/controlli.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026
```

**Con Docker — macOS / Linux (bash/zsh)**

```bash
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 < homework2/neo4j/schema/controlli.cypher
```

**Senza Docker — macOS/Linux e Windows PowerShell**

Eseguire dalla radice del repository con `cypher-shell` disponibile nel terminale:

```bash
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 -f homework2/neo4j/schema/controlli.cypher
```

Tutti i controlli devono restituire zero violazioni.

### 5. Creare l'indice secondario composto su `Centro(country, city)`

**Con Docker — Windows PowerShell**

```powershell
[Console]::OutputEncoding = $OutputEncoding = New-Object System.Text.UTF8Encoding $false
Get-Content homework2/neo4j/schema/indici.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026
docker exec clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 "CALL db.awaitIndexes(300);"
```

**Con Docker — macOS / Linux (bash/zsh)**

```bash
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 < homework2/neo4j/schema/indici.cypher
docker exec clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 "CALL db.awaitIndexes(300);"
```

**Senza Docker — macOS/Linux e Windows PowerShell**

Eseguire dalla radice del repository con `cypher-shell` disponibile nel terminale:

```bash
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 -f homework2/neo4j/schema/indici.cypher
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 "CALL db.awaitIndexes(300);"
```

### 6. Eseguire le query Cypher (`OP2`, `OP4`, `OP5`, `OP7`, `OP8`)

**Con Docker — Windows PowerShell**

```powershell
[Console]::OutputEncoding = $OutputEncoding = New-Object System.Text.UTF8Encoding $false
Get-Content homework2/neo4j/queries/OP2.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{malattia: 'neoplasms', stato: 'RECRUITING', minPartecipanti: 100, pagina: 1}"
Get-Content homework2/neo4j/queries/OP4.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{paese: 'United States', citta: 'Boston', malattia: null}"
Get-Content homework2/neo4j/queries/OP5.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{sponsor: 'incyte'}"
Get-Content homework2/neo4j/queries/OP7.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{nct: 'NCT03392025', pagina: 1}"
Get-Content homework2/neo4j/queries/OP8.cypher -Raw -Encoding UTF8 | docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{partenza: 'incyte', arrivo: 'stanforduniversity'}"
```

**Con Docker — macOS / Linux (bash/zsh)**

```bash
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{malattia: 'neoplasms', stato: 'RECRUITING', minPartecipanti: 100, pagina: 1}" < homework2/neo4j/queries/OP2.cypher
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{paese: 'United States', citta: 'Boston', malattia: null}" < homework2/neo4j/queries/OP4.cypher
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{sponsor: 'incyte'}" < homework2/neo4j/queries/OP5.cypher
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{nct: 'NCT03392025', pagina: 1}" < homework2/neo4j/queries/OP7.cypher
docker exec -i clinicaltrials_neo4j cypher-shell -u neo4j -p clinicaltrials2026 -P "{partenza: 'incyte', arrivo: 'stanforduniversity'}" < homework2/neo4j/queries/OP8.cypher
```

**Senza Docker — macOS/Linux e Windows PowerShell**

Eseguire dalla radice del repository con `cypher-shell` disponibile nel terminale:

```bash
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 -P "{malattia: 'neoplasms', stato: 'RECRUITING', minPartecipanti: 100, pagina: 1}" -f homework2/neo4j/queries/OP2.cypher
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 -P "{paese: 'United States', citta: 'Boston', malattia: null}" -f homework2/neo4j/queries/OP4.cypher
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 -P "{sponsor: 'incyte'}" -f homework2/neo4j/queries/OP5.cypher
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 -P "{nct: 'NCT03392025', pagina: 1}" -f homework2/neo4j/queries/OP7.cypher
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 -P "{partenza: 'incyte', arrivo: 'stanforduniversity'}" -f homework2/neo4j/queries/OP8.cypher
```

### 7. Prove MongoDB di OP7/OP8 e riproduzione dei `PROFILE`

- Per le prove di equivalenza su MongoDB (`op7.py` e `op8.py`, inclusa la paginazione di `NCT05750823`), seguire [mongodb/README.md](mongodb/README.md).
- Per rigenerare tutti i piani `PROFILE` prima e dopo la creazione di vincoli e indice secondario, seguire [neo4j/profile/README.md](neo4j/profile/README.md).
