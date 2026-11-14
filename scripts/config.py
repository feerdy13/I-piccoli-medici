from pathlib import Path

# Radice del progetto (calcolata automaticamente ovunque si trovi la cartella)
BASE_DIR = Path(__file__).resolve().parent.parent

# Cartelle dati e documentazione
RAW_DIR = BASE_DIR / "data" / "raw"
PROCESSED_DIR = BASE_DIR / "data" / "processed"
MONGO_OUT_DIR = PROCESSED_DIR / "mongo"
NEO4J_OUT_DIR = PROCESSED_DIR / "neo4j"
DOCS_DIR = BASE_DIR / "docs"

# File specifici
MANIFEST_PATH = RAW_DIR / "manifest.json"
RAW_STUDIES_JSONL = RAW_DIR / "clinicaltrials_raw.jsonl"
RAW_MESH_XML = RAW_DIR / "mesh_descriptors.xml"

# Parametri API ClinicalTrials.gov v2
CT_API_URL = "https://clinicaltrials.gov/api/v2/studies"
PAGE_SIZE = 1000

# Connessioni Database (Docker)
MONGO_URI = "mongodb://localhost:27017/"
MONGO_DB_NAME = "clinical_trials_db"

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASS = "clinicaltrials2026"

# Assicura che le cartelle esistano sempre
for directory in [RAW_DIR, MONGO_OUT_DIR, NEO4J_OUT_DIR, DOCS_DIR]:
    directory.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    print(f"Configurazione OK! Cartella radice rilevata: {BASE_DIR}")