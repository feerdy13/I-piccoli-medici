"""Operazione CRUD di inserimento (Create - OP1).

Inserisce uno o più studi nuovi nella collezione studies, creando solo le anagrafiche
mancanti in sponsors e centers secondo le regole di crud/common.py e rispettando i
validatori $jsonSchema (strict, error).

Regole applicate:
  - un codice NCT già presente viene rifiutato esplicitamente con DuplicateKeyError,
    senza trasformare l'inserimento in una sostituzione;
  - in caso di errore di validazione (codice 121) o altro errore di scrittura su studies,
    le eventuali anagrafiche appena create in questa chiamata e non usate da altri studi
    vengono rimosse per lasciare il database pulito;
  - il database predefinito è clinical_trials_crud_test (mai clinical_trials_db per errore).

Come si lancia, dalla radice del progetto:
  python crud/create.py --demo
  python crud/create.py --file percorso/studio.json --db clinical_trials_crud_test
"""
import argparse
import json
import sys
from pathlib import Path

from pymongo.errors import DuplicateKeyError, PyMongoError, WriteError

try:
    from crud import common
except ImportError:
    import common


def extract_nct_id(raw_study):
    """Estrae il codice NCT dallo studio grezzo o pulito."""
    nct_id = raw_study.get("_id") or raw_study.get("protocolSection", {}).get(
        "identificationModule", {}
    ).get("nctId")
    if not isinstance(nct_id, str) or not nct_id.strip():
        raise ValueError("Studio privo di codice NCT (_id o identificationModule.nctId)")
    return nct_id.strip()


def rollback_unused_registries(db, created_sponsors, created_centers):
    """Rimuove le anagrafiche create in una scrittura fallita se nessun altro studio le cita."""
    for sponsor_id in created_sponsors:
        if db.studies.find_one({"sponsorIds": sponsor_id}, {"_id": 1}) is None:
            db.sponsors.delete_one({"_id": sponsor_id})
    for center_id in created_centers:
        if db.studies.find_one({f"{common.LOCATIONS}.centerId": center_id}, {"_id": 1}) is None:
            db.centers.delete_one({"_id": center_id})


def create_study(db, raw_study):
    """Inserisce un nuovo studio in studies dopo aver risolto o creato le anagrafiche.

    Solleva DuplicateKeyError se lo studio esiste già e WriteError (code=121) se viola
    il validatore $jsonSchema. Non modifica mai il dizionario raw_study del chiamante.
    """
    nct_id = extract_nct_id(raw_study)

    # Rifiuto anticipato prima di creare eventuali nuovi sponsor o centri
    if db.studies.find_one({"_id": nct_id}, {"_id": 1}) is not None:
        raise DuplicateKeyError(
            f"Studio già presente in {db.name}.studies: {nct_id} (usare upsert.py per riallineare)",
            code=11000,
        )

    study_doc, created_sponsors, created_centers = common.prepare_study_document(raw_study, db)

    try:
        result = db.studies.insert_one(study_doc)
    except (DuplicateKeyError, WriteError):
        rollback_unused_registries(db, created_sponsors, created_centers)
        raise

    return {
        "operation": "create_study",
        "nctId": nct_id,
        "status": "inserted",
        "inserted_id": result.inserted_id,
        "created_sponsors": created_sponsors,
        "created_centers": created_centers,
        "sponsorIds": study_doc["sponsorIds"],
        "conditionSearchTerms_count": len(study_doc["conditionSearchTerms"]),
        "locations_count": len(
            study_doc["protocolSection"]["contactsLocationsModule"]["locations"]
        ),
    }


def create_studies_batch(db, raw_studies):
    """Inserisce una sequenza di studi (sessione mensile OP1), raccogliendo esiti e rifiuti."""
    inserted = []
    duplicates = []
    validation_errors = []

    for raw_study in raw_studies:
        nct_id = None
        try:
            nct_id = extract_nct_id(raw_study)
            inserted.append(create_study(db, raw_study))
        except DuplicateKeyError as err:
            duplicates.append({"nctId": nct_id, "code": err.code, "message": str(err)})
        except (WriteError, ValueError) as err:
            validation_errors.append(
                {
                    "nctId": nct_id,
                    "code": getattr(err, "code", None),
                    "message": str(err),
                }
            )

    return {
        "operation": "create_studies_batch",
        "total": len(raw_studies),
        "inserted_count": len(inserted),
        "duplicate_count": len(duplicates),
        "error_count": len(validation_errors),
        "inserted": inserted,
        "duplicates": duplicates,
        "errors": validation_errors,
    }


def _demo_study(nct_id="NCT99991001"):
    """Studio sintetico conforme al formato di 02_clean.py per verifica rapida."""
    return {
        "protocolSection": {
            "identificationModule": {
                "nctId": nct_id,
                "briefTitle": "Studio sintetico dimostrativo per OP1 Create",
            },
            "statusModule": {
                "overallStatus": "RECRUITING",
                "studyFirstPostDateStruct": {
                    "date": {"$date": "2026-11-10T00:00:00Z"},
                    "type": "ACTUAL",
                    "datePrecision": "DAY",
                },
            },
            "designModule": {
                "studyType": "INTERVENTIONAL",
                "phases": ["PHASE2"],
                "enrollmentInfo": {"count": 80, "type": "ESTIMATED"},
            },
            "conditionsModule": {"conditions": ["Vitiligo"]},
            "sponsorCollaboratorsModule": {
                "leadSponsor": {
                    "name": "Demo Biotech Corporation",
                    "class": "INDUSTRY",
                    "nameKey": "demobiotech",
                }
            },
            "contactsLocationsModule": {
                "locations": [
                    {
                        "facility": "Demo Clinical Hospital",
                        "city": "Milano",
                        "state": "Lombardia",
                        "zip": "20122",
                        "country": "Italy",
                        "status": "RECRUITING",
                        "geoPoint": {"type": "Point", "coordinates": [9.19, 45.4642]},
                    }
                ]
            },
        },
        "derivedSection": {
            "conditionBrowseModule": {
                "meshes": [{"id": "D014820", "term": "Vitiligo"}],
                "ancestors": [{"id": "D017496", "term": "Hypopigmentation"}],
            }
        },
        "hasResults": False,
    }


def _load_studies_file(path):
    """Legge un file JSON (singolo oggetto o lista) oppure JSON Lines (.jsonl)."""
    file_path = Path(path)
    if file_path.suffix.lower() == ".jsonl":
        with open(file_path, encoding="utf-8") as f:
            return [json.loads(line) for line in f if line.strip()]
    data = json.loads(file_path.read_text(encoding="utf-8"))
    return data if isinstance(data, list) else [data]


def main():
    parser = argparse.ArgumentParser(description="OP1 Create: inserisce nuovi studi in MongoDB.")
    parser.add_argument(
        "--db",
        default=common.DEFAULT_CRUD_DB,
        help=f"database di destinazione (predefinito: {common.DEFAULT_CRUD_DB})",
    )
    parser.add_argument(
        "--file",
        help="file JSON o JSONL contenente uno o più studi puliti da inserire",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="esegue una prova rapida (create + verifica rifiuto duplicato) su un DB di test",
    )
    args = parser.parse_args()

    if not args.file and not args.demo:
        parser.error("Specifica --file <percorso> oppure --demo")

    client, db = common.get_database(args.db)
    try:
        if args.demo:
            if db.name == common.config.MONGO_DB_NAME:
                sys.exit("Errore: --demo non può essere eseguito sul database completo.")
            if not set(common.COLLECTIONS).issubset(set(db.list_collection_names())):
                common.reset_test_database(db)
            common.assert_validators_active(db)

            study = _demo_study("NCT99991001")
            db.studies.delete_one({"_id": "NCT99991001"})
            first = create_study(db, study)
            try:
                create_study(db, study)
                second = {"status": "unexpected_insert"}
            except DuplicateKeyError as err:
                second = {"status": "rejected_duplicate", "code": err.code, "message": str(err)}
            output = {"create": first, "duplicate_check": second}
            print(json.dumps(output, ensure_ascii=False, indent=2, default=str))
            return

        common.assert_validators_active(db)
        raw_studies = _load_studies_file(args.file)
        if len(raw_studies) == 1:
            output = create_study(db, raw_studies[0])
        else:
            output = create_studies_batch(db, raw_studies)
        print(json.dumps(output, ensure_ascii=False, indent=2, default=str))
    finally:
        client.close()


if __name__ == "__main__":
    try:
        main()
    except (PyMongoError, ValueError, RuntimeError, OSError) as error:
        sys.exit(f"Errore in crud/create.py: {error}")