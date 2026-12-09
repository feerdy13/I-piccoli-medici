"""Operazione CRUD di riallineamento (Upsert - OP1).

Allinea uno studio in MongoDB rispetto a una rettifica verificata della fonte
ClinicalTrials.gov usando effettivamente replace_one(..., upsert=True):
  - se lo studio non esiste, viene inserito (upserted_id = codice NCT);
  - se lo studio esiste, viene sostituito conservando esattamente il codice NCT come _id.

Regole esplicite su anagrafiche, campi locali e studi cancellati:
  - le anagrafiche condivise già presenti in sponsors e centers vengono riutilizzate
    senza essere sovrascritte (con fallback su nameKey / aliasKeys dopo correzioni OP6);
    vengono create solo quelle mancanti;
  - i campi locali derivati (sponsorIds, conditionSearchTerms e stati NOT_REPORTED)
    vengono sempre rigenerati coerentemente dalla rettifica verificata;
  - il riallineamento viene bloccato se il revisore segnala che la rettifica non è verificata
    (verified_rectification=False) o, per uno studio rimosso in OP6, che il motivo della
    cancellazione non è risolto (deletion_reason_resolved=False); se non indicato,
    entrambe le verifiche si considerano già fatte.

Come si lancia, dalla radice del progetto:
  python crud/upsert.py --demo
  python crud/upsert.py --file percorso/rettifica.json --db clinical_trials_crud_test
"""
import argparse
import json
import sys
from pathlib import Path

from pymongo.errors import PyMongoError, WriteError

try:
    from crud import common
    from crud.create import extract_nct_id, rollback_unused_registries
except ImportError:
    import common
    from create import extract_nct_id, rollback_unused_registries


def upsert_study(
    db,
    raw_study,
    *,
    verified_rectification=True,
    deletion_reason_resolved=True,
):
    """Inserisce o sostituisce uno studio tramite replace_one(..., upsert=True).

    Restituisce matched_count, modified_count, upserted_id e l'azione effettiva
    ('inserted', 'updated' oppure 'unchanged' in caso di riesecuzione identica).
    """
    if not verified_rectification:
        raise ValueError(
            "Riallineamento bloccato: la rettifica ufficiale deve essere verificata dal revisore."
        )
    if not deletion_reason_resolved:
        raise ValueError(
            "Reinserimento bloccato: verificare prima che il motivo della cancellazione sia risolto."
        )

    nct_id = extract_nct_id(raw_study)
    study_doc, created_sponsors, created_centers = common.prepare_study_document(raw_study, db)

    if study_doc["_id"] != nct_id:
        rollback_unused_registries(db, created_sponsors, created_centers)
        raise ValueError(f"Incoerenza sul codice NCT: atteso {nct_id}, ottenuto {study_doc['_id']}")

    try:
        result = db.studies.replace_one({"_id": nct_id}, study_doc, upsert=True)
    except WriteError:
        rollback_unused_registries(db, created_sponsors, created_centers)
        raise

    if result.upserted_id is not None:
        action = "inserted"
    elif result.modified_count > 0:
        action = "updated"
    else:
        action = "unchanged"

    return {
        "operation": "upsert_study",
        "nctId": nct_id,
        "action": action,
        "matched_count": result.matched_count,
        "modified_count": result.modified_count,
        "upserted_id": result.upserted_id,
        "created_sponsors": created_sponsors,
        "created_centers": created_centers,
        "sponsorIds": study_doc["sponsorIds"],
        "conditionSearchTerms_count": len(study_doc["conditionSearchTerms"]),
    }


def _demo_study(nct_id="NCT99991002", title="Studio sintetico OP1 Upsert (v1)", count=60):
    """Studio sintetico conforme al formato di 02_clean.py per verifica rapida di upsert."""
    return {
        "protocolSection": {
            "identificationModule": {
                "nctId": nct_id,
                "briefTitle": title,
            },
            "statusModule": {
                "overallStatus": "RECRUITING",
                "studyFirstPostDateStruct": {
                    "date": {"$date": "2026-11-12T00:00:00Z"},
                    "type": "ACTUAL",
                    "datePrecision": "DAY",
                },
            },
            "designModule": {
                "studyType": "INTERVENTIONAL",
                "phases": ["PHASE2"],
                "enrollmentInfo": {"count": count, "type": "ESTIMATED"},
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


def main():
    parser = argparse.ArgumentParser(description="OP1 Upsert: inserisce o riallinea uno studio.")
    parser.add_argument(
        "--db",
        default=common.DEFAULT_CRUD_DB,
        help=f"database di destinazione (predefinito: {common.DEFAULT_CRUD_DB})",
    )
    parser.add_argument(
        "--file",
        help="file JSON contenente lo studio rettificato da riallineare",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="dimostra upsert su studio assente, rettifica su studio presente e riesecuzione identica",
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

            nct_id = "NCT99991002"
            db.studies.delete_one({"_id": nct_id})

            # 1. Assente -> inserimento (upserted_id = NCT99991002)
            v1 = _demo_study(nct_id, "Studio sintetico OP1 Upsert (v1)", count=60)
            res_insert = upsert_study(db, v1)

            # 2. Presente con rettifica -> aggiornamento (matched=1, modified=1)
            v2 = _demo_study(nct_id, "Studio sintetico OP1 Upsert (rettificato v2)", count=110)
            res_update = upsert_study(db, v2)

            # 3. Riesecuzione identica -> idempotente (matched=1, modified=0)
            res_repeat = upsert_study(db, v2)

            output = {
                "upsert_absent": res_insert,
                "upsert_present_changed": res_update,
                "upsert_present_unchanged": res_repeat,
                "studies_with_nct": db.studies.count_documents({"_id": nct_id}),
            }
            print(json.dumps(output, ensure_ascii=False, indent=2, default=str))
            return

        common.assert_validators_active(db)
        raw_study = json.loads(Path(args.file).read_text(encoding="utf-8"))
        output = upsert_study(db, raw_study)
        print(json.dumps(output, ensure_ascii=False, indent=2, default=str))
    finally:
        client.close()


if __name__ == "__main__":
    try:
        main()
    except (PyMongoError, ValueError, RuntimeError, OSError) as error:
        sys.exit(f"Errore in crud/upsert.py: {error}")