"""Funzioni condivise dagli script CRUD.

Riutilizza configurazione, normalizzazione, validatori e controlli di import/02_clean.py
e import/03_load_mongo.py senza eseguire i loro programmi principali, e aggiunge:
  - connessione e verifica dei validatori su un database configurabile
    (predefinito: clinical_trials_crud_test, distinto dal database completo);
  - risoluzione/creazione di sponsor e centri con _id immutabile e fallback su
    nameKey / aliasKeys dopo eventuali correzioni anagrafiche di OP6;
  - preparazione di un documento di studies su copia dell'input (deepcopy), con
    copie sintetiche allineate alle anagrafiche e campi derivati aggiornati;
  - propagazione idempotente delle anagrafiche verso le copie in studies
    (sync_center_copies, sync_sponsor_copies) per il recupero dopo interruzioni;
  - controlli completi di coerenza: riferimenti, sponsorIds, centri duplicati,
    uguaglianza effettiva delle copie e coerenza di conditionSearchTerms.
"""
import copy
import importlib
import json
import sys
from pathlib import Path

from bson import json_util
from pymongo import MongoClient
from pymongo.errors import DuplicateKeyError

# La cartella import/ ha il nome di una parola riservata di Python: si aggiunge a sys.path
# una sola volta per importare config, 02_clean e 03_load_mongo senza eseguire main().
PROJECT_ROOT = Path(__file__).resolve().parent.parent
IMPORT_DIR = PROJECT_ROOT / "import"
if str(IMPORT_DIR) not in sys.path:
    sys.path.insert(0, str(IMPORT_DIR))

import config

_clean_mod = importlib.import_module("02_clean")
_load_mod = importlib.import_module("03_load_mongo")

# Costanti e funzioni riusate direttamente dai moduli di acquisizione/caricamento
name_key = _clean_mod.name_key

COLLECTIONS = _load_mod.COLLECTIONS
NOT_REPORTED = _load_mod.NOT_REPORTED
UNKNOWN = _load_mod.UNKNOWN
CENTER_FIELDS = _load_mod.CENTER_FIELDS
COPY_FIELDS = _load_mod.COPY_FIELDS
LOCATIONS = _load_mod.LOCATIONS

normalize = _load_mod.normalize
sponsor_key = _load_mod.sponsor_key
center_key = _load_mod.center_key
organizations = _load_mod.organizations
locations = _load_mod.locations
search_terms = _load_mod.search_terms
load_validators = _load_mod.load_validators
create_collections = _load_mod.create_collections
count_matches = _load_mod.count_matches
final_checks = _load_mod.final_checks

DEFAULT_CRUD_DB = "clinical_trials_crud_test"
LEAD_SPONSOR_PATH = "protocolSection.sponsorCollaboratorsModule.leadSponsor"
COLLABORATORS_PATH = "protocolSection.sponsorCollaboratorsModule.collaborators"


# ======================= Connessione e validatori =======================

def get_database(db_name=DEFAULT_CRUD_DB, uri=None):
    """Apre una connessione verificata a MongoDB e restituisce (client, db)."""
    client = MongoClient(uri or config.MONGO_URI, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")
    return client, client[db_name]


def assert_validators_active(db):
    """Verifica che i tre validatori $jsonSchema siano attivi in modalità strict/error."""
    for name in COLLECTIONS:
        infos = list(db.list_collections(filter={"name": name}))
        if not infos:
            raise RuntimeError(f"Collezione mancante: {db.name}.{name}")
        options = infos[0].get("options", {})
        if (
            options.get("validationLevel") != "strict"
            or options.get("validationAction") != "error"
            or "$jsonSchema" not in options.get("validator", {})
        ):
            raise RuntimeError(
                f"Validatore $jsonSchema (strict, error) non attivo su {db.name}.{name}"
            )


def reset_test_database(db):
    """Ricrea da zero le tre collezioni con i validatori attivi (solo database di test)."""
    if db.name == config.MONGO_DB_NAME:
        raise RuntimeError(
            f"Operazione bloccata: reset_test_database non può essere eseguito su {db.name}."
        )
    validators = load_validators()
    create_collections(db, validators)


# ======================= Conversione date e copie =======================

def convert_extended_dates(value):
    """Converte ricorsivamente eventuali oggetti {"$date": ...} in datetime BSON."""
    if isinstance(value, dict):
        if len(value) == 1 and "$date" in value:
            return json_util.loads(json.dumps(value))
        return {k: convert_extended_dates(v) for k, v in value.items()}
    if isinstance(value, list):
        return [convert_extended_dates(item) for item in value]
    return value


def clean_optional_str(value):
    """Restituisce la stringa ripulita oppure None se vuota o assente."""
    if isinstance(value, str):
        stripped = value.strip()
        return stripped if stripped else None
    return None


def sponsor_copy_from_doc(sponsor_doc):
    """Costruisce la copia sintetica di uno sponsor a partire dall'anagrafica reale."""
    return {
        "sponsorId": sponsor_doc["_id"],
        "name": sponsor_doc["name"],
        "class": sponsor_doc["class"],
    }


def center_copy_from_doc(center_doc, status):
    """Costruisce la copia sintetica di un centro a partire dall'anagrafica reale."""
    copy_doc = {"centerId": center_doc["_id"]}
    for field in COPY_FIELDS:
        if field in center_doc:
            copy_doc[field] = center_doc[field]
    copy_doc["status"] = status
    return copy_doc


# ======================= Risoluzione anagrafiche (OP1) =======================

def find_sponsor(db, candidate_key):
    """Cerca uno sponsor per _id immutabile, poi per nameKey o aliasKeys."""
    doc = db.sponsors.find_one({"_id": candidate_key})
    if doc is not None:
        return doc
    return db.sponsors.find_one(
        {"$or": [{"nameKey": candidate_key}, {"aliasKeys": candidate_key}]}
    )


def resolve_or_create_sponsor(db, organization, nct_id):
    """Restituisce (sponsor_doc, created) senza sovrascrivere anagrafiche esistenti."""
    candidate_key = sponsor_key(organization, nct_id)
    existing = find_sponsor(db, candidate_key)
    if existing is not None:
        return existing, False

    sponsor_name = clean_optional_str(organization.get("name"))
    if not sponsor_name:
        raise ValueError(f"{nct_id}: sponsor o collaboratore senza nome")
    sponsor_class = organization.get("class") or UNKNOWN

    new_doc = {
        "_id": candidate_key,
        "name": sponsor_name,
        "class": sponsor_class,
        "nameKey": candidate_key,
    }
    try:
        db.sponsors.insert_one(new_doc)
        return new_doc, True
    except DuplicateKeyError:
        existing = db.sponsors.find_one({"_id": candidate_key})
        if existing is None:
            raise
        return existing, False


def find_center(db, candidate_key):
    """Cerca un centro per _id immutabile, poi in aliasKeys."""
    doc = db.centers.find_one({"_id": candidate_key})
    if doc is not None:
        return doc
    return db.centers.find_one({"aliasKeys": candidate_key})


def _valid_geojson_point(point):
    """Verifica che un oggetto GeoJSON Point rispetti i vincoli di centers.validator.json."""
    if not isinstance(point, dict) or point.get("type") != "Point":
        return None
    coords = point.get("coordinates")
    if not isinstance(coords, (list, tuple)) or len(coords) != 2:
        return None
    lon, lat = coords[0], coords[1]
    if (
        isinstance(lon, (int, float))
        and isinstance(lat, (int, float))
        and not isinstance(lon, bool)
        and not isinstance(lat, bool)
        and -180 <= lon <= 180
        and -90 <= lat <= 90
    ):
        return {"type": "Point", "coordinates": [lon, lat]}
    return None


def resolve_or_create_center(db, location, nct_id):
    """Restituisce (center_doc, created) senza sovrascrivere anagrafiche esistenti."""
    candidate_key = center_key(location, nct_id)
    existing = find_center(db, candidate_key)
    if existing is not None:
        return existing, False

    new_doc = {"_id": candidate_key}
    for field in CENTER_FIELDS:
        cleaned = clean_optional_str(location.get(field))
        if cleaned is not None:
            new_doc[field] = cleaned
    point = _valid_geojson_point(location.get("geoPoint"))
    if point is not None:
        new_doc["geoPoint"] = point

    try:
        db.centers.insert_one(new_doc)
        return new_doc, True
    except DuplicateKeyError:
        existing = db.centers.find_one({"_id": candidate_key})
        if existing is None:
            raise
        return existing, False


def prepare_study_document(raw_study, db):
    """Trasforma uno studio pulito in documento per studies risolvendo le anagrafiche.

    Lavora sempre su una deepcopy dell'input per non alterare il dizionario del chiamante.
    Restituisce (study_doc, created_sponsor_ids, created_center_ids).
    """
    study = convert_extended_dates(copy.deepcopy(raw_study))
    protocol = study.get("protocolSection")
    if not isinstance(protocol, dict):
        raise ValueError("Documento studio privo di protocolSection")

    nct_id = study.get("_id") or protocol.get("identificationModule", {}).get("nctId")
    if not isinstance(nct_id, str) or not nct_id.strip():
        raise ValueError("Studio privo di codice NCT (_id / identificationModule.nctId)")
    nct_id = nct_id.strip()

    # 1. Risoluzione o creazione sponsor (leadSponsor + collaborators)
    created_sponsors = []
    sponsor_ids = []
    orgs = organizations(protocol, nct_id)
    resolved_orgs = []
    for org in orgs:
        sponsor_doc, created = resolve_or_create_sponsor(db, org, nct_id)
        if created:
            created_sponsors.append(sponsor_doc["_id"])
        sponsor_ids.append(sponsor_doc["_id"])
        resolved_orgs.append(sponsor_doc)

    sponsor_mod = protocol["sponsorCollaboratorsModule"]
    sponsor_mod["leadSponsor"] = sponsor_copy_from_doc(resolved_orgs[0])
    if "collaborators" in sponsor_mod:
        sponsor_mod["collaborators"] = [
            sponsor_copy_from_doc(doc) for doc in resolved_orgs[1:]
        ]

    # 2. Risoluzione o creazione centri con deduplicazione per centerId nello studio
    created_centers = []
    contacts_mod = protocol.setdefault("contactsLocationsModule", {})
    participations = {}
    for loc in contacts_mod.get("locations", []):
        center_doc, created = resolve_or_create_center(db, loc, nct_id)
        if created:
            created_centers.append(center_doc["_id"])
        cid = center_doc["_id"]
        status = clean_optional_str(loc.get("status")) or NOT_REPORTED
        if cid not in participations:
            participations[cid] = center_copy_from_doc(center_doc, status)
        elif participations[cid]["status"] == NOT_REPORTED and status != NOT_REPORTED:
            participations[cid]["status"] = status
    contacts_mod["locations"] = list(participations.values())

    # 3. Campi derivati deduplicati
    unique_sponsor_ids = list(dict.fromkeys(sponsor_ids))
    terms = search_terms(study)

    # Evita duplicati di chiavi top-level se raw_study conteneva già i campi derivati
    study.pop("_id", None)
    study.pop("sponsorIds", None)
    study.pop("conditionSearchTerms", None)

    study_doc = {
        "_id": nct_id,
        "sponsorIds": unique_sponsor_ids,
        "conditionSearchTerms": terms,
        **study,
    }
    return study_doc, created_sponsors, created_centers


# ======================= Propagazione idempotente (OP6) =======================

def sync_center_copies(db, center_id):
    """Riallinea in modo idempotente le copie di un centro in tutti gli studi che lo citano.

    L'anagrafica in centers è la fonte di verità. Può essere rieseguita più volte
    dopo un'interruzione per ripristinare la piena coerenza senza duplicati.
    """
    center = db.centers.find_one({"_id": center_id})
    if center is None:
        raise KeyError(f"Centro non trovato in centers: {center_id}")

    set_ops = {}
    unset_ops = {}
    for field in COPY_FIELDS:
        target_field = f"{LOCATIONS}.$[loc].{field}"
        if field in center:
            set_ops[target_field] = center[field]
        else:
            unset_ops[target_field] = ""

    update_doc = {}
    if set_ops:
        update_doc["$set"] = set_ops
    if unset_ops:
        update_doc["$unset"] = unset_ops

    result = db.studies.update_many(
        {f"{LOCATIONS}.centerId": center_id},
        update_doc,
        array_filters=[{"loc.centerId": center_id}],
    )
    return {
        "centerId": center_id,
        "matched_count": result.matched_count,
        "modified_count": result.modified_count,
    }


def sync_sponsor_copies(db, sponsor_id):
    """Riallinea in modo idempotente le copie di uno sponsor in leadSponsor e collaborators.

    L'anagrafica in sponsors è la fonte di verità. Può essere rieseguita più volte
    dopo un'interruzione per ripristinare la piena coerenza.
    """
    sponsor = db.sponsors.find_one({"_id": sponsor_id})
    if sponsor is None:
        raise KeyError(f"Sponsor non trovato in sponsors: {sponsor_id}")

    lead_res = db.studies.update_many(
        {f"{LEAD_SPONSOR_PATH}.sponsorId": sponsor_id},
        {
            "$set": {
                f"{LEAD_SPONSOR_PATH}.name": sponsor["name"],
                f"{LEAD_SPONSOR_PATH}.class": sponsor["class"],
            }
        },
    )
    collab_res = db.studies.update_many(
        {f"{COLLABORATORS_PATH}.sponsorId": sponsor_id},
        {
            "$set": {
                f"{COLLABORATORS_PATH}.$[col].name": sponsor["name"],
                f"{COLLABORATORS_PATH}.$[col].class": sponsor["class"],
            }
        },
        array_filters=[{"col.sponsorId": sponsor_id}],
    )
    return {
        "sponsorId": sponsor_id,
        "lead_matched_count": lead_res.matched_count,
        "lead_modified_count": lead_res.modified_count,
        "collaborators_matched_count": collab_res.matched_count,
        "collaborators_modified_count": collab_res.modified_count,
    }


def recompute_sponsor_ids(study_doc):
    """Calcola l'elenco deduplicato sponsorIds da leadSponsor e collaborators dello studio."""
    module = study_doc["protocolSection"]["sponsorCollaboratorsModule"]
    ids = [module["leadSponsor"]["sponsorId"]]
    ids.extend(c["sponsorId"] for c in module.get("collaborators", []))
    return list(dict.fromkeys(ids))


# ======================= Controlli completi di coerenza =======================

def check_copy_alignment(db):
    """Verifica che tutte le copie sintetiche in studies coincidano con le anagrafiche."""
    center_mismatch = count_matches(
        db.studies,
        [
            {"$unwind": f"${LOCATIONS}"},
            {
                "$lookup": {
                    "from": "centers",
                    "localField": f"{LOCATIONS}.centerId",
                    "foreignField": "_id",
                    "as": "anagrafica",
                }
            },
            {"$unwind": "$anagrafica"},
            {
                "$match": {
                    "$expr": {
                        "$or": [
                            {
                                "$ne": [
                                    {"$ifNull": [f"${LOCATIONS}.{field}", None]},
                                    {"$ifNull": [f"$anagrafica.{field}", None]},
                                ]
                            }
                            for field in COPY_FIELDS
                        ]
                    }
                }
            },
        ],
    )

    lead_mismatch = count_matches(
        db.studies,
        [
            {
                "$lookup": {
                    "from": "sponsors",
                    "localField": f"{LEAD_SPONSOR_PATH}.sponsorId",
                    "foreignField": "_id",
                    "as": "anagrafica",
                }
            },
            {"$unwind": "$anagrafica"},
            {
                "$match": {
                    "$expr": {
                        "$or": [
                            {"$ne": [f"${LEAD_SPONSOR_PATH}.name", "$anagrafica.name"]},
                            {"$ne": [f"${LEAD_SPONSOR_PATH}.class", "$anagrafica.class"]},
                        ]
                    }
                }
            },
        ],
    )

    collab_mismatch = count_matches(
        db.studies,
        [
            {"$unwind": f"${COLLABORATORS_PATH}"},
            {
                "$lookup": {
                    "from": "sponsors",
                    "localField": f"{COLLABORATORS_PATH}.sponsorId",
                    "foreignField": "_id",
                    "as": "anagrafica",
                }
            },
            {"$unwind": "$anagrafica"},
            {
                "$match": {
                    "$expr": {
                        "$or": [
                            {"$ne": [f"${COLLABORATORS_PATH}.name", "$anagrafica.name"]},
                            {"$ne": [f"${COLLABORATORS_PATH}.class", "$anagrafica.class"]},
                        ]
                    }
                }
            },
        ],
    )

    return {
        "copie di centri disallineate dall'anagrafica": center_mismatch,
        "copie di sponsor principale disallineate dall'anagrafica": lead_mismatch,
        "copie di collaboratori disallineate dall'anagrafica": collab_mismatch,
    }


def count_mismatched_search_terms(db):
    """Conta gli studi in cui conditionSearchTerms diverge dai campi sorgente."""
    projection = {
        "conditionSearchTerms": 1,
        "protocolSection.conditionsModule.conditions": 1,
        "derivedSection.conditionBrowseModule.meshes": 1,
        "derivedSection.conditionBrowseModule.ancestors": 1,
    }
    mismatches = 0
    for doc in db.studies.find({}, projection):
        if doc.get("conditionSearchTerms") != search_terms(doc):
            mismatches += 1
    return mismatches


def check_consistency(db, include_search_terms=True):
    """Esegue tutti i controlli di integrità e coerenza (tutti devono valere 0)."""
    checks = final_checks(db)
    checks.update(check_copy_alignment(db))
    if include_search_terms:
        checks["studi con conditionSearchTerms disallineato"] = count_mismatched_search_terms(db)
    return checks


if __name__ == "__main__":
    client, db = get_database()
    try:
        validators = load_validators()
        print(f"crud/common.py OK - connessione attiva (DB predefinito: {db.name})")
        print(f"Validatori caricati: {', '.join(sorted(validators))}")
        print(f"Esempio name_key('Incyte Corporation'): {name_key('Incyte Corporation')}")
    finally:
        client.close()