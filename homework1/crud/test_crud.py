"""Suite di verifica completa per le operazioni CRUD.

Esegue 15 test end-to-end sul database dedicato clinical_trials_crud_test con i validatori
$jsonSchema (strict, error) attivi, coprendo tutte le operazioni OP1-OP6, le 13 prove
richieste dal piano di verifica (incluse interruzione controllata, recupero e riesecuzione
idempotente) e i controlli di coerenza prima/dopo su riferimenti, copie e campi derivati.

File prodotti:
  crud/crud_results.json   rapporto strutturato con dettagli, contatori e controlli
  crud/crud_results.txt    riepilogo leggibile dei casi superati

Eseguire dalla cartella homework1/:
  python crud/test_crud.py
"""
import argparse
import copy
import json
import sys
from datetime import datetime
from pathlib import Path

from pymongo.errors import DuplicateKeyError, PyMongoError, WriteError

try:
    from crud import common, create, delete, read, update, upsert
except ImportError:
    import common
    import create
    import delete
    import read
    import update
    import upsert

CRUD_DIR = Path(__file__).resolve().parent
DEFAULT_JSON_PATH = CRUD_DIR / "crud_results.json"
DEFAULT_TXT_PATH = CRUD_DIR / "crud_results.txt"


def now():
    """Data e ora attuali con il fuso orario."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def assert_all_zero(checks, label):
    """Solleva AssertionError se uno qualsiasi dei controlli di coerenza non vale 0."""
    nonzero = {k: v for k, v in checks.items() if v != 0}
    if nonzero:
        raise AssertionError(f"{label}: rilevate anomalie di coerenza {nonzero}")


def snapshot_production_counts(client):
    """Legge (senza modificare nulla) i conteggi di clinical_trials_db per verificarne l'integrità."""
    prod_db = client[common.config.MONGO_DB_NAME]
    existing = set(prod_db.list_collection_names())
    return {
        name: (prod_db[name].estimated_document_count() if name in existing else None)
        for name in common.COLLECTIONS
    }


def make_study(
    nct_id,
    *,
    title,
    status="RECRUITING",
    post_date="2026-11-10T00:00:00Z",
    phases=("PHASE2",),
    enrollment_count=100,
    conditions=("Vitiligo",),
    meshes=(("D014820", "Vitiligo"),),
    ancestors=(("D017496", "Hypopigmentation"),),
    lead_sponsor=None,
    collaborators=None,
    locations=None,
):
    """Costruisce uno studio sintetico conforme al formato di 02_clean.py e ai validatori."""
    lead = lead_sponsor or {
        "name": "Alpha Pharma Corporation",
        "class": "INDUSTRY",
        "nameKey": "alphapharma",
    }
    design = {"studyType": "INTERVENTIONAL"}
    if phases is not None:
        design["phases"] = list(phases)
    if enrollment_count is not None:
        design["enrollmentInfo"] = {"count": enrollment_count, "type": "ESTIMATED"}

    sponsor_mod = {"leadSponsor": copy.deepcopy(lead)}
    if collaborators is not None:
        sponsor_mod["collaborators"] = copy.deepcopy(collaborators)

    doc = {
        "protocolSection": {
            "identificationModule": {
                "nctId": nct_id,
                "briefTitle": title,
            },
            "statusModule": {
                "overallStatus": status,
                "studyFirstPostDateStruct": {
                    "date": {"$date": post_date},
                    "type": "ACTUAL",
                    "datePrecision": "DAY",
                },
            },
            "designModule": design,
            "conditionsModule": {"conditions": list(conditions)},
            "sponsorCollaboratorsModule": sponsor_mod,
            "contactsLocationsModule": {
                "locations": copy.deepcopy(locations) if locations is not None else []
            },
        },
        "derivedSection": {
            "conditionBrowseModule": {
                "meshes": [{"id": mid, "term": term} for mid, term in meshes],
                "ancestors": [{"id": aid, "term": term} for aid, term in ancestors],
            }
        },
        "hasResults": False,
    }
    return doc


# ======================= Fixture sintetiche condivise =======================

SPONSOR_ALPHA = {
    "name": "Alpha Pharma Corporation",
    "class": "INDUSTRY",
    "nameKey": "alphapharma",
}
SPONSOR_BETA = {
    "name": "Beta Research Foundation",
    "class": "OTHER",
    "nameKey": "betaresearchfoundation",
}
SPONSOR_GAMMA = {
    "name": "Gamma Biotech Ltd",
    "class": "INDUSTRY",
    "nameKey": "gammabiotech",
}

CENTER_MILANO = {
    "facility": "Policlinico Alpha",
    "city": "Milano",
    "state": "Lombardia",
    "zip": "20122",
    "country": "Italy",
    "geoPoint": {"type": "Point", "coordinates": [9.19, 45.4642]},
}
CENTER_ROMA = {
    "facility": "Ospedale Beta",
    "city": "Roma",
    "state": "Lazio",
    "zip": "00185",
    "country": "Italy",
    "geoPoint": {"type": "Point", "coordinates": [12.4964, 41.9028]},
}
CENTER_TORINO = {
    "facility": "Centro Clinico Gamma",
    "city": "Torino",
    "state": "Piemonte",
    "zip": "10121",
    "country": "Italy",
    "geoPoint": {"type": "Point", "coordinates": [7.6869, 45.0703]},
}


def loc_with_status(center_template, status=None):
    """Copia una sede aggiungendo opzionalmente lo stato di partecipazione."""
    entry = copy.deepcopy(center_template)
    if status is not None:
        entry["status"] = status
    return entry


# ======================= Esecuzione dei 15 casi di test =======================

def run_suite(db):
    """Esegue tutti i test in sequenza deterministica su un DB di test pulito."""
    common.reset_test_database(db)
    common.assert_validators_active(db)

    cases = []

    def record(name, op, expected, fn):
        entry = {
            "case": name,
            "op": op,
            "expected": expected,
        }
        try:
            details = fn()
            entry["passed"] = True
            entry["actual"] = "PASS"
            entry["details"] = details
        except Exception as exc:  # noqa: BLE001
            entry["passed"] = False
            entry["actual"] = "FAIL"
            entry["error"] = f"{type(exc).__name__}: {exc}"
        cases.append(entry)
        return entry

    # --- 1. Create: 3 studi condividendo centri e sponsor (incluso doppio ruolo) ---
    def test_create_base():
        # Studio 1: Alpha lead, Beta collaboratore; Milano RECRUITING, Roma senza stato (NOT_REPORTED)
        s1 = make_study(
            "NCT99992001",
            title="Studio sintetico 1 su vitiligine",
            status="RECRUITING",
            post_date="2026-11-10T00:00:00Z",
            phases=("PHASE2", "PHASE3"),
            enrollment_count=150,
            conditions=("Vitiligo",),
            lead_sponsor=SPONSOR_ALPHA,
            collaborators=[SPONSOR_BETA],
            locations=[
                loc_with_status(CENTER_MILANO, "RECRUITING"),
                loc_with_status(CENTER_ROMA, None),  # -> NOT_REPORTED
            ],
        )
        # Studio 2: Beta lead, Alpha collaboratore; Milano COMPLETED, Roma RECRUITING
        # (serve anche per verificare $elemMatch in OP4: ha Milano e RECRUITING su sedi diverse!)
        # Stessa data di s1 per testare il tie-break su _id ASC in OP2; enrollment assente!
        s2 = make_study(
            "NCT99992002",
            title="Studio sintetico 2 su vitiligine senza enrollment",
            status="RECRUITING",
            post_date="2026-11-10T00:00:00Z",
            phases=("PHASE2",),
            enrollment_count=None,
            conditions=("Vitiligo",),
            lead_sponsor=SPONSOR_BETA,
            collaborators=[SPONSOR_ALPHA],
            locations=[
                loc_with_status(CENTER_MILANO, "COMPLETED"),
                loc_with_status(CENTER_ROMA, "RECRUITING"),
            ],
        )
        # Studio 3: Alpha sia leadSponsor sia collaborator; data più recente, senza phases
        s3 = make_study(
            "NCT99992003",
            title="Studio sintetico 3 con sponsor in doppio ruolo",
            status="COMPLETED",
            post_date="2026-11-20T00:00:00Z",
            phases=None,
            enrollment_count=40,
            conditions=("Psoriasis",),
            meshes=(("D011565", "Psoriasis"),),
            ancestors=(("D012871", "Skin Diseases"),),
            lead_sponsor=SPONSOR_ALPHA,
            collaborators=[SPONSOR_ALPHA],
            locations=[loc_with_status(CENTER_MILANO, "COMPLETED")],
        )

        r1 = create.create_study(db, s1)
        r2 = create.create_study(db, s2)
        r3 = create.create_study(db, s3)

        assert r1["inserted_id"] == "NCT99992001"
        assert r2["inserted_id"] == "NCT99992002"
        assert r3["inserted_id"] == "NCT99992003"
        assert r3["sponsorIds"] == ["alphapharma"]
        assert db.sponsors.count_documents({}) == 2
        assert db.centers.count_documents({}) == 2
        assert db.studies.count_documents({}) == 3

        checks = common.check_consistency(db)
        assert_all_zero(checks, "create_base")
        return {"r1": r1, "r2": r2, "r3": r3, "consistency_after": checks}

    record(
        "create_studi_e_anagrafiche",
        "OP1",
        "3 studi, 2 sponsor e 2 centri creati con riferimenti validi e sponsorIds deduplicato",
        test_create_base,
    )

    # --- 2. Create ripetuta: duplicato NCT rifiutato esplicitamente ---
    def test_create_duplicate():
        dup = make_study("NCT99992001", title="Tentativo duplicato")
        try:
            create.create_study(db, dup)
        except DuplicateKeyError as err:
            assert err.code == 11000
            assert db.studies.count_documents({"_id": "NCT99992001"}) == 1
            return {"rejected": True, "code": err.code, "message": str(err)}
        raise AssertionError("DuplicateKeyError non sollevato per NCT già presente")

    record(
        "create_duplicato_rifiutato",
        "OP1",
        "DuplicateKeyError (code 11000) senza sovrascrivere lo studio esistente",
        test_create_duplicate,
    )

    # --- 3. Create non valido: errore 121 + rollback anagrafiche nuove inutilizzate ---
    def test_create_validation_rollback():
        before_sponsors = db.sponsors.count_documents({})
        before_centers = db.centers.count_documents({})
        bad_study = make_study(
            "NCT_NON_VALIDO",
            title="Studio con codice NCT invalido",
            lead_sponsor={"name": "Transient Invalid Sponsor", "class": "INDUSTRY"},
            locations=[
                {
                    "facility": "Transient Invalid Center",
                    "city": "Napoli",
                    "country": "Italy",
                    "status": "RECRUITING",
                }
            ],
        )
        try:
            create.create_study(db, bad_study)
        except WriteError as err:
            assert err.code == 121
            assert db.sponsors.count_documents({}) == before_sponsors
            assert db.centers.count_documents({}) == before_centers
            return {
                "rejected": True,
                "code": err.code,
                "sponsors_after": db.sponsors.count_documents({}),
                "centers_after": db.centers.count_documents({}),
            }
        raise AssertionError("WriteError (121) non sollevato per NCT non valido")

    record(
        "create_rifiuto_validazione_rollback",
        "OP1",
        "WriteError (code 121) e rimozione delle anagrafiche create nella scrittura fallita",
        test_create_validation_rollback,
    )

    # --- 4. Read OP2: antenato MeSH, soglia facoltativa, ordinamento e paginazione ---
    def test_read_op2():
        # Senza soglia: include anche NCT99992002 (privo di enrollmentInfo.count), ordinati per _id ASC a parità di data
        all_vit = read.read_op2_search_studies(
            db, "Hypopigmentation", status="RECRUITING", page=1, page_size=20
        )
        assert all_vit["total_matches"] == 2
        assert [r["nctId"] for r in all_vit["results"]] == ["NCT99992001", "NCT99992002"]
        assert all_vit["results"][1]["enrollmentCount"] is None

        # Con soglia: esclude chi non ha enrollmentInfo.count
        min_100 = read.read_op2_search_studies(
            db, "Hypopigmentation", status="RECRUITING", min_enrollment=100
        )
        assert min_100["total_matches"] == 1
        assert [r["nctId"] for r in min_100["results"]] == ["NCT99992001"]

        # Paginazione (page_size=1, page 1 e page 2)
        p1 = read.read_op2_search_studies(
            db, "Hypopigmentation", status="RECRUITING", page=1, page_size=1
        )
        p2 = read.read_op2_search_studies(
            db, "Hypopigmentation", status="RECRUITING", page=2, page_size=1
        )
        assert [r["nctId"] for r in p1["results"]] == ["NCT99992001"]
        assert [r["nctId"] for r in p2["results"]] == ["NCT99992002"]

        return {
            "without_threshold_ids": [r["nctId"] for r in all_vit["results"]],
            "with_min_100_ids": [r["nctId"] for r in min_100["results"]],
            "page_1_id": p1["results"][0]["nctId"],
            "page_2_id": p2["results"][0]["nctId"],
        }

    record(
        "read_op2_ricerca_paginata_e_soglia",
        "OP2",
        "Ricerca per antenato MeSH, inclusione studi senza count senza soglia, ordine data DESC/NCT ASC e paginazione",
        test_read_op2,
    )

    # --- 5. Read OP3: scheda completa con tutte le sedi e stati (incluso NOT_REPORTED) ---
    def test_read_op3():
        doc = read.read_op3_study_detail(db, "NCT99992001")
        assert doc is not None
        locs = doc["protocolSection"]["contactsLocationsModule"]["locations"]
        statuses = {loc["centerId"]: loc["status"] for loc in locs}
        assert statuses == {
            "policlinicoalpha|milano|italy": "RECRUITING",
            "ospedalebeta|roma|italy": "NOT_REPORTED",
        }
        return {"nctId": doc["_id"], "location_statuses": statuses}

    record(
        "read_op3_scheda_completa",
        "OP3",
        "Scheda completa con tutte le sedi inclusi stati non reclutanti e NOT_REPORTED",
        test_read_op3,
    )

    # --- 6. Read OP4: $elemMatch coerente sulla stessa sede + geoPoint da centers ---
    def test_read_op4():
        # NCT99992002 ha Milano=COMPLETED e Roma=RECRUITING -> NON deve comparire per Milano+RECRUITING!
        res = read.read_op4_centers_by_area(db, "Italy", "Milano", condition="Vitiligo")
        assert res["centers_count"] == 1
        center = res["centers"][0]
        assert center["centerId"] == "policlinicoalpha|milano|italy"
        assert center["geoPoint"] == {"type": "Point", "coordinates": [9.19, 45.4642]}
        assert [s["nctId"] for s in center["studies"]] == ["NCT99992001"]
        return {
            "centers_count": res["centers_count"],
            "centerId": center["centerId"],
            "geoPoint": center["geoPoint"],
            "matched_study_ids": [s["nctId"] for s in center["studies"]],
        }

    record(
        "read_op4_centri_zona_elemMatch",
        "OP4",
        "Solo centri di Milano esplicitamente RECRUITING con geoPoint dall'anagrafica (escluso falso positivo cross-sede)",
        test_read_op4,
    )

    # --- 7. Read OP5: sponsor nei due ruoli, conteggi distinti per stato e fase ---
    def test_read_op5():
        res = read.read_op5_sponsor_overview(db, "alphapharma")
        assert res is not None
        # Alpha compare in 3 studi distinti:
        #   NCT99992001 (LEAD, RECRUITING, PHASE2+PHASE3)
        #   NCT99992002 (COLLABORATOR, RECRUITING, PHASE2)
        #   NCT99992003 (LEAD+COLLABORATOR, COMPLETED, nessuna fase -> NOT_SPECIFIED)
        assert res["total_distinct_studies"] == 3
        assert res["counts_by_status"] == {"COMPLETED": 1, "RECRUITING": 2}
        assert res["counts_by_phase"] == {"NOT_SPECIFIED": 1, "PHASE2": 2, "PHASE3": 1}
        roles_by_nct = {s["nctId"]: s["roles"] for s in res["studies"]}
        assert roles_by_nct == {
            "NCT99992001": ["LEAD_SPONSOR"],
            "NCT99992002": ["COLLABORATOR"],
            "NCT99992003": ["LEAD_SPONSOR", "COLLABORATOR"],
        }
        return {
            "sponsorId": res["sponsor"]["_id"],
            "total_distinct_studies": res["total_distinct_studies"],
            "counts_by_status": res["counts_by_status"],
            "counts_by_phase": res["counts_by_phase"],
            "roles_by_nct": roles_by_nct,
        }

    record(
        "read_op5_sponsor_ruoli_e_conteggi",
        "OP5",
        "Conteggio distinto (3 studi) anche con doppio ruolo, conteggi per stato e fase (multifase + NOT_SPECIFIED)",
        test_read_op5,
    )

    # --- 8. Update array annidato: $set arrayFilters, $push anti-duplicato, $pull ---
    def test_update_nested_array():
        milano_id = "policlinicoalpha|milano|italy"
        # Cambia stato di Milano solo in NCT99992001 (in NCT99992002 deve restare COMPLETED)
        r_set = update.update_participation_status(db, "NCT99992001", milano_id, "SUSPENDED")
        assert r_set["matched_count"] == 1 and r_set["modified_count"] == 1

        s1_loc = next(
            l
            for l in db.studies.find_one({"_id": "NCT99992001"})["protocolSection"][
                "contactsLocationsModule"
            ]["locations"]
            if l["centerId"] == milano_id
        )
        s2_loc = next(
            l
            for l in db.studies.find_one({"_id": "NCT99992002"})["protocolSection"][
                "contactsLocationsModule"
            ]["locations"]
            if l["centerId"] == milano_id
        )
        assert s1_loc["status"] == "SUSPENDED"
        assert s2_loc["status"] == "COMPLETED"

        # $push di Torino in NCT99992001 + tentativo duplicato bloccato + $pull
        r_push = update.add_study_participation(
            db, "NCT99992001", CENTER_TORINO, status="RECRUITING"
        )
        assert r_push["action"] == "added" and r_push["created_center"] is True
        torino_id = r_push["centerId"]

        r_push_dup = update.add_study_participation(
            db, "NCT99992001", torino_id, status="RECRUITING"
        )
        assert r_push_dup["action"] == "already_present" and r_push_dup["modified_count"] == 0

        r_pull = update.remove_study_participation(db, "NCT99992001", torino_id)
        assert r_pull["action"] == "updated" and r_pull["modified_count"] == 1
        # L'anagrafica di Torino resta conservata in centers
        assert db.centers.find_one({"_id": torino_id}) is not None

        checks = common.check_consistency(db)
        assert_all_zero(checks, "update_nested_array")
        return {
            "set_arrayFilters": r_set,
            "s1_milano_status": s1_loc["status"],
            "s2_milano_status_unchanged": s2_loc["status"],
            "push_added": r_push,
            "push_duplicate_ignored": r_push_dup,
            "pull_removed": r_pull,
            "consistency_after": checks,
        }

    record(
        "update_array_annidato_locations",
        "OP6",
        "Solo la partecipazione mirata modificata con arrayFilters; $push anti-duplicato e $pull verificati",
        test_update_nested_array,
    )

    # --- 9. Correzione centro: propagazione su 3 studi, _id immutabile, aliasKeys per OP1 ---
    def test_update_center_propagation():
        milano_id = "policlinicoalpha|milano|italy"
        r_upd = update.update_center(
            db,
            milano_id,
            facility="Istituto Clinico Alpha",
            geo_point={"type": "Point", "coordinates": [9.195, 45.468]},
        )
        assert r_upd["propagated"] is True
        assert r_upd["sync"]["matched_count"] == 3
        assert r_upd["sync"]["modified_count"] == 3

        # Verifica che _id sia immutabile, aliasKeys contenga la nuova chiave e geoPoint non sia nelle copie
        center_doc = db.centers.find_one({"_id": milano_id})
        assert center_doc["facility"] == "Istituto Clinico Alpha"
        assert "istitutoclinicoalpha|milano|italy" in center_doc.get("aliasKeys", [])

        for nct in ("NCT99992001", "NCT99992002", "NCT99992003"):
            loc = next(
                l
                for l in db.studies.find_one({"_id": nct})["protocolSection"][
                    "contactsLocationsModule"
                ]["locations"]
                if l["centerId"] == milano_id
            )
            assert loc["facility"] == "Istituto Clinico Alpha"
            assert "geoPoint" not in loc and "zip" not in loc and "state" not in loc

        # Verifica risoluzione OP1 con il NUOVO nome: non deve creare un centro duplicato
        resolved_doc, created_flag = common.resolve_or_create_center(
            db,
            {"facility": "Istituto Clinico Alpha", "city": "Milano", "country": "Italy"},
            "NCT99992099",
        )
        assert created_flag is False and resolved_doc["_id"] == milano_id

        checks = common.check_consistency(db)
        assert_all_zero(checks, "update_center_propagation")
        return {
            "update_center": r_upd,
            "aliasKeys": center_doc.get("aliasKeys", []),
            "op1_reuses_center_with_new_name": resolved_doc["_id"],
            "consistency_after": checks,
        }

    record(
        "update_centro_propagazione_e_alias",
        "OP6",
        "Anagrafica centro e copie concordi in 3 studi, _id immutabile, geoPoint solo in centers e riuso OP1 via aliasKeys",
        test_update_center_propagation,
    )

    # --- 10. Correzione sponsor: propagazione in leadSponsor e collaborators + nameKey ---
    def test_update_sponsor_propagation():
        r_upd = update.update_sponsor(
            db, "alphapharma", name="Alpha Therapeutics Inc", sponsor_class="NETWORK"
        )
        # Alpha è lead in NCT99992001 e NCT99992003 (2), collaboratore in NCT99992002 e NCT99992003 (2)
        assert r_upd["sync"]["lead_matched_count"] == 2
        assert r_upd["sync"]["lead_modified_count"] == 2
        assert r_upd["sync"]["collaborators_matched_count"] == 2
        assert r_upd["sync"]["collaborators_modified_count"] == 2

        sponsor_doc = db.sponsors.find_one({"_id": "alphapharma"})
        assert sponsor_doc["name"] == "Alpha Therapeutics Inc"
        assert sponsor_doc["class"] == "NETWORK"
        assert sponsor_doc["nameKey"] == "alphatherapeutics"

        # Verifica risoluzione OP1 con il NUOVO nome: riusa _id="alphapharma" via nameKey
        resolved_doc, created_flag = common.resolve_or_create_sponsor(
            db, {"name": "Alpha Therapeutics Inc", "class": "NETWORK"}, "NCT99992099"
        )
        assert created_flag is False and resolved_doc["_id"] == "alphapharma"

        checks = common.check_consistency(db)
        assert_all_zero(checks, "update_sponsor_propagation")
        return {
            "update_sponsor": r_upd,
            "updated_nameKey": sponsor_doc["nameKey"],
            "op1_reuses_sponsor_with_new_name": resolved_doc["_id"],
            "consistency_after": checks,
        }

    record(
        "update_sponsor_propagazione_entrambi_ruoli",
        "OP6",
        "Anagrafica sponsor e copie aggiornate in leadSponsor e collaborators con _id immutabile e riuso OP1 via nameKey",
        test_update_sponsor_propagation,
    )

    # --- 11. Modifica associazioni sponsor -> rigenerazione sponsorIds ---
    def test_update_sponsor_associations():
        r_assoc = update.update_study_sponsors(
            db,
            "NCT99992001",
            add_collaborators=[SPONSOR_GAMMA, "alphapharma"],
            remove_collaborator_ids=["betaresearchfoundation"],
        )
        assert r_assoc["modified_count"] == 1
        assert r_assoc["sponsorIds"] == ["alphapharma", "gammabiotech"]
        assert "gammabiotech" in r_assoc["created_sponsors"]

        checks = common.check_consistency(db)
        assert_all_zero(checks, "update_sponsor_associations")
        return {"update_study_sponsors": r_assoc, "consistency_after": checks}

    record(
        "update_associazioni_sponsor_ids",
        "OP6",
        "sponsorIds rigenerato uguale all'insieme deduplicato degli sponsor effettivi (lead + collaboratori)",
        test_update_sponsor_associations,
    )

    # --- 12. Modifica condizioni -> rigenerazione conditionSearchTerms ---
    def test_update_conditions():
        r_cond = update.update_study_conditions(
            db,
            "NCT99992001",
            conditions=["Vitiligo", "  Atopic   Dermatitis "],
            meshes=[
                {"id": "D014820", "term": "Vitiligo"},
                {"id": "D003876", "term": "Dermatitis, Atopic"},
            ],
        )
        assert r_cond["modified_count"] == 1
        assert "atopic dermatitis" in r_cond["conditionSearchTerms"]
        assert "dermatitis, atopic" in r_cond["conditionSearchTerms"]
        assert len(r_cond["conditionSearchTerms"]) == len(set(r_cond["conditionSearchTerms"]))

        checks = common.check_consistency(db)
        assert_all_zero(checks, "update_conditions")
        return {"update_study_conditions": r_cond, "consistency_after": checks}

    record(
        "update_condizioni_rigenerazione_search_terms",
        "OP6",
        "conditionSearchTerms rigenerato, normalizzato e deduplicato coerentemente con condizioni e MeSH",
        test_update_conditions,
    )

    # --- 13. Upsert assente, Upsert presente e guardrail revisore ---
    def test_upsert_absent_and_present():
        # Guardrail bloccanti
        blocked_verif = False
        try:
            upsert.upsert_study(
                db,
                make_study("NCT99992004", title="Non verificato"),
                verified_rectification=False,
            )
        except ValueError:
            blocked_verif = True
        assert blocked_verif

        blocked_del = False
        try:
            upsert.upsert_study(
                db,
                make_study("NCT99992004", title="Motivo rimozione non risolto"),
                deletion_reason_resolved=False,
            )
        except ValueError:
            blocked_del = True
        assert blocked_del

        # Upsert su studio assente -> inserimento
        v1 = make_study(
            "NCT99992004",
            title="Studio OP1 Upsert versione 1",
            enrollment_count=50,
            lead_sponsor={"name": "Alpha Therapeutics Inc", "class": "NETWORK"},
            locations=[loc_with_status(CENTER_ROMA, "RECRUITING")],
        )
        r_abs = upsert.upsert_study(db, v1)
        assert r_abs["action"] == "inserted"
        assert r_abs["upserted_id"] == "NCT99992004"
        assert r_abs["matched_count"] == 0
        # Verifica che abbia riusato lo sponsor corretto alphapharma senza duplicati
        assert r_abs["sponsorIds"] == ["alphapharma"]

        # Upsert su studio presente -> aggiornamento/sostituzione
        v2 = make_study(
            "NCT99992004",
            title="Studio OP1 Upsert versione 2 rettificata",
            enrollment_count=95,
            lead_sponsor={"name": "Alpha Therapeutics Inc", "class": "NETWORK"},
            locations=[loc_with_status(CENTER_ROMA, "ACTIVE_NOT_RECRUITING")],
        )
        r_pres = upsert.upsert_study(db, v2)
        assert r_pres["action"] == "updated"
        assert r_pres["matched_count"] == 1
        assert r_pres["modified_count"] == 1
        assert r_pres["upserted_id"] is None
        assert db.studies.count_documents({"_id": "NCT99992004"}) == 1

        checks = common.check_consistency(db)
        assert_all_zero(checks, "upsert_absent_and_present")
        return {
            "guardrail_verified_blocked": blocked_verif,
            "guardrail_deletion_blocked": blocked_del,
            "upsert_absent": r_abs,
            "upsert_present": r_pres,
            "studies_with_nct": db.studies.count_documents({"_id": "NCT99992004"}),
            "consistency_after": checks,
        }

    record(
        "upsert_assente_e_presente",
        "OP1",
        "Inserimento su assente (upserted_id), aggiornamento su presente (matched=1, modified=1), un solo NCT e guardrail attivi",
        test_upsert_absent_and_present,
    )

    # --- 14. Delete: blocco anagrafiche referenziate, delete studio, ripetizione e delete orfano ---
    def test_delete_and_integrity():
        # Blocco su anagrafiche ancora referenziate
        sponsor_blocked = False
        try:
            delete.delete_sponsor(db, "alphapharma")
        except delete.ReferentialIntegrityError:
            sponsor_blocked = True
        assert sponsor_blocked

        center_blocked = False
        try:
            delete.delete_center(db, "ospedalebeta|roma|italy")
        except delete.ReferentialIntegrityError:
            center_blocked = True
        assert center_blocked

        # Delete studio NCT99992004 -> anagrafiche conservate
        r_del1 = delete.delete_study(db, "NCT99992004")
        assert r_del1["action"] == "deleted" and r_del1["deleted_count"] == 1
        assert db.sponsors.find_one({"_id": "alphapharma"}) is not None
        assert db.centers.find_one({"_id": "ospedalebeta|roma|italy"}) is not None

        # Delete ripetuta -> idempotente (deleted_count=0)
        r_del2 = delete.delete_study(db, "NCT99992004")
        assert r_del2["action"] == "not_found" and r_del2["deleted_count"] == 0

        # Delete di un centro ormai non referenziato (Torino, rimosso da NCT99992001 al test 8)
        r_del_center = delete.delete_center(db, "centroclinicogamma|torino|italy")
        assert r_del_center["action"] == "deleted" and r_del_center["deleted_count"] == 1

        checks = common.check_consistency(db)
        assert_all_zero(checks, "delete_and_integrity")
        return {
            "referenced_sponsor_blocked": sponsor_blocked,
            "referenced_center_blocked": center_blocked,
            "delete_study_first": r_del1,
            "delete_study_repeat": r_del2,
            "delete_unreferenced_center": r_del_center,
            "consistency_after": checks,
        }

    record(
        "delete_studio_conserva_anagrafiche_e_blocco_ref",
        "OP6",
        "Studio rimosso conservando anagrafiche, delete ripetuta con deleted_count=0, anagrafiche referenziate protette",
        test_delete_and_integrity,
    )

    # --- 15. Interruzione controllata, recupero idempotente e riesecuzione ---
    def test_interruption_recovery_and_idempotency():
        milano_id = "policlinicoalpha|milano|italy"
        # 1. Simula crash subito dopo l'aggiornamento dell'anagrafica centro, prima della sync
        interrupted = False
        try:
            update.update_center(
                db,
                milano_id,
                facility="Istituto Clinico Alpha (Post-Crash)",
                simulate_failure_before_sync=True,
            )
        except RuntimeError:
            interrupted = True
        assert interrupted

        # 2. Verifica che check_consistency rilevi esattamente il disallineamento delle 3 copie
        checks_during_failure = common.check_consistency(db)
        assert checks_during_failure["copie di centri disallineate dall'anagrafica"] == 3

        # 3. Recupero idempotente tramite sync_center_copies
        recovery_run_1 = common.sync_center_copies(db, milano_id)
        assert recovery_run_1["matched_count"] == 3
        assert recovery_run_1["modified_count"] == 3

        checks_after_recovery = common.check_consistency(db)
        assert_all_zero(checks_after_recovery, "after_recovery")

        # 4. Riesecuzione idempotente di sync_center_copies, sync_sponsor_copies e upsert invariato
        recovery_run_2 = common.sync_center_copies(db, milano_id)
        assert recovery_run_2["matched_count"] == 3 and recovery_run_2["modified_count"] == 0

        sponsor_sync_repeat = common.sync_sponsor_copies(db, "alphapharma")
        assert sponsor_sync_repeat["lead_modified_count"] == 0
        assert sponsor_sync_repeat["collaborators_modified_count"] == 0

        same_s3 = make_study(
            "NCT99992003",
            title="Studio sintetico 3 con sponsor in doppio ruolo",
            status="COMPLETED",
            post_date="2026-11-20T00:00:00Z",
            phases=None,
            enrollment_count=40,
            conditions=("Psoriasis",),
            meshes=(("D011565", "Psoriasis"),),
            ancestors=(("D012871", "Skin Diseases"),),
            lead_sponsor={"name": "Alpha Therapeutics Inc", "class": "NETWORK"},
            collaborators=[{"name": "Alpha Therapeutics Inc", "class": "NETWORK"}],
            locations=[
                {
                    "facility": "Istituto Clinico Alpha (Post-Crash)",
                    "city": "Milano",
                    "country": "Italy",
                    "status": "COMPLETED",
                }
            ],
        )
        upsert_repeat = upsert.upsert_study(db, same_s3)
        assert upsert_repeat["action"] == "unchanged"
        assert upsert_repeat["matched_count"] == 1
        assert upsert_repeat["modified_count"] == 0

        checks_final = common.check_consistency(db)
        assert_all_zero(checks_final, "after_idempotent_rerun")
        return {
            "simulated_interruption_raised": interrupted,
            "checks_before_recovery": checks_during_failure,
            "recovery_run_1": recovery_run_1,
            "checks_after_recovery": checks_after_recovery,
            "recovery_run_2_idempotent": recovery_run_2,
            "sponsor_sync_repeat_idempotent": sponsor_sync_repeat,
            "upsert_repeat_idempotent": upsert_repeat,
            "checks_final": checks_final,
        }

    record(
        "errore_controllato_recupero_e_riesecuzione_idempotente",
        "OP6/OP1",
        "Disallineamento rilevato dopo crash simulato, risolto da sync idempotente e riesecuzioni a modified_count=0",
        test_interruption_recovery_and_idempotency,
    )

    return cases


def main():
    parser = argparse.ArgumentParser(description="Esegue la suite di test CRUD (capitolo 5).")
    parser.add_argument(
        "--db",
        default=common.DEFAULT_CRUD_DB,
        help=f"database di test (predefinito: {common.DEFAULT_CRUD_DB})",
    )
    parser.add_argument(
        "--results-json",
        default=str(DEFAULT_JSON_PATH),
        help="percorso del file JSON dei risultati",
    )
    parser.add_argument(
        "--results-txt",
        default=str(DEFAULT_TXT_PATH),
        help="percorso del file TXT di riepilogo",
    )
    args = parser.parse_args()

    if args.db == common.config.MONGO_DB_NAME:
        sys.exit(
            f"Operazione bloccata: test_crud.py non può essere eseguito su {common.config.MONGO_DB_NAME}."
        )

    client, db = common.get_database(args.db)
    try:
        started = now()
        prod_before = snapshot_production_counts(client)

        cases = run_suite(db)

        prod_after = snapshot_production_counts(client)
        final_consistency = common.check_consistency(db)
        final_counts = {name: db[name].count_documents({}) for name in common.COLLECTIONS}

        passed = sum(1 for c in cases if c["passed"])
        failed = len(cases) - passed
        prod_untouched = prod_before == prod_after

        report = {
            "executedAt": {"start": started, "end": now()},
            "script": "crud/test_crud.py",
            "database": db.name,
            "totalCases": len(cases),
            "passedCases": passed,
            "failedCases": failed,
            "finalCounts": final_counts,
            "finalConsistencyChecks": final_consistency,
            "productionDbCheck": {
                "database": common.config.MONGO_DB_NAME,
                "untouched": prod_untouched,
                "countsBefore": prod_before,
                "countsAfter": prod_after,
            },
            "results": cases,
        }

        json_path = Path(args.results_json)
        txt_path = Path(args.results_txt)
        json_path.write_text(
            json.dumps(report, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )

        lines = []
        for c in cases:
            label = "PASS" if c["passed"] else "FAIL"
            line = f"[{label}] {c['case']} ({c['op']}) -> {c['actual']}"
            if not c["passed"]:
                line += f" | {c.get('error')}"
            lines.append(line)

        lines.append("")
        lines.append(
            f"Riepilogo: {passed}/{len(cases)} casi superati sul database {db.name}."
        )
        lines.append(
            f"Documenti finali ({db.name}): "
            + ", ".join(f"{k}={v}" for k, v in final_counts.items())
        )
        lines.append(
            "Controlli di coerenza finali (tutti 0): "
            + ("OK" if not any(final_consistency.values()) else str(final_consistency))
        )
        lines.append(
            f"Database completo {common.config.MONGO_DB_NAME} intatto: "
            + ("SI" if prod_untouched else "NO")
        )
        display_path = json_path.resolve()
        try:
            display_path = display_path.relative_to(common.PROJECT_ROOT)
        except ValueError:
            pass  # Per i file esterni a homework1 si mostra il percorso assoluto.
        lines.append(f"Dettagli salvati in {display_path.as_posix()}")

        summary_text = "\n".join(lines) + "\n"
        txt_path.write_text(summary_text, encoding="utf-8")
        print(summary_text, end="")

        if failed > 0 or not prod_untouched or any(final_consistency.values()):
            sys.exit(1)
    finally:
        client.close()


if __name__ == "__main__":
    try:
        main()
    except (PyMongoError, ValueError, RuntimeError, OSError) as error:
        sys.exit(f"Errore in crud/test_crud.py: {error}")