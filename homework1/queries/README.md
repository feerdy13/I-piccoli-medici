# Query e aggregation — Sezione 6

## Esecuzione

Dalla **radice del repository**, entrare nella cartella `homework1/`:

```bash
cd homework1
```

Eseguire i comandi successivi da questa cartella. L'ambiente virtuale e il database completo `clinical_trials_db` devono essere già stati preparati seguendo [il README principale di Homework 1](../README.md).

### Avvio di MongoDB

Usare la stessa modalità e la stessa istanza MongoDB in cui è stato caricato il database completo. Entrambe le modalità usano la connessione `mongodb://localhost:27017/` già configurata negli script Python.

**Con Docker**

Avviare il servizio definito nel file Compose:

```bash
docker compose up -d mongodb
```

**Senza Docker**

Se MongoDB è già attivo come servizio locale sulla porta `27017`, proseguire con l'attivazione dell'ambiente virtuale.

Se è stato usato l'avvio manuale descritto nel README principale, mantenere aperto il terminale del server. Per riavviare quella stessa istanza, aprire un secondo terminale nella cartella `homework1/` ed eseguire:

```bash
mongod --dbpath data/local_mongo --bind_ip 127.0.0.1 --port 27017 --wiredTigerCacheSizeGB 2
```

Il percorso `data/local_mongo` deve essere quello contenente il database già caricato. Attendere che MongoDB accetti connessioni e lasciare aperto il terminale del server. Proseguire dal primo terminale.

### Attivazione dell'ambiente ed esecuzione

I comandi Python sono comuni a entrambe le modalità.

**macOS / Linux (bash/zsh)**

```bash
source ../.venv/bin/activate
python queries/run_queries.py
```

**Windows PowerShell**

```powershell
..\.venv\Scripts\Activate.ps1
python queries/run_queries.py
```

Sono usate le librerie già presenti in requirements.txt; non occorre reinstallare MongoDB o ricaricare dati. Lo script esegue soltanto letture sul database: non inserisce/cancella documenti e non crea/cancella indici. Sovrascrive i propri output locali in `queries/results/`; per conservare una nuova esecuzione separata usare `--out-dir`.

Parametri disponibili:

```bash
python queries/run_queries.py --help
python queries/run_queries.py --out-dir data/prova/query_sezione6
```

Le condizioni predefinite sono: malattia Neoplasms, studio RECRUITING, almeno 100 partecipanti; codice NCT05750823; zona United States/Boston; sponsor incyte. `--area-condition` aggiunge il filtro facoltativo di malattia a Q3/A1. `--condition`, `--status` e `--min-enrollment` riguardano Q1; il filtro di partecipazione Q3/A1 rimane RECRUITING, come OP4.

## Definizioni

Tutte le query e pipeline sono costruite in `queries/workload.py`. Il programma `run_queries.py` le esegue, salva risultati e definizioni complete e verifica la coerenza.

| ID | Funzione | Scopo | OP |
|---|---|---|---|
| Q1 | build_q1 | Prima pagina di studi per malattia, stato e soglia, con proiezione e sort | OP2 |
| Q2 | build_q2 | Documento completo per codice NCT, senza escludere sedi non reclutanti | OP3 |
| Q3 | build_q3 | Studi con sedi reclutanti nella zona; mostra tutte le sedi corrispondenti | OP4 |
| A1 | build_a1 | Centri distinti della zona con studi e anagrafica | OP4 |
| A2 | build_a2 | Studi dello sponsor raggruppati per stato | OP5 |
| A3 | build_a3 | Studi dello sponsor raggruppati per fase | OP5 |

Q1 riutilizza filtro, proiezione e ordinamento di crud/read.py. Misura/esegue la lettura paginata, senza il conteggio totale separato dell'interfaccia CRUD.

Q3 usa `$elemMatch` nel filtro per collegare paese, città e stato alla stessa sede; la proiezione usa `$filter` per mostrare tutte le sedi corrispondenti. L'espressione di proiezione non trasforma Q3 in una pipeline aggregate: rimane un comando find. Q3 non equivale ad A1: restituisce studi, non centri raggruppati.

A1 riutilizza l'intera pipeline OP4 esistente. A2 e A3 riutilizzano le regole dei rami byStatus e byPhase della OP5, ma sono eseguite come **due comandi aggregate autonomi**, ciascuno con il proprio match iniziale. Non contiamo semplicemente due rami di un unico facet come due pipeline eseguite.

## Stage

- A1: match, unwind, match, group, lookup, unwind, project — 7 stage.
- A2: match, group, project — 3 stage.
- A3: match, project, unwind, group, project — 5 stage.

A1 soddisfa lookup/unwind e il requisito di almeno tre stage. Anche A2 e A3 hanno almeno tre stage. Non sono stati aggiunti nuovi indici per queste letture.

In A3 le fasi vengono deduplicate nello studio con setUnion prima di unwind. Un array vuoto o assente confluisce in NOT_SPECIFIED; NA resta il valore della fonte «non applicabile». Uno studio con più fasi contribuisce una volta a ciascuna fase: la somma dei gruppi per fase può superare il totale degli studi distinti.

## Risultati e controlli

I file Q1.json–Q3.json e A1.json–A3.json contengono definizione e risultati completi in Extended JSON. `query_results.json` contiene parametri, data, conteggi e controlli. I risultati di group senza sort non hanno un ordine garantito.

Prima esecuzione verificata sul database completo, 4 dicembre 2026:

| ID | Documenti restituiti |
|---|---:|
| Q1 | 20 |
| Q2 | 1 |
| Q3 | 20 |
| A1 | 443 |
| A2 | 6 |
| A3 | 6 |

A1 copre 1925 studi selezionati; A2/A3 considerano 302 studi dello sponsor. Gli output A2/A3 sono gruppi, non singoli studi.

Sono stati superati 12/12 controlli reali: filtri e ordinamento Q1; esistenza della scheda Q2; sedi filtrate Q3; unicità centri, copertura studi, conteggi/partecipazioni e riferimenti A1; confronto A2/A3 con conteggi Python indipendenti e somma per stato uguale agli studi distinti.

Con parametri personalizzati senza corrispondenze, i controlli di non-vuoto possono fallire legittimamente: ciò non significa che MongoDB abbia rifiutato la query. Il programma segnala il fallimento nel rapporto.

Queste prove non sono nuovi benchmark della sezione 5. Non sono stati inventati tempi o conteggi nella relazione.

## Vincoli della relazione

La sezione deve mantenere la tabella delle tre query (ID, scopo/operatori, file, OP) e, per ciascuna delle tre pipeline, una tabella Stage/Ruolo con una spiegazione concisa per stage e una riga sull'ordine e le prestazioni.

Le query coprono uguaglianza, confronto gte, condizioni combinate, array, proiezioni, ordinamento e limit. I dettagli completi stanno nel codice e nei risultati, evitando lunghi listing nella relazione.

## Nota per la riflessione sull'AI

Durante la prima prova è emerso un suggerimento tecnico non valido: proiettare `$elemMatch` direttamente sul percorso annidato `protocolSection.contactsLocationsModule.locations`. MongoDB ha restituito codice 31275: «Cannot use $elemMatch projection on a nested field». La proiezione è stata sostituita con `$filter`, mantenendo `$elemMatch` nel predicato. La versione corretta ha superato i controlli reali.
