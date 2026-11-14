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
   - `pip install -r requirements.txt`
2. Avviare il container MongoDB:
   - `docker compose up -d mongodb`
3. Eseguire la pipeline della Fase 1 in ordine:
   - `python scripts/01_download.py`
   - `python scripts/02_profile.py`
   - `python scripts/03_clean.py`
   - `python scripts/04_load_mongo.py`