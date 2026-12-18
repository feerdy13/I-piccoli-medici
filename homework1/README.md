# Progetto Data Management Systems: ClinicalTrials.gov e MeSH

**Gruppo 5:** Ferdinando Paparo (IE22700107), Pasquale Piccolo (IE22700104), Gabriele Pannuto (IE22700110)

Database sulle sperimentazioni cliniche registrate su ClinicalTrials.gov, affiancate dal vocabolario medico MeSH. Il database viene usato prima in MongoDB e poi in Neo4j. Le scelte di modellazione, validazione, operazioni CRUD, indicizzazione e query sono spiegate in [RELAZIONE.md](RELAZIONE.md).

## Struttura del progetto
| Cartella o file | Contenuto |
|---|---|
| `RELAZIONE.md` | La relazione, sul modello fornito per la consegna |
| `README.md` | Questo file: come eseguire tutto da zero, in ordine |
| `import/` | Script di acquisizione, pulizia, caricamento ed esportazione dei campioni, configurazione, manifest delle fonti e rapporti su pulizia e caricamento |
| `schema/` | Validatori `$jsonSchema` e prove di inserimenti rifiutati |
| `crud/` | Script Python delle operazioni CRUD (OP1–OP6), modulo condiviso di coerenza, suite di test e risultati salvati |
| `indexes/` | Script `mongosh` per la creazione degli indici definitivi (e candidato ERS) e script Python per misure, confronto ESR/ERS ed export `stats()` |
| `explain/` | Output completi `explain("executionStats")` prima/dopo, confronto ESR/ERS, inventario indici e output completi `db.stats()` / `coll.stats()` |
| `queries/` | Definizioni delle 3 query e 3 pipeline autonome (OP2–OP5), script di esecuzione e verifica, guida dedicata e risultati salvati in `queries/results/` |
| `sample/` | Campione casuale di 1.000 documenti per collezione |
| `docker-compose.yml` | Avvio di MongoDB e Neo4j in locale |
| `requirements.txt` | Librerie Python necessarie |

I dati veri e propri stanno nella cartella `data/`, che non è su Git perché pesa diversi GB. Gli script la creano da soli:
- `data/raw/`: dati grezzi, come arrivano dalle fonti. Non vanno mai modificati.
- `data/processed/mongo/`: dati puliti, pronti per MongoDB.
- `data/prova/`: download di prova (vedi sotto).

## Scelta della modalità di esecuzione

Seguire i passi 1–12 scegliendo una sola modalità per MongoDB. Nei passi 2, 5 e 9 usare i comandi della modalità scelta. I comandi Python degli altri passi sono comuni a entrambe le modalità.

| Modalità | Software necessario |
|---|---|
| Con Docker | Docker Desktop su Windows/macOS oppure Docker Engine con Compose su Linux. MongoDB viene eseguito nel container definito in `docker-compose.yml`. |
| Senza Docker | MongoDB Community Server 7.0 e MongoDB Shell (`mongosh`) installati localmente. I comandi `mongod` e `mongosh` devono essere disponibili nel terminale. |

La versione 7.0 corrisponde a quella utilizzata nel file Compose del progetto. Entrambe le modalità usano `mongodb://localhost:27017/`, la connessione già configurata negli script Python.

Per installare il software seguire le guide ufficiali adatte al sistema operativo. MongoDB Shell può richiedere un'installazione separata.

- [Docker](https://docs.docker.com/get-docker/)
- [MongoDB Community Server 7.0 su macOS](https://www.mongodb.com/docs/v7.0/tutorial/install-mongodb-on-os-x/)
- [MongoDB Community Server 7.0 su Windows](https://www.mongodb.com/docs/v7.0/tutorial/install-mongodb-on-windows/)
- [MongoDB Community Server 7.0 su Linux](https://www.mongodb.com/docs/v7.0/administration/install-on-linux/)
- [Installazione di MongoDB Shell](https://www.mongodb.com/docs/mongodb-shell/install/)

## Come eseguire tutto da zero, in ordine

1. Dalla **radice del repository**, creare e attivare l'ambiente virtuale Python (condiviso anche con `homework2`), poi entrare in `homework1/` e installare le librerie.

   **macOS / Linux (bash/zsh)**

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   cd homework1
   pip install -r requirements.txt
   ```

   **Windows PowerShell**

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   cd homework1
   pip install -r requirements.txt
   ```

   Con l'ambiente virtuale attivo, usare `python` per i passi successivi. Lanciare tutti i comandi dei passi 2–12 dalla cartella `homework1/` con l'ambiente virtuale attivo.

2. Avviare MongoDB nella modalità scelta.

   **Con Docker**

   Eseguire dalla cartella `homework1/`:

   ```bash
   docker compose up -d mongodb
   ```

   **Senza Docker**

   Se MongoDB è già attivo come servizio locale sulla porta `27017`, verificarne la connessione con il comando riportato sotto.

   Per avviare manualmente una nuova istanza, aprire un secondo terminale nella cartella `homework1/` e usare i seguenti comandi, validi su macOS/Linux e Windows PowerShell. Nel secondo terminale usare `python3` su macOS/Linux se il comando `python` è assente, oppure attivare l'ambiente virtuale anche in quella sessione con `source ../.venv/bin/activate` (macOS/Linux) o `..\.venv\Scripts\Activate.ps1` (Windows PowerShell).

   ```bash
   python -c "from pathlib import Path; Path('data/local_mongo').mkdir(parents=True, exist_ok=True)"
   mongod --dbpath data/local_mongo --bind_ip 127.0.0.1 --port 27017 --wiredTigerCacheSizeGB 2
   ```

   Attendere il messaggio che indica che MongoDB accetta connessioni e lasciare aperto questo terminale durante le prove. I file del database vengono conservati in `data/local_mongo/`. Proseguire dal primo terminale, nella cartella `homework1/` con l'ambiente virtuale attivo.

   Avviare una sola istanza sulla porta `27017`. Se si passa dalla modalità Docker a quella locale, arrestare prima il servizio Docker con `docker compose stop mongodb`. I due avvii usano directory dati distinte e richiedono ciascuno il caricamento previsto al passo 6.

   Verificare la connessione locale con:

   ```bash
   mongosh "mongodb://localhost:27017/" --quiet --eval "db.adminCommand({ ping: 1 })"
   ```

   La risposta deve contenere `ok: 1`.

3. Scaricare i dati grezzi (circa 4 GB di studi e 300 MB di MeSH, una decina di minuti):
   - `python import/01_download.py`
4. Pulire i dati (circa 6 minuti):
   - `python import/02_clean.py`
5. Applicare i validatori `$jsonSchema` sul database di prova ed eseguire i test di validazione (salva gli esiti in `schema/apply_results.txt`, `schema/validation_results.txt` e `schema/validation_results.json`).

   **Con Docker — macOS/Linux e Windows PowerShell**

   ```bash
   docker exec -e DBMS_SCHEMA_DIR=/tmp/dbms-schema -e DBMS_DB=clinical_trials_validation_test clinicaltrials_mongo mongosh --quiet --file /tmp/dbms-schema/apply_validators.js > schema/apply_results.txt
   docker exec -e DBMS_DB=clinical_trials_validation_test -e DBMS_RESULTS_PATH=/tmp/dbms-schema/validation_results.json clinicaltrials_mongo mongosh --quiet --file /tmp/dbms-schema/test_validators.js > schema/validation_results.txt
   ```

   **Senza Docker — macOS/Linux e Windows PowerShell**

   Eseguire i comandi seguenti nel terminale del sistema operativo, con MongoDB Shell (`mongosh`) installata separatamente e disponibile nel PATH, dalla cartella `homework1/`.

   ```bash
   mongosh "mongodb://localhost:27017/" --quiet --eval "process.env.DBMS_SCHEMA_DIR='schema'; process.env.DBMS_DB='clinical_trials_validation_test'; load('schema/apply_validators.js');" > schema/apply_results.txt
   mongosh "mongodb://localhost:27017/" --quiet --eval "process.env.DBMS_DB='clinical_trials_validation_test'; process.env.DBMS_RESULTS_PATH='schema/validation_results.json'; load('schema/test_validators.js');" > schema/validation_results.txt
   ```

   Le variabili impostate in `mongosh` tramite `process.env` indicano il database di prova e i percorsi locali degli schemi e dei risultati. Le assegnazioni valgono per il processo `mongosh` avviato dal comando. In particolare, `DBMS_RESULTS_PATH` permette di scrivere il rapporto JSON nella cartella `schema/` del progetto.

   In Windows PowerShell 5.1, la redirezione `>` salva questi report di testo in UTF-16 LE. La codifica dei file `.txt` può quindi differire tra sistemi operativi.

6. Caricare il database completo in MongoDB (circa 8 minuti). Lo script crea da solo le collezioni `studies`, `centers` e `sponsors` con i validatori attivi (il passo 5 serve solo per i test), carica gli studi, controlla il risultato e scrive `import/report_caricamento.json`:
   - `python import/03_load_mongo.py`
   - per una prova veloce sui primi 2.000 studi, nel database a parte `clinical_trials_db_prova` (il rapporto va in `data/prova/`): `python import/03_load_mongo.py --prova 2000`
   - per ricaricare da capo un database che contiene già dati: `python import/03_load_mongo.py --sovrascrivi`
7. Esportare in `sample/` un campione casuale di 1.000 documenti per collezione (`$sample`, formato Extended JSON Lines) e il riepilogo `sample/sample_summary.json`:
   - `python import/04_export_sample.py`
   - per rigenerare i file anche se esistono già: `python import/04_export_sample.py --sovrascrivi`
8. Eseguire la suite di verifica delle operazioni CRUD sul database dedicato `clinical_trials_crud_test` (lascia intatto `clinical_trials_db` e salva gli esiti in `crud/crud_results.json` e `crud/crud_results.txt`):
   - `python crud/test_crud.py`
9. Creare i 3 indici definitivi su `clinical_trials_db` (non eseguire `create_op2_ers_candidate.js` nella configurazione finale).

   **Con Docker — Windows PowerShell**

   ```powershell
   Get-Content indexes/create_op2_index.js -Raw | docker exec -i clinicaltrials_mongo mongosh --quiet --file /dev/stdin
   Get-Content indexes/create_op4_index.js -Raw | docker exec -i clinicaltrials_mongo mongosh --quiet --file /dev/stdin
   Get-Content indexes/create_op5_index.js -Raw | docker exec -i clinicaltrials_mongo mongosh --quiet --file /dev/stdin
   ```

   **Con Docker — macOS / Linux (bash/zsh)**

   ```bash
   docker exec -i clinicaltrials_mongo mongosh --quiet --file /dev/stdin < indexes/create_op2_index.js
   docker exec -i clinicaltrials_mongo mongosh --quiet --file /dev/stdin < indexes/create_op4_index.js
   docker exec -i clinicaltrials_mongo mongosh --quiet --file /dev/stdin < indexes/create_op5_index.js
   ```

   **Senza Docker — macOS/Linux e Windows PowerShell**

   Eseguire i comandi seguenti nel terminale del sistema operativo, con `mongosh` disponibile nel PATH, dalla cartella `homework1/`.

   ```bash
   mongosh "mongodb://localhost:27017/" --quiet --file indexes/create_op2_index.js
   mongosh "mongodb://localhost:27017/" --quiet --file indexes/create_op4_index.js
   mongosh "mongodb://localhost:27017/" --quiet --file indexes/create_op5_index.js
   ```

10. Esportare gli output completi di `db.stats()` e `coll.stats()` in `explain/`:
    - `python indexes/export_stats.py`
11. *(Facoltativo, per riprodurre le misure sperimentali)* Eseguire:
    - `python indexes/measure_indexes.py` (confronto tra scansione naturale forzata e indici disponibili);
    - `python indexes/compare_op2_indexes.py` (confronto diretto ESR vs ERS con rimozione automatica dell'indice temporaneo ERS).
12. Eseguire le tre query e le tre pipeline della sezione 6, con verifica dei risultati:
    - `python queries/run_queries.py`

## Proseguire con Homework 2

Per l'importazione in Neo4j, mantenere disponibile il database `clinical_trials_db` appena caricato nella modalità scelta. Con MongoDB locale avviato manualmente, lasciare aperto il terminale del server oppure riavviare `mongod` con la stessa directory `homework1/data/local_mongo/` e la stessa porta `27017`. Eseguendo il comando di avvio da `homework1/`, il percorso relativo resta `data/local_mongo`.

Le istruzioni per Neo4j e per l'importazione del grafo sono in [homework2/README.md](../homework2/README.md).

## Fonti dei dati
Le fonti sono due, entrambe pubbliche e gestite dalla U.S. National Library of Medicine (NLM). La descrizione completa di ogni acquisizione (indirizzi, filtri, date, numero di record e checksum SHA-256 dei file) è in [import/manifest.json](import/manifest.json).

### ClinicalTrials.gov
Il registro pubblico degli studi clinici. Gli studi vengono scaricati in JSON dall'[API ufficiale, versione 2](https://clinicaltrials.gov/data-api/api), senza chiave di accesso.

Filtri usati, definiti in `import/config.py`:

| Filtro | Espressione | Motivo |
|---|---|---|
| Solo studi interventistici | `AREA[StudyType]INTERVENTIONAL` | Sono le sperimentazioni cliniche vere e proprie: hanno fasi, bracci e interventi, che servono alle query |
| Prima pubblicazione dal 1° gennaio 2018 | `AREA[StudyFirstPostDate]RANGE[2018-01-01,MAX]` | Porta il volume a 4-5 GB, gestibile su un PC |
| Nessun filtro su età, paese, patologia o stato | — | Servono sia gli studi aperti ai minori sia quelli solo per adulti, per poterli confrontare |

A novembre 2026 questi filtri selezionano 259.037 studi nel registro. Il download del 26 novembre 2026 (dati elaborati da ClinicalTrials.gov il 25 novembre 2026) ha prodotto 4,11 GiB di JSON.

I [termini d'uso](https://clinicaltrials.gov/about-site/terms-conditions) chiedono di citare ClinicalTrials.gov come fonte, di indicare la data in cui ha elaborato i dati (`data_timestamp_utc` nel manifest) e di descrivere le modifiche apportate ai dati (vedi la sezione sulla pulizia).

### MeSH (Medical Subject Headings)
Il vocabolario medico della NLM, che ordina malattie e farmaci in un albero: per esempio "asma" sta sotto "malattie respiratorie". Lo script di acquisizione scarica il file dei descrittori della versione 2026 (`desc2026.xml`, circa 300 MB, 31.110 descrittori) dalla [pagina di download ufficiale](https://www.nlm.nih.gov/databases/download/mesh.html) come riferimento del vocabolario. Sia nella fase MongoDB sia nella successiva fase Neo4j (`homework2/`), per mantenere dati identici nei due sistemi e un confronto alla pari sul workload scelto, la ricerca sulle patologie utilizza invece i termini MeSH e gli antenati già presenti nei record di ClinicalTrials.gov (`conditionSearchTerms` / nodi `TermineMalattia`), senza costruire un albero MeSH separato.

Fonte: U.S. National Library of Medicine, Medical Subject Headings (MeSH), versione 2026. Il progetto non è approvato né sostenuto dalla NLM. Queste indicazioni sono richieste dai [termini d'uso di MeSH](https://www.nlm.nih.gov/databases/download/terms_and_conditions_mesh.html).

## Acquisizione dei dati (`import/01_download.py`)
Lo script scarica le due fonti in `data/raw/` e registra ogni acquisizione nel manifest.

Per ClinicalTrials.gov segue la documentazione ufficiale dell'API:
- pagine da 1.000 studi, il massimo consentito;
- `nextPageToken` per passare alla pagina successiva, con gli stessi parametri in tutte le richieste;
- versione dei dati letta da `/api/v2/version` prima e dopo il download;
- un secondo di pausa tra una richiesta e l'altra.

Per MeSH scarica il file dell'anno scritto in `MESH_YEAR`, in cima allo script, e controlla che sia arrivato intero.

### Comandi
- `python import/01_download.py`: scarica le fonti che mancano. Se il file di una fonte c'è già, quella fonte viene saltata;
- `python import/01_download.py --sovrascrivi`: rifà il download di tutte e due le fonti;
- `python import/01_download.py --prova 2000`: prova veloce su 2.000 studi, salvati in `data/prova/` senza toccare `data/raw/`. MeSH non viene scaricato.

### File prodotti
- `data/raw/clinicaltrials_raw.jsonl`: uno studio per riga, con il contenuto restituito dall'API.
- `data/raw/api_metadata.json`: il modello dei dati dichiarato dall'API, utile per il dizionario dei dati.
- `data/raw/mesh_descriptors.xml`: i descrittori MeSH.
- `import/manifest.json`: fonte, filtri, versione dei dati, date di acquisizione, numero di record e checksum SHA-256, con una parte per ogni fonte.

### Da sapere
- ClinicalTrials.gov aggiorna i dati dal lunedì al venerdì, di solito entro le 14:00 UTC. Se i dati cambiano durante il download, lo script lo segnala nel manifest: in quel caso conviene ripeterlo in un altro orario.
- La NLM pubblica una versione nuova di MeSH ogni anno. Per usarla basta cambiare `MESH_YEAR`.
- Se il download si interrompe basta rilanciare lo script. Le fonti già complete vengono saltate e quella interrotta riparte da capo. Finché un file non è completo resta un file provvisorio `.part`, così non rimane mai un file a metà con il nome definitivo.

## Pulizia dei dati (`import/02_clean.py`)
Lo script legge `data/raw/clinicaltrials_raw.jsonl` senza modificarlo e scrive una copia pulita in `data/processed/mongo/clinicaltrials_clean.jsonl`, con gli stessi studi nello stesso ordine.

### Dati personali
Nel registro non ci sono dati dei singoli pazienti, solo conteggi e statistiche di gruppo. I dati personali riguardano chi conduce gli studi. Lo script:
- toglie nomi, telefoni ed email dei contatti dello studio, dei contatti dei centri clinici e del referente per i risultati;
- toglie il nome dei responsabili scientifici e del ricercatore responsabile, lasciando ruolo ed ente di appartenenza;
- toglie la nota sul responsabile degli eventi non pubblicati, che è un testo libero con nomi;
- sostituisce con un codice ("Persona 1", "Persona 2"...) i nomi delle persone registrate come sponsor, collaboratori o ente dello studio. Una persona si riconosce dalla classe INDIV oppure, se è registrata come ente, da un titolo come "Dr.", "MD" o "PhD";
- sostituisce con "[email rimossa]" gli indirizzi email scritti dentro i testi.

Restano i nomi di persona scritti dentro i testi liberi e quelli di persone registrate come ente senza nessun titolo, perché non si riconoscono in automatico.

### Correzioni e controlli di qualità
- **Date**: diventano date vere per MongoDB (formato `{"$date": ...}`). Quelle con solo anno e mese prendono il giorno 1, e il campo `datePrecision` dice fin dove la data è nota. Quelle impossibili (prima del 1950 o dopo il 2100) vengono tolte.
- **Età**: accanto al testo originale ("6 Months") vengono aggiunti `minimumAgeYears` e `maximumAgeYears`, in anni (0,5).
- **Partecipanti**: gli studi con più di 100.000 partecipanti ricevono il campo `suspicious`, perché il numero va controllato a mano.
- **Enti**: sponsor e collaboratori ricevono il campo `nameKey`, un nome uniformato che fa coincidere le varianti dello stesso ente (es. "Celgene" e "Celgene Corporation"). Nel caricamento ogni `nameKey` diventa un solo sponsor (vedi la sezione sulla trasformazione).
- **Centri clinici**: i centri identici ripetuti nello stesso studio vengono tolti. Le coordinate vengono scritte in GeoJSON, il formato standard di MongoDB per i punti geografici, che il validatore di `centers` controlla; quelle non valide vengono tolte. Le coordinate di ClinicalTrials.gov indicano la città, non il singolo centro.
- **Possibili studi doppi**: vengono cercati (stesso ente con lo stesso codice interno o lo stesso titolo) ed elencati, ma non cancellati.

Quanti dati sono stati tolti o corretti, e l'elenco dei casi da controllare a mano, finiscono in `import/report_pulizia.json`. Il rapporto serve a documentare le modifiche ai dati, come chiedono i termini d'uso di ClinicalTrials.gov.

### Da sapere
- La fase `"NA"` degli studi vuol dire "non applicabile" (studi che non riguardano farmaci), non "dato mancante".
- Il file `clinicaltrials_clean.jsonl` mantiene la struttura annidata della fonte: viene trasformato nelle tre collezioni `studies`, `centers` e `sponsors` dallo script Python di caricamento, che usa `bson.json_util.loads` per convertire le date Extended JSON in vere date BSON.

## Trasformazione nelle tre collezioni (script di caricamento)
Lo script di caricamento (`import/03_load_mongo.py`) legge `clinicaltrials_clean.jsonl` e crea le collezioni `studies`, `centers` e `sponsors`. Le regole per riconoscere lo stesso centro o lo stesso sponsor in studi diversi sono fisse: così il caricamento iniziale e gli inserimenti mensili danno sempre lo stesso risultato.
- **Normalizzazione**: nomi, città e paesi vengono scritti con la stessa funzione di `nameKey`: minuscolo, senza accenti, spazi e punteggiatura, senza "the" all'inizio e senza la forma giuridica alla fine.
- **Centri**: l'`_id` di un centro è `nome|città|paese` normalizzati, per esempio `centerfordermatologyclinicalresearch|fremont|unitedstates`. Alcune aziende non pubblicano il nome del centro e usano un nome generico, come "Research Site" o "GSK Investigational Site". Per i nomi che finiscono con "Site" l'`_id` diventa `nome|città|paese|codice postale`: altrimenti centri diversi della stessa città avrebbero lo stesso `_id`. Le 63 sedi senza nome diventano centri a parte, con `_id` `codice NCT|città|paese`. Se le sedi di uno stesso centro hanno valori diversi (grafia del nome, codice postale, coordinate), il centro tiene il valore più frequente.
- **Una partecipazione per centro**: se in uno studio lo stesso centro compare più di una volta, resta una sola partecipazione: la prima con uno stato dichiarato, altrimenti la prima.
- **Sponsor**: c'è un solo sponsor per ogni `nameKey`, che al caricamento è anche il suo `_id`. Il nome è la variante più frequente. La classe è la più frequente, ma `UNKNOWN` vale solo se non c'è un'altra classe. Esempio: "Incyte Corporation" (301 volte, classe INDUSTRY) e "Incyte, Inc" (1 volta, classe UNKNOWN) diventano lo sponsor `incyte`, classe INDUSTRY. Limite: due enti diversi con lo stesso nome, che cambiano solo per la forma giuridica (per esempio un "Inc" americano e un "Ltd" inglese), diventano uno solo.
- **Codici stabili**: gli `_id` di centri e sponsor si calcolano dai dati della fonte e non cambiano quando un revisore corregge un nome (operazione OP6 della relazione).
- **Studi senza centri**: ricevono una lista dei centri vuota (`contactsLocationsModule.locations: []`), perché il validatore di `studies` la richiede. Sono 22.213 studi su 259.037.

## Operazioni CRUD (`crud/`)
Le operazioni applicative del workload (OP1–OP6) sono implementate in Python con PyMongo, riutilizzando normalizzazione, validatori e controlli di `import/02_clean.py` e `import/03_load_mongo.py` attraverso `crud/common.py`.

| File | Operazioni | OP di riferimento |
|---|---|---|
| `crud/common.py` | Connessione, validatori, risoluzione anagrafiche, sync idempotenti e controlli di coerenza | Condiviso |
| `crud/create.py` | Inserimento di nuovi studi con creazione anagrafiche mancanti, rifiuto duplicati (`11000`) e rollback su errore `121` | OP1 |
| `crud/read.py` | Ricerca paginata per malattia, scheda studio, centri in reclutamento per zona (`$elemMatch`) e riepilogo sponsor | OP2–OP5 |
| `crud/update.py` | Update su array annidato (`arrayFilters`, `$push`, `$pull`), correzioni anagrafiche con propagazione e rigenerazione campi derivati | OP6 |
| `crud/upsert.py` | Riallineamento tramite `replace_one(..., upsert=True)` con guardrail di verifica del revisore | OP1 |
| `crud/delete.py` | Cancellazione selettiva degli studi conservando le anagrafiche e blocco dell'eliminazione di anagrafiche referenziate | OP6 |
| `crud/test_crud.py` | Suite di 15 prove end-to-end (inclusi interruzione simulata, recupero e riesecuzione idempotente) | OP1–OP6 |

### Database di prova e comandi principali
I comandi seguenti vanno lanciati dalla cartella `homework1/`. Tutti gli script usano per impostazione predefinita il database isolato `clinical_trials_crud_test` (selezionabile con `--db`) e bloccano i comandi distruttivi o dimostrativi sul database completo `clinical_trials_db`:
- `python crud/test_crud.py`: esegue tutti i 15 test da zero e salva `crud/crud_results.json` e `crud/crud_results.txt`;
- `python crud/create.py --demo`, `python crud/upsert.py --demo`, `python crud/read.py --demo`, `python crud/update.py --demo`, `python crud/delete.py --demo`: verifiche rapide dei singoli moduli su `clinical_trials_crud_test` (ciascuna demo è eseguibile anche autonomamente);
- `python crud/create.py --file percorso/studio.json --db clinical_trials_crud_test`: inserisce gli studi contenuti in un file JSON o JSONL;
- `python crud/upsert.py --file percorso/rettifica.json --db clinical_trials_crud_test`: riallinea lo studio rettificato contenuto in un file JSON;
- `python crud/delete.py --db clinical_trials_crud_test --nct NCT99991099`: cancella lo studio con il codice NCT indicato;
- `python crud/read.py --db clinical_trials_db --op op2 --condition "Neoplasms" --status RECRUITING --min-enrollment 100`: esempio di lettura di OP2 (sola consultazione) sul database completo;
- `python crud/read.py --db clinical_trials_db --op op3 --nct NCT05750823`: esempio di lettura di OP3 (sola consultazione) sul database completo;
- `python crud/read.py --db clinical_trials_db --op op4 --country Italy --city Milano --condition Vitiligo`: esempio di lettura di OP4 (sola consultazione) sul database completo;
- `python crud/read.py --db clinical_trials_db --op op5 --sponsor incyte --limit 5`: esempio di lettura (sola consultazione) sul database completo.

### Coerenza dei dati duplicati
Gli `_id` di `centers` e `sponsors` restano immutabili dopo OP6; eventuali correzioni aggiornano `nameKey` e `aliasKeys` (per gli sponsor in caso di rinomine successive) o `aliasKeys` (per i centri) così OP1 riconosce sia la vecchia sia la nuova grafia senza creare duplicati. Su MongoDB standalone, OP6 aggiorna prima l'anagrafica (fonte di verità) e poi riallinea le copie in `studies` con funzioni `update_many` idempotenti (`sync_center_copies`, `sync_sponsor_copies`), rieseguibili in sicurezza in caso di interruzione.

## Indici, `explain()` e `stats()` (`indexes/`, `explain/`)
Su `clinical_trials_db` sono stati creati tre indici aggiuntivi su `studies`, mentre `centers` e `sponsors` mantengono il solo indice automatico `_id_` (usato dal `$lookup` di OP4 e dalla lettura dello sponsor in OP5; OP3 usa l'indice `_id_` di `studies`).

| Indice | Collezione | OP | Script | Output `explain()` |
|---|---|---|---|---|
| `idx_op2_esr` | `studies` | OP2 | `indexes/create_op2_index.js` | `explain/op2_prima.json`, `explain/op2_dopo.json` |
| `idx_op4_location` | `studies` | OP4 | `indexes/create_op4_index.js` | `explain/op4_prima.json`, `explain/op4_dopo.json` |
| `idx_op5_sponsor_ids` | `studies` | OP5 | `indexes/create_op5_index.js` | `explain/op5_prima.json`, `explain/op5_dopo.json` |
| `idx_op2_ers` *(scartato)* | `studies` | OP2 | `indexes/create_op2_ers_candidate.js` | `explain/op2_confronto_idx_op2_esr.json`, `explain/op2_confronto_idx_op2_ers.json` |

Gli output completi delle statistiche post-indici (`db.stats()` e `coll.stats()` per tutte e tre le collezioni) sono salvati in `explain/db_stats.json`, `explain/coll_stats_studies.json`, `explain/coll_stats_centers.json`, `explain/coll_stats_sponsors.json` e riepilogati in `explain/stats_summary.json` (`96,58 MiB` totali di indici su `1.983,76 MiB` di storage WiredTiger). L'inventario finale è in `explain/indici_finali.json`.

## Query e aggregation (queries/)

Dopo il caricamento e la creazione degli indici, eseguire dalla cartella `homework1/`:

```bash
python queries/run_queries.py
```

Lo script esegue tre query find (OP2, OP3 e OP4) e tre pipeline aggregate autonome (centri per zona, studi dello sponsor per stato e per fase), senza modificare documenti o indici. Le definizioni sono in `queries/workload.py`; gli output completi e il rapporto dei controlli sono in `queries/results/`.

La prima verifica sul database completo ha superato 12/12 controlli: A1 restituisce 443 centri per 1.925 studi nella zona Boston/United States in reclutamento; A2 e A3 producono rispettivamente 6 gruppi di stato e 6 gruppi di fase sui 302 studi dello sponsor `incyte`. I conteggi per fase deduplicano le fasi all'interno di ciascuno studio e possono sommare a più del totale degli studi distinti.

Per parametri, operatori, stage, risultati e limiti dei controlli vedere [queries/README.md](queries/README.md). Il comando può sovrascrivere soltanto i propri file di risultato; per conservare una nuova esecuzione usare `--out-dir`.
