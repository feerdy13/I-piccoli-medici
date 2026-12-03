"""Confronta ESR ed ERS su OP2; rimuove il candidato ERS al termine."""
import sys
from datetime import datetime
from pathlib import Path

from bson import json_util
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crud.read import build_op2_filter, OP2_PROJECTION, OP2_SORT


def stages(node):
    if isinstance(node, dict):
        if "stage" in node:
            yield node["stage"]
        for value in node.values():
            yield from stages(value)
    elif isinstance(node, list):
        for value in node:
            yield from stages(value)


with MongoClient("mongodb://localhost:27017/") as client:
    db = client["clinical_trials_db"]
    existing = db.studies.index_information()

    if "idx_op2_esr" not in existing:
        raise SystemExit("Manca l'indice definitivo idx_op2_esr.")
    if "idx_op2_ers" in existing:
        raise SystemExit(
            "idx_op2_ers esiste già: interrompo senza modificarlo."
        )

    output = ROOT / "explain" / (
        "confronto_op2_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    )
    output.mkdir(parents=True)
    summary = {}

    db.studies.create_index(
        [
            ("conditionSearchTerms", 1),
            ("protocolSection.statusModule.overallStatus", 1),
            ("protocolSection.designModule.enrollmentInfo.count", 1),
            ("protocolSection.statusModule.studyFirstPostDateStruct.date", -1),
            ("_id", 1),
        ],
        name="idx_op2_ers",
    )

    try:
        for index in ["idx_op2_esr", "idx_op2_ers"]:
            command = {
                "find": "studies",
                "filter": build_op2_filter(
                    "Neoplasms",
                    status="RECRUITING",
                    min_enrollment=100,
                ),
                "projection": OP2_PROJECTION,
                "sort": dict(OP2_SORT),
                "limit": 20,
                "hint": index,
            }

            result = db.command(
                "explain", command, verbosity="executionStats"
            )
            (output / f"{index}.json").write_text(
                json_util.dumps(result, indent=2), encoding="utf-8"
            )

            stats = result["executionStats"]
            metrics = {
                field: stats[field]
                for field in [
                    "nReturned", "totalKeysExamined",
                    "totalDocsExamined", "executionTimeMillis",
                ]
            }
            metrics["stages"] = list(stages(
                result["queryPlanner"]["winningPlan"]
            ))
            summary[index] = metrics

            print(f"\nIndice: {index}")
            print(json_util.dumps(metrics, indent=2))

        (output / "riepilogo.json").write_text(
            json_util.dumps(summary, indent=2), encoding="utf-8"
        )
    finally:
        db.studies.drop_index("idx_op2_ers")
        print("\nIndice temporaneo idx_op2_ers rimosso.")

    print("Indici finali:", list(db.studies.index_information()))
    print("Risultati salvati in:", output)
