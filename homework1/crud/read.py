"""Operazioni CRUD di lettura (Read - OP2, OP3, OP4, OP5).

Implementa le quattro letture del workload sul modello a tre collezioni
(studies, centers, sponsors). Le funzioni build_* espongono filtri e pipeline in forma
riutilizzabile per le verifiche explain() e le query analitiche.
"""
import argparse
import json
import sys

from pymongo import ASCENDING, DESCENDING
from pymongo.errors import PyMongoError

try:
    from crud import common
except ImportError:
    import common

OP2_PROJECTION = {
    "_id": 1,
    "protocolSection.identificationModule.briefTitle": 1,
    "protocolSection.statusModule.overallStatus": 1,
    "protocolSection.statusModule.studyFirstPostDateStruct": 1,
    "protocolSection.designModule.phases": 1,
    "protocolSection.designModule.enrollmentInfo": 1,
}

OP2_SORT = [
    ("protocolSection.statusModule.studyFirstPostDateStruct.date", DESCENDING),
    ("_id", ASCENDING),
]


def normalize_condition_term(term):
    """Uniforma una malattia o categoria MeSH come in conditionSearchTerms."""
    if not isinstance(term, str) or not term.strip():
        raise ValueError("Il termine di ricerca della malattia non può essere vuoto")
    return " ".join(term.split()).lower()


# ======================= OP2: ricerca studi per malattia =======================

def build_op2_filter(condition, *, status=None, min_enrollment=None):
    """Costruisce il filtro MongoDB per OP2."""
    query = {"conditionSearchTerms": normalize_condition_term(condition)}
    if status is not None:
        query["protocolSection.statusModule.overallStatus"] = status
    # Se min_enrollment è assente, gli studi privi di enrollmentInfo.count restano inclusi.
    # Se è specificata una soglia numerica, $gte esclude naturalmente chi non ha il campo.
    if min_enrollment is not None:
        if min_enrollment < 0:
            raise ValueError("min_enrollment deve essere maggiore o uguale a 0")
        query["protocolSection.designModule.enrollmentInfo.count"] = {"$gte": min_enrollment}
    return query


def read_op2_search_studies(
    db,
    condition,
    *,
    status=None,
    min_enrollment=None,
    page=1,
    page_size=20,
):
    """OP2: ricerca paginata (20 per pagina) ordinata per prima pubblicazione DESC e NCT ASC."""
    if page < 1:
        raise ValueError("page deve essere >= 1")
    if page_size < 1:
        raise ValueError("page_size deve essere >= 1")

    query = build_op2_filter(condition, status=status, min_enrollment=min_enrollment)
    total_matches = db.studies.count_documents(query)
    skip = (page - 1) * page_size

    cursor = (
        db.studies.find(query, OP2_PROJECTION)
        .sort(OP2_SORT)
        .skip(skip)
        .limit(page_size)
    )

    items = []
    for doc in cursor:
        protocol = doc["protocolSection"]
        status_mod = protocol["statusModule"]
        design_mod = protocol["designModule"]
        enrollment = design_mod.get("enrollmentInfo", {})
        post_struct = status_mod.get("studyFirstPostDateStruct", {})
        items.append(
            {
                "nctId": doc["_id"],
                "briefTitle": protocol["identificationModule"]["briefTitle"],
                "overallStatus": status_mod["overallStatus"],
                "phases": design_mod.get("phases", []),
                "studyFirstPostDate": post_struct.get("date"),
                "enrollmentCount": enrollment.get("count"),
                "enrollmentType": enrollment.get("type"),
            }
        )

    return {
        "operation": "OP2",
        "filters": {
            "condition": normalize_condition_term(condition),
            "status": status,
            "min_enrollment": min_enrollment,
        },
        "page": page,
        "page_size": page_size,
        "total_matches": total_matches,
        "returned_count": len(items),
        "results": items,
    }


# ======================= OP3: scheda completa di uno studio =======================

def read_op3_study_detail(db, nct_id):
    """OP3: scheda completa dello studio tramite _id (NCT), con tutti i centri e gli stati."""
    if not isinstance(nct_id, str) or not nct_id.strip():
        raise ValueError("Codice NCT non valido")
    return db.studies.find_one({"_id": nct_id.strip()})


# ======================= OP4: centri in reclutamento per zona =======================

def build_op4_pipeline(country, city, *, condition=None, status="RECRUITING"):
    """Costruisce la pipeline di aggregation per OP4.

    Collega paese, città e stato alla stessa partecipazione tramite $elemMatch e ripete
    il filtro dopo $unwind per restituire soltanto le sedi corrispondenti.
    """
    if not isinstance(country, str) or not country.strip():
        raise ValueError("country non può essere vuoto")
    if not isinstance(city, str) or not city.strip():
        raise ValueError("city non può essere vuoto")

    country = country.strip()
    city = city.strip()

    study_match = {
        common.LOCATIONS: {
            "$elemMatch": {
                "country": country,
                "city": city,
                "status": status,
            }
        }
    }
    if condition is not None:
        study_match["conditionSearchTerms"] = normalize_condition_term(condition)

    return [
        {"$match": study_match},
        {"$unwind": f"${common.LOCATIONS}"},
        {
            "$match": {
                f"{common.LOCATIONS}.country": country,
                f"{common.LOCATIONS}.city": city,
                f"{common.LOCATIONS}.status": status,
            }
        },
        {
            "$group": {
                "_id": f"${common.LOCATIONS}.centerId",
                "studies": {
                    "$push": {
                        "nctId": "$_id",
                        "briefTitle": "$protocolSection.identificationModule.briefTitle",
                        "overallStatus": "$protocolSection.statusModule.overallStatus",
                        "phases": {"$ifNull": ["$protocolSection.designModule.phases", []]},
                        "participationStatus": f"${common.LOCATIONS}.status",
                    }
                },
                "studyCount": {"$sum": 1},
            }
        },
        {
            "$lookup": {
                "from": "centers",
                "localField": "_id",
                "foreignField": "_id",
                "as": "centerDoc",
            }
        },
        {"$unwind": {"path": "$centerDoc", "preserveNullAndEmptyArrays": True}},
        {
            "$project": {
                "_id": 0,
                "centerId": "$_id",
                "facility": "$centerDoc.facility",
                "city": "$centerDoc.city",
                "state": "$centerDoc.state",
                "zip": "$centerDoc.zip",
                "country": "$centerDoc.country",
                "geoPoint": "$centerDoc.geoPoint",
                "studyCount": 1,
                "studies": 1,
            }
        },
    ]


def read_op4_centers_by_area(db, country, city, *, condition=None, status="RECRUITING"):
    """OP4: centri clinici nella zona con partecipazioni attive e coordinate dall'anagrafica."""
    pipeline = build_op4_pipeline(country, city, condition=condition, status=status)
    centers = list(db.studies.aggregate(pipeline, allowDiskUse=True))
    return {
        "operation": "OP4",
        "filters": {
            "country": country.strip(),
            "city": city.strip(),
            "status": status,
            "condition": normalize_condition_term(condition) if condition is not None else None,
        },
        "centers_count": len(centers),
        "centers": centers,
    }


# ======================= OP5: sponsor, studi e conteggi =======================

def build_op5_pipeline(sponsor_id, *, studies_limit=None):
    """Costruisce la pipeline di aggregation per OP5 a partire da sponsorIds.

    Ogni studio è selezionato una sola volta anche se lo sponsor compare sia come
    leadSponsor sia tra i collaborators. Uno studio con più fasi viene contato una volta
    in ciascuna fase distinta; studi privi del campo phases confluiscono in NOT_SPECIFIED.
    """
    is_lead = {"$eq": [f"${common.LEAD_SPONSOR_PATH}.sponsorId", sponsor_id]}
    is_collab = {
        "$in": [
            sponsor_id,
            {"$ifNull": [f"${common.COLLABORATORS_PATH}.sponsorId", []]},
        ]
    }
    roles_expr = {
        "$concatArrays": [
            {"$cond": [is_lead, ["LEAD_SPONSOR"], []]},
            {"$cond": [is_collab, ["COLLABORATOR"], []]},
        ]
    }
    unique_phases_expr = {
        "$let": {
            "vars": {"raw": {"$ifNull": ["$protocolSection.designModule.phases", []]}},
            "in": {
                "$cond": [
                    {"$gt": [{"$size": "$$raw"}, 0]},
                    {"$setUnion": ["$$raw", []]},
                    ["NOT_SPECIFIED"],
                ]
            },
        }
    }

    studies_branch = [
        {
            "$project": {
                "_id": 0,
                "nctId": "$_id",
                "briefTitle": "$protocolSection.identificationModule.briefTitle",
                "overallStatus": "$protocolSection.statusModule.overallStatus",
                "phases": {"$ifNull": ["$protocolSection.designModule.phases", []]},
                "roles": roles_expr,
            }
        }
    ]
    if studies_limit is not None:
        if studies_limit < 1:
            raise ValueError("studies_limit deve essere >= 1")
        studies_branch.append({"$limit": studies_limit})

    return [
        {"$match": {"sponsorIds": sponsor_id}},
        {
            "$facet": {
                "totalDistinctStudies": [{"$count": "count"}],
                "byStatus": [
                    {
                        "$group": {
                            "_id": "$protocolSection.statusModule.overallStatus",
                            "count": {"$sum": 1},
                        }
                    },
                    {"$project": {"_id": 0, "status": "$_id", "count": 1}},
                ],
                "byPhase": [
                    {"$project": {"uniquePhases": unique_phases_expr}},
                    {"$unwind": "$uniquePhases"},
                    {"$group": {"_id": "$uniquePhases", "count": {"$sum": 1}}},
                    {"$project": {"_id": 0, "phase": "$_id", "count": 1}},
                ],
                "studies": studies_branch,
            }
        },
    ]


def read_op5_sponsor_overview(db, sponsor_id, *, studies_limit=None):
    """OP5: anagrafica sponsor, studi associati con ruoli e conteggi per fase e per stato."""
    if not isinstance(sponsor_id, str) or not sponsor_id.strip():
        raise ValueError("sponsor_id non può essere vuoto")
    sponsor_id = sponsor_id.strip()

    sponsor = db.sponsors.find_one({"_id": sponsor_id})
    if sponsor is None:
        return None

    pipeline = build_op5_pipeline(sponsor_id, studies_limit=studies_limit)
    facet = next(db.studies.aggregate(pipeline, allowDiskUse=True), {})

    total_list = facet.get("totalDistinctStudies", [])
    total_distinct = total_list[0]["count"] if total_list else 0
    counts_by_status = {
        row["status"]: row["count"]
        for row in sorted(facet.get("byStatus", []), key=lambda r: r["status"])
    }
    counts_by_phase = {
        row["phase"]: row["count"]
        for row in sorted(facet.get("byPhase", []), key=lambda r: r["phase"])
    }
    studies = facet.get("studies", [])

    return {
        "operation": "OP5",
        "sponsor": sponsor,
        "total_distinct_studies": total_distinct,
        "counts_by_status": counts_by_status,
        "counts_by_phase": counts_by_phase,
        "returned_studies_count": len(studies),
        "studies": studies,
    }


def _run_demo(db):
    """Esegue OP2–OP5 sui dati sintetici presenti in clinical_trials_crud_test."""
    if db.name == common.config.MONGO_DB_NAME:
        sys.exit("Errore: --demo non può essere eseguito sul database completo.")
    if not set(common.COLLECTIONS).issubset(set(db.list_collection_names())):
        common.reset_test_database(db)
    common.assert_validators_active(db)

    if db.studies.find_one({"_id": "NCT99991001"}, {"_id": 1}) is None:
        try:
            from crud.create import _demo_study, create_study
        except ImportError:
            from create import _demo_study, create_study
        create_study(db, _demo_study("NCT99991001"))

    op2_all = read_op2_search_studies(db, "Hypopigmentation", status="RECRUITING")
    op2_filtered = read_op2_search_studies(
        db, "Hypopigmentation", status="RECRUITING", min_enrollment=100
    )
    op3_doc = read_op3_study_detail(db, "NCT99991001")
    op4_res = read_op4_centers_by_area(db, "Italy", "Milano", condition="Vitiligo")
    op5_res = read_op5_sponsor_overview(db, "demobiotech")

    return {
        "database": db.name,
        "op2_mesh_ancestor_all": op2_all,
        "op2_mesh_ancestor_min_100": op2_filtered,
        "op3_found": op3_doc is not None,
        "op3_nctId": op3_doc["_id"] if op3_doc else None,
        "op3_locations_count": (
            len(op3_doc["protocolSection"]["contactsLocationsModule"]["locations"])
            if op3_doc
            else 0
        ),
        "op4_milano_vitiligo": op4_res,
        "op5_demobiotech": op5_res,
    }


def main():
    parser = argparse.ArgumentParser(description="OP2–OP5 Read: query di consultazione MongoDB.")
    parser.add_argument(
        "--db",
        default=common.DEFAULT_CRUD_DB,
        help=f"database da interrogare (predefinito: {common.DEFAULT_CRUD_DB})",
    )
    parser.add_argument("--demo", action="store_true", help="esegue una verifica rapida di OP2–OP5")
    parser.add_argument("--op", choices=("op2", "op3", "op4", "op5"), help="operazione da eseguire")
    parser.add_argument("--condition", help="malattia o categoria MeSH (OP2, OP4 facoltativo)")
    parser.add_argument("--status", help="stato studio (OP2) o partecipazione (OP4)")
    parser.add_argument("--min-enrollment", type=int, help="soglia minima partecipanti (OP2)")
    parser.add_argument("--page", type=int, default=1, help="numero pagina (OP2, default 1)")
    parser.add_argument("--page-size", type=int, default=20, help="risultati per pagina (OP2, default 20)")
    parser.add_argument("--nct", help="codice NCT dello studio (OP3)")
    parser.add_argument("--country", help="paese del centro (OP4)")
    parser.add_argument("--city", help="città del centro (OP4)")
    parser.add_argument("--sponsor", help="identificativo _id dello sponsor (OP5)")
    parser.add_argument("--limit", type=int, help="limite di studi restituiti nella lista (OP5)")
    args = parser.parse_args()

    if not args.demo and not args.op:
        parser.error("Specifica --demo oppure --op {op2,op3,op4,op5}")

    client, db = common.get_database(args.db)
    try:
        if args.demo:
            output = _run_demo(db)
        elif args.op == "op2":
            if not args.condition:
                parser.error("--op op2 richiede --condition")
            output = read_op2_search_studies(
                db,
                args.condition,
                status=args.status,
                min_enrollment=args.min_enrollment,
                page=args.page,
                page_size=args.page_size,
            )
        elif args.op == "op3":
            if not args.nct:
                parser.error("--op op3 richiede --nct")
            output = read_op3_study_detail(db, args.nct)
        elif args.op == "op4":
            if not args.country or not args.city:
                parser.error("--op op4 richiede --country e --city")
            output = read_op4_centers_by_area(
                db,
                args.country,
                args.city,
                condition=args.condition,
                status=args.status or "RECRUITING",
            )
        else:
            if not args.sponsor:
                parser.error("--op op5 richiede --sponsor")
            output = read_op5_sponsor_overview(db, args.sponsor, studies_limit=args.limit)

        print(json.dumps(output, ensure_ascii=False, indent=2, default=str))
    finally:
        client.close()


if __name__ == "__main__":
    try:
        main()
    except (PyMongoError, ValueError, RuntimeError) as error:
        sys.exit(f"Errore in crud/read.py: {error}")