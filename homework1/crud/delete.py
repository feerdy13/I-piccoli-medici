"""Operazioni CRUD di cancellazione (Delete — OP6).

Implementa la cancellazione selettiva nel rispetto delle scelte del modello:
  - delete_study(db, nct_id): rimuove lo studio da studies conservando sempre le
    anagrafiche condivise in centers e sponsors, anche se rimangono senza studi associati.
    La cancellazione ripetuta restituisce deleted_count=0 e action='not_found';
  - delete_center(db, center_id) e delete_sponsor(db, sponsor_id): consentono la rimozione
    di un'anagrafica solo se nessun documento in studies la referenzia; in caso contrario
    bloccano l'operazione sollevando ReferentialIntegrityError.

Come si lancia, dalla radice del progetto:
  python crud/delete.py --demo
  python crud/delete.py --db clinical_trials_crud_test --nct NCT99991099
"""
import argparse
import json
import sys

from pymongo.errors import PyMongoError

try:
    from crud import common
    from crud.create import create_study
except ImportError:
    import common
    from create import create_study


class ReferentialIntegrityError(ValueError):
    """Sollevata quando si tenta di eliminare un'anagrafica ancora referenziata da studi."""


def delete_study(db, nct_id):
    """Rimuove uno studio tramite _id (NCT), lasciando intatte le anagrafiche condivise."""
    if not isinstance(nct_id, str) or not nct_id.strip():
        raise ValueError("Codice NCT non valido")
    nct_id = nct_id.strip()

    existing = db.studies.find_one(
        {"_id": nct_id},
        {
            "sponsorIds": 1,
            f"{common.LOCATIONS}.centerId": 1,
        },
    )
    linked_sponsors = existing.get("sponsorIds", []) if existing else []
    linked_centers = (
        [
            loc["centerId"]
            for loc in existing.get("protocolSection", {})
            .get("contactsLocationsModule", {})
            .get("locations", [])
            if "centerId" in loc
        ]
        if existing
        else []
    )

    result = db.studies.delete_one({"_id": nct_id})
    return {
        "operation": "delete_study",
        "nctId": nct_id,
        "action": "deleted" if result.deleted_count > 0 else "not_found",
        "deleted_count": result.deleted_count,
        "preserved_sponsor_ids": linked_sponsors,
        "preserved_center_ids": linked_centers,
    }


def delete_center(db, center_id):
    """Elimina un centro da centers solo se nessuno studio in studies lo referenzia."""
    if not isinstance(center_id, str) or not center_id.strip():
        raise ValueError("center_id non valido")
    center_id = center_id.strip()

    ref_count = db.studies.count_documents({f"{common.LOCATIONS}.centerId": center_id})
    if ref_count > 0:
        raise ReferentialIntegrityError(
            f"Impossibile eliminare il centro '{center_id}': ancora referenziato da {ref_count} studi."
        )

    result = db.centers.delete_one({"_id": center_id})
    return {
        "operation": "delete_center",
        "centerId": center_id,
        "action": "deleted" if result.deleted_count > 0 else "not_found",
        "deleted_count": result.deleted_count,
    }


def delete_sponsor(db, sponsor_id):
    """Elimina uno sponsor da sponsors solo se nessuno studio in studies lo referenzia."""
    if not isinstance(sponsor_id, str) or not sponsor_id.strip():
        raise ValueError("sponsor_id non valido")
    sponsor_id = sponsor_id.strip()

    ref_count = db.studies.count_documents({"sponsorIds": sponsor_id})
    if ref_count > 0:
        raise ReferentialIntegrityError(
            f"Impossibile eliminare lo sponsor '{sponsor_id}': ancora referenziato da {ref_count} studi."
        )

    result = db.sponsors.delete_one({"_id": sponsor_id})
    return {
        "operation": "delete_sponsor",
        "sponsorId": sponsor_id,
        "action": "deleted" if result.deleted_count > 0 else "not_found",
        "deleted_count": result.deleted_count,
    }


def _demo_delete_fixture():
    """Studio sintetico isolato per provare cancellazione studio e blocco anagrafiche."""
    return {
        "protocolSection": {
            "identificationModule": {
                "nctId": "NCT99991099",
                "briefTitle": "Studio sintetico dimostrativo per OP6 Delete",
            },
            "statusModule": {
                "overallStatus": "WITHDRAWN",
                "studyFirstPostDateStruct": {
                    "date": {"$date": "2026-11-15T00:00:00Z"},
                    "type": "ACTUAL",
                    "datePrecision": "DAY",
                },
            },
            "designModule": {
                "studyType": "INTERVENTIONAL",
                "phases": ["NA"],
                "enrollmentInfo": {"count": 0, "type": "ACTUAL"},
            },
            "conditionsModule": {"conditions": ["Asthma"]},
            "sponsorCollaboratorsModule": {
                "leadSponsor": {
                    "name": "Delete Demo Sponsor",
                    "class": "OTHER",
                    "nameKey": "deletedemosponsor",
                }
            },
            "contactsLocationsModule": {
                "locations": [
                    {
                        "facility": "Delete Demo Center",
                        "city": "Roma",
                        "country": "Italy",
                        "status": "WITHDRAWN",
                    }
                ]
            },
        },
        "hasResults": False,
    }


def _run_demo(db):
    """Verifica delete_study (con conservazione anagrafiche), ripetizione e blocco delete anagrafiche."""
    if db.name == common.config.MONGO_DB_NAME:
        sys.exit("Errore: --demo non può essere eseguito sul database completo.")
    if not set(common.COLLECTIONS).issubset(set(db.list_collection_names())):
        common.reset_test_database(db)
    common.assert_validators_active(db)

    nct_id = "NCT99991099"
    sponsor_id = "deletedemosponsor"
    center_id = "deletedemocenter|roma|italy"

    # Pulizia preventiva di eventuali residui
    db.studies.delete_one({"_id": nct_id})
    db.sponsors.delete_one({"_id": sponsor_id})
    db.centers.delete_one({"_id": center_id})

    created = create_study(db, _demo_delete_fixture())

    # 1. Tentativo di eliminare anagrafiche ancora referenziate -> rifiutato
    try:
        delete_sponsor(db, sponsor_id)
        blocked_sponsor = {"status": "unexpected_delete"}
    except ReferentialIntegrityError as err:
        blocked_sponsor = {"status": "blocked", "message": str(err)}

    try:
        delete_center(db, center_id)
        blocked_center = {"status": "unexpected_delete"}
    except ReferentialIntegrityError as err:
        blocked_center = {"status": "blocked", "message": str(err)}

    # 2. Cancellazione dello studio -> anagrafiche conservate
    del_first = delete_study(db, nct_id)
    sponsor_preserved = db.sponsors.find_one({"_id": sponsor_id}) is not None
    center_preserved = db.centers.find_one({"_id": center_id}) is not None

    # 3. Cancellazione ripetuta dello stesso studio -> idempotente (deleted_count=0)
    del_repeat = delete_study(db, nct_id)

    # 4. Ora che non sono più referenziate, le anagrafiche di prova possono essere rimosse
    del_sponsor_unlinked = delete_sponsor(db, sponsor_id)
    del_center_unlinked = delete_center(db, center_id)

    return {
        "database": db.name,
        "setup_created": created,
        "delete_referenced_sponsor": blocked_sponsor,
        "delete_referenced_center": blocked_center,
        "delete_study_first": del_first,
        "registries_preserved_after_study_delete": {
            "sponsor_exists": sponsor_preserved,
            "center_exists": center_preserved,
        },
        "delete_study_repeat": del_repeat,
        "delete_unreferenced_sponsor": del_sponsor_unlinked,
        "delete_unreferenced_center": del_center_unlinked,
    }


def main():
    parser = argparse.ArgumentParser(description="OP6 Delete: cancellazione selettiva in MongoDB.")
    parser.add_argument(
        "--db",
        default=common.DEFAULT_CRUD_DB,
        help=f"database di destinazione (predefinito: {common.DEFAULT_CRUD_DB})",
    )
    parser.add_argument("--nct", help="codice NCT dello studio da eliminare")
    parser.add_argument("--demo", action="store_true", help="esegue una verifica di OP6 Delete su un DB di test")
    args = parser.parse_args()

    if not args.demo and not args.nct:
        parser.error("Specifica --demo oppure --nct <CODICE_NCT>")

    client, db = common.get_database(args.db)
    try:
        if args.demo:
            output = _run_demo(db)
        else:
            if db.name == common.config.MONGO_DB_NAME:
                sys.exit("Sicurezza: per evitare cancellazioni accidentali sul DB completo, usa solo DB di test.")
            output = delete_study(db, args.nct)
        print(json.dumps(output, ensure_ascii=False, indent=2, default=str))
    finally:
        client.close()


if __name__ == "__main__":
    try:
        main()
    except (PyMongoError, ValueError, RuntimeError) as error:
        sys.exit(f"Errore in crud/delete.py: {error}")