# Progetto Data Management Systems: ClinicalTrials.gov & NLM MeSH

**Gruppo:** Ferdinando Paparo (IE12700107), Pasquale Piccolo (IE12700104), Gabriele Pannuto (IE12700110)

## Struttura del Progetto
- `scripts/`: Script Python per acquisizione, profilazione, pulizia e caricamento nei DBMS.
- `data/raw/`: Dati grezzi immutabili e `manifest.json` (URL, licenza, data, SHA-256).
- `data/processed/`: Dati puliti e integrati (`mongo/` in JSONL, `neo4j/` in CSV).
- `docs/`: Documentazione delle fonti, dizionario dati, report qualità e pipeline.

## Istruzioni di Esecuzione - Fase 1 (Acquisizione, Pulizia e MongoDB)
1. Creare e attivare l'ambiente virtuale Python:
   - `python -m venv .venv`
   - `.venv\Scripts\activate` (Windows) oppure `source .venv/bin/activate` (macOS/Linux)
   - `pip install -r requirements.txt`
2. Avviare il container MongoDB:
   - `docker compose up -d mongodb`
3. Eseguire la pipeline della Fase 1 in ordine:
   - `python scripts/01_download.py`
   - `python scripts/02_profile.py`
   - `python scripts/03_clean.py`
   - `python scripts/04_load_mongo.py`

## Acquisizione dei dati (`scripts/01_download.py`)
Lo script scarica gli studi dall'[API v2 di ClinicalTrials.gov](https://clinicaltrials.gov/data-api/api) seguendo la documentazione ufficiale:
- pagine da 1.000 studi, il massimo consentito;
- `nextPageToken` per passare alla pagina successiva, con gli stessi parametri in tutte le richieste;
- versione dei dati letta da `/api/v2/version` prima e dopo il download.

### Filtri
Sono definiti in `scripts/config.py` e passati all'API nel parametro `filter.advanced`:

| Filtro | Espressione | Motivo |
|---|---|---|
| Solo studi interventistici | `AREA[StudyType]INTERVENTIONAL` | Sono le sperimentazioni cliniche vere e proprie: hanno fasi, bracci e interventi, che servono alle query |
| Prima pubblicazione dal 1° gennaio 2018 | `AREA[StudyFirstPostDate]RANGE[2018-01-01,MAX]` | Porta il volume a 4-5 GB, gestibile su un PC |
| Nessun filtro su età, paese, patologia o stato | — | Servono sia gli studi aperti ai minori sia quelli solo per adulti, per poterli confrontare |

A novembre 2026 questi filtri selezionano 257.625 studi su 611.234 presenti nel registro. Il download del 16 novembre 2026 (dati di ClinicalTrials.gov del 13 novembre) ha prodotto 4,08 GB di JSON in circa 10 minuti.

### Comandi
Dalla radice del progetto:
- `python scripts/01_download.py`: acquisizione completa;
- `python scripts/01_download.py --sovrascrivi`: rifà l'acquisizione al posto di quella già presente;
- `python scripts/01_download.py --prova 2000`: prova veloce su 2.000 studi, salvati in `data/prova/` senza toccare `data/raw/`.

### File prodotti in `data/raw/`
- `clinicaltrials_raw.jsonl`: uno studio per riga, con il contenuto restituito dall'API. Non va mai modificato.
- `api_metadata.json`: il modello dei dati dichiarato dall'API, utile per il dizionario dei dati.
- `manifest.json`: fonte, filtri, versione dei dati, date di acquisizione, numero di studi e checksum SHA-256. È l'unico file di `data/raw/` versionato su Git.

### Da sapere
- ClinicalTrials.gov aggiorna i dati dal lunedì al venerdì, di solito entro le 14:00 UTC. Se i dati cambiano durante il download, lo script lo segnala nel manifest: in quel caso conviene ripeterlo in un altro orario.
- I [termini d'uso](https://clinicaltrials.gov/about-site/terms-conditions) chiedono di citare ClinicalTrials.gov come fonte, di indicare la data in cui ha elaborato i dati (`data_timestamp_utc` nel manifest) e di descrivere le modifiche apportate.
- Se `clinicaltrials_raw.jsonl` esiste già, lo script si ferma per non sovrascrivere i dati grezzi, a meno di usare `--sovrascrivi`.
- Se il download si interrompe basta rilanciare lo script: riparte da capo. Finché non è completo i dati restano in un file provvisorio `.part`, così non rimane mai un file a metà con il nome definitivo.