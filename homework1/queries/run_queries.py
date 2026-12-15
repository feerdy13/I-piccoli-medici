"""Esegue sei letture reali e verifica i risultati senza modificare MongoDB.

Scrive definizioni, risultati completi e rapporto nella cartella queries/results/.
"""
import argparse
from collections import Counter
from datetime import datetime
from pathlib import Path
import sys

from bson import json_util
from pymongo import MongoClient
from pymongo.errors import PyMongoError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crud import common
from queries.workload import build_q1, build_q2, build_q3, build_a1, build_a2, build_a3, LOCATIONS


def save(path, data):
    path.write_text(json_util.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=common.config.MONGO_DB_NAME)
    parser.add_argument("--condition", default="Neoplasms")
    parser.add_argument("--status", default="RECRUITING")
    parser.add_argument("--min-enrollment", type=int, default=100)
    parser.add_argument("--nct", default="NCT05750823")
    parser.add_argument("--country", default="United States")
    parser.add_argument("--city", default="Boston")
    parser.add_argument("--area-condition", default=None)
    parser.add_argument("--sponsor", default="incyte")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "queries" / "results")
    args = parser.parse_args()
    args.sponsor = args.sponsor.strip()
    if not args.sponsor:
        raise ValueError("sponsor non può essere vuoto")
    out = args.out_dir.resolve()
    out.mkdir(parents=True, exist_ok=True)
    report = {
        "startedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "database": args.db,
        "parameters": {k: v for k, v in vars(args).items() if k != "out_dir"},
        "results": {}, "checks": {},
    }

    def check(name, passed):
        report["checks"][name] = bool(passed)
        print(f"[{'PASS' if passed else 'FAIL'}] {name}")

    with MongoClient(common.config.MONGO_URI, serverSelectionTimeoutMS=5000) as client:
        client.admin.command("ping")
        db = client[args.db]
        missing = {"studies", "centers", "sponsors"} - set(db.list_collection_names())
        if missing:
            raise ValueError(f"Collezioni mancanti in {args.db}: {sorted(missing)}")
        if db.sponsors.find_one({"_id": args.sponsor}, {"_id": 1}) is None:
            raise ValueError(f"Sponsor non trovato: {args.sponsor}")

        specs = {
            "Q1": build_q1(args.condition, args.status, args.min_enrollment),
            "Q2": build_q2(args.nct),
            "Q3": build_q3(args.country, args.city, args.area_condition),
        }
        outputs = {}
        for name, spec in specs.items():
            cursor = db.studies.find(spec["filter"], spec.get("projection"))
            if "sort" in spec:
                cursor = cursor.sort(spec["sort"])
            docs = list(cursor.limit(spec["limit"]))
            outputs[name] = docs
            save(out / f"{name}.json", {"query": spec, "documents": docs})
            report["results"][name] = {"returned": len(docs), "file": f"{name}.json"}

        pipelines = {
            "A1": build_a1(args.country, args.city, args.area_condition),
            "A2": build_a2(args.sponsor),
            "A3": build_a3(args.sponsor),
        }
        for name, pipeline in pipelines.items():
            docs = list(db.studies.aggregate(pipeline, allowDiskUse=True))
            outputs[name] = docs
            save(out / f"{name}.json", {"pipeline": pipeline, "documents": docs})
            report["results"][name] = {"returned": len(docs), "file": f"{name}.json"}

        # Controlli delle query su dati reali, non solo della forma del codice.
        q1 = outputs["Q1"]
        q1_ids = [d["_id"] for d in q1]
        q1_filter = {"$and": [specs["Q1"]["filter"], {"_id": {"$in": q1_ids}}]}
        check("Q1_risultati_non_vuoti_e_massimo_20", 0 < len(q1) <= 20)
        check("Q1_documenti_rispettano_i_filtri", db.studies.count_documents(q1_filter) == len(q1))
        expected_order = sorted(q1, key=lambda d: (
            -d["protocolSection"]["statusModule"]["studyFirstPostDateStruct"]["date"].timestamp(),
            d["_id"],
        ))
        check("Q1_ordine_data_decrescente_NCT_crescente", q1_ids == [d["_id"] for d in expected_order])
        check("Q2_scheda_trovata", len(outputs["Q2"]) == 1 and outputs["Q2"][0]["_id"] == args.nct.strip())

        q3 = outputs["Q3"]
        expected_loc = specs["Q3"]["filter"][LOCATIONS]["$elemMatch"]
        def shown_location_matches(doc):
            locations = doc["protocolSection"]["contactsLocationsModule"]["locations"]
            return bool(locations) and all(
                all(location.get(k) == v for k, v in expected_loc.items())
                for location in locations
            )
        check("Q3_sedi_proiettate_rispettano_tutti_i_filtri", bool(q3) and all(shown_location_matches(d) for d in q3))

        # A1 deve coprire gli studi del filtro iniziale senza duplicati per centro.
        expected_studies = {d["_id"] for d in db.studies.find(pipelines["A1"][0]["$match"], {"_id": 1})}
        centers = outputs["A1"]
        observed_studies = {s["nctId"] for c in centers for s in c["studies"]}
        check("A1_centri_distinti", bool(centers) and len({c["centerId"] for c in centers}) == len(centers))
        check("A1_copertura_degli_studi_selezionati", observed_studies == expected_studies)
        check("A1_conteggi_e_partecipazioni", all(
            c["studyCount"] == len(c["studies"]) == len({s["nctId"] for s in c["studies"]})
            and all(s["participationStatus"] == "RECRUITING" for s in c["studies"])
            for c in centers
        ))
        check("A1_anagrafiche_dei_centri_presenti", all(
            db.centers.find_one({"_id": c["centerId"]}, {"_id": 1}) is not None for c in centers
        ))

        # Riferimento indipendente: conteggio Python su documenti selezionati,
        # con deduplicazione delle fasi per studio e gestione dei valori mancanti.
        source = list(db.studies.find({"sponsorIds": args.sponsor}, {
            "protocolSection.statusModule.overallStatus": 1,
            "protocolSection.designModule.phases": 1,
        }))
        statuses, phases = Counter(), Counter()
        for doc in source:
            protocol = doc["protocolSection"]
            statuses[protocol["statusModule"]["overallStatus"]] += 1
            for phase in set(protocol["designModule"].get("phases", [])) or {"NOT_SPECIFIED"}:
                phases[phase] += 1
        actual_statuses = {d["status"]: d["count"] for d in outputs["A2"]}
        actual_phases = {d["phase"]: d["count"] for d in outputs["A3"]}
        check("A2_conteggi_coincidono_con_riferimento_Python", bool(source) and actual_statuses == dict(statuses))
        check("A2_somma_stati_uguale_a_studi_distinti", sum(actual_statuses.values()) == len(source))
        check("A3_fasi_deduplicate_e_mancanti_coerenti", actual_phases == dict(phases))
        report["referenceCounts"] = {"areaStudies": len(expected_studies), "sponsorStudies": len(source)}

    report["finishedAt"] = datetime.now().astimezone().isoformat(timespec="seconds")
    report["passedCases"] = sum(report["checks"].values())
    report["totalCases"] = len(report["checks"])
    report["success"] = all(report["checks"].values())
    save(out / "query_results.json", report)
    print("\nDocumenti restituiti:")
    for name, value in report["results"].items():
        print(f"  {name}: {value['returned']}")
    print(f"Controlli: {report['passedCases']}/{report['totalCases']}")
    print(f"Risultati completi: {out}")
    return 0 if report["success"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (PyMongoError, OSError, ValueError, KeyError) as error:
        sys.exit(f"Errore nelle query della sezione 6: {error}")
