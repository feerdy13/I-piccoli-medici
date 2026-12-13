from pathlib import Path

# Directory base dell’homework MongoDB, ricavata dalla posizione di questo file
BASE_DIR = Path(__file__).resolve().parent.parent

# Cartelle della consegna MongoDB
IMPORT_DIR = BASE_DIR / "import"
SCHEMA_DIR = BASE_DIR / "schema"
CRUD_DIR = BASE_DIR / "crud"
INDEXES_DIR = BASE_DIR / "indexes"
EXPLAIN_DIR = BASE_DIR / "explain"
QUERIES_DIR = BASE_DIR / "queries"
SAMPLE_DIR = BASE_DIR / "sample"

# Cartelle dati locali (ignorate da Git)
RAW_DIR = BASE_DIR / "data" / "raw"
TEST_DIR = BASE_DIR / "data" / "prova"  # download di prova (01_download.py --prova)
PROCESSED_DIR = BASE_DIR / "data" / "processed"
MONGO_OUT_DIR = PROCESSED_DIR / "mongo"
NEO4J_OUT_DIR = PROCESSED_DIR / "neo4j"

# File specifici
MANIFEST_PATH = IMPORT_DIR / "manifest.json"
RAW_STUDIES_JSONL = RAW_DIR / "clinicaltrials_raw.jsonl"
RAW_API_METADATA = RAW_DIR / "api_metadata.json"
RAW_MESH_XML = RAW_DIR / "mesh_descriptors.xml"
CLEAN_STUDIES_JSONL = MONGO_OUT_DIR / "clinicaltrials_clean.jsonl"
CLEANING_REPORT = IMPORT_DIR / "report_pulizia.json"

# Parametri API ClinicalTrials.gov v2 (documentazione: https://clinicaltrials.gov/data-api/api)
CT_API_URL = "https://clinicaltrials.gov/api/v2/studies"
CT_VERSION_URL = "https://clinicaltrials.gov/api/v2/version"
CT_METADATA_URL = "https://clinicaltrials.gov/api/v2/studies/metadata"
CT_TERMS_URL = "https://clinicaltrials.gov/about-site/terms-conditions"
PAGE_SIZE = 1000  # massimo consentito dall'API
CT_REQUEST_PAUSE = 1.0  # secondi tra una richiesta e l'altra, per non sovraccaricare il servizio

# Filtro di acquisizione (sintassi Essie, parametro filter.advanced dell'API).
# Download del 26/11/2026: 259.037 studi, 4,11 GiB di JSON.
CT_FILTER_ADVANCED = (
    "AREA[StudyType]INTERVENTIONAL"
    " AND AREA[StudyFirstPostDate]RANGE[2018-01-01,MAX]"
)
CT_FILTER_DESCRIPTION = [
    "Tipo di studio: solo interventistici (StudyType = INTERVENTIONAL), cioè le sperimentazioni cliniche vere e proprie",
    "Prima pubblicazione su ClinicalTrials.gov dal 1° gennaio 2018 in poi (StudyFirstPostDate >= 2018-01-01)",
    "Nessun filtro su età, paese, patologia o stato: restano sia gli studi aperti ai minori sia quelli solo per adulti",
]

# Connessioni Database (Docker)
MONGO_URI = "mongodb://localhost:27017/"
MONGO_DB_NAME = "clinical_trials_db"

NEO4J_URI = "bolt://localhost:7687"
NEO4J_USER = "neo4j"
NEO4J_PASS = "clinicaltrials2026"

# Assicura che le cartelle esistano sempre
for directory in [
    RAW_DIR, MONGO_OUT_DIR, NEO4J_OUT_DIR,
    SCHEMA_DIR, CRUD_DIR, INDEXES_DIR, EXPLAIN_DIR, QUERIES_DIR, SAMPLE_DIR
]:
    directory.mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    print(f"Configurazione OK! Cartella radice rilevata: {BASE_DIR}")