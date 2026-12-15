"""Confronta scansione naturale e piano scelto per OP2, OP4 e OP5."""
import sys
from datetime import datetime
from pathlib import Path

from bson import json_util
from pymongo import MongoClient

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from crud.read import (
    build_op2_filter, OP2_PROJECTION, OP2_SORT,
    build_op4_pipeline, build_op5_pipeline,
)

def cursor_details(result):
    for stage in result.get("stages", []):
        if "$cursor" in stage:
            return stage["$cursor"]
    return result


def stages(node):
    if isinstance(node, dict):
        if "stage" in node:
            yield node["stage"]
        for value in node.values():
            yield from stages(value)
    elif isinstance(node, list):
        for value in node:
            yield from stages(value)


def main():
    with MongoClient("mongodb://localhost:27017/", serverSelectionTimeoutMS=5000) as client:
        client.admin.command("ping")
        db = client["clinical_trials_db"]

        params = json_util.loads(
            (ROOT / "explain/op5_parametri.json").read_text(
                encoding="utf-8"
            )
        )

        output = ROOT / "explain" / (
            "ripetizione_" + datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        )
        output.mkdir(parents=True)

        commands = {
            "op2": {
                "find": "studies",
                "filter": build_op2_filter(
                    "Neoplasms", status="RECRUITING",
                    min_enrollment=100
                ),
                "projection": OP2_PROJECTION,
                "sort": dict(OP2_SORT),
                "limit": 20,
            },
            "op4": {
                "aggregate": "studies",
                "pipeline": build_op4_pipeline(
                    country="United States", city="Boston"
                ),
                "cursor": {},
                "allowDiskUse": True,
            },
            "op5": {
                "aggregate": "studies",
                "pipeline": build_op5_pipeline(params["sponsorId"]),
                "cursor": {},
                "allowDiskUse": True,
            },
        }

        summary = {}
        for operation, base_command in commands.items():
            summary[operation] = {}
            for mode in ["scansione_naturale", "indici_disponibili"]:
                command = dict(base_command)
                if mode == "scansione_naturale":
                    command["hint"] = {"$natural": 1}

                result = db.command(
                    "explain", command, verbosity="executionStats"
                )
                (output / f"{operation}_{mode}.json").write_text(
                    json_util.dumps(result, indent=2),
                    encoding="utf-8",
                )

                cursor = cursor_details(result)
                stats = cursor["executionStats"]
                metrics = {
                    field: stats[field]
                    for field in [
                        "nReturned", "totalKeysExamined",
                        "totalDocsExamined", "executionTimeMillis"
                    ]
                }
                metrics["stages"] = list(stages(
                    cursor["queryPlanner"]["winningPlan"]
                ))
                summary[operation][mode] = metrics
                print(f"\n{operation} — {mode}")
                print(json_util.dumps(metrics, indent=2))

        (output / "riepilogo.json").write_text(
            json_util.dumps(summary, indent=2), encoding="utf-8"
        )

    print("\nRisultati salvati in:", output)


if __name__ == "__main__":
    main()
