"""Esporta gli output completi di db.stats() e coll.stats() in explain/.

Salva:
  - explain/db_stats.json                output integrale di dbStats
  - explain/coll_stats_studies.json      output integrale di collStats per studies
  - explain/coll_stats_centers.json      output integrale di collStats per centers
  - explain/coll_stats_sponsors.json     output integrale di collStats per sponsors
  - explain/stats_summary.json           riepilogo compatto (documenti, dimensioni dati/indici)

Come si lancia, dalla radice del progetto:
  python indexes/export_stats.py
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from bson import json_util
from pymongo import MongoClient
from pymongo.errors import PyMongoError

ROOT = Path(__file__).resolve().parents[1]
IMPORT_DIR = ROOT / "import"
if str(IMPORT_DIR) not in sys.path:
    sys.path.insert(0, str(IMPORT_DIR))

import config  # noqa: E402

COLLECTIONS = ("studies", "centers", "sponsors")
EXPECTED_INDEXES = {
    "studies": {"_id_", "idx_op2_esr", "idx_op4_location", "idx_op5_sponsor_ids"},
    "centers": {"_id_"},
    "sponsors": {"_id_"},
}


def to_mb(num_bytes):
    """Converte byte in MiB arrotondati a due decimali."""
    return round(num_bytes / (1024 * 1024), 2)


def main():
    parser = argparse.ArgumentParser(
        description="Esporta gli output completi di db.stats() e coll.stats() in explain/."
    )
    parser.add_argument(
        "--db",
        default=config.MONGO_DB_NAME,
        help=f"database da ispezionare (predefinito: {config.MONGO_DB_NAME})",
    )
    parser.add_argument(
        "--out-dir",
        default=str(ROOT / "explain"),
        help="cartella di destinazione (predefinita: explain/)",
    )
    args = parser.parse_args()

    out_dir = Path(args.out_dir).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    with MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000) as client:
        client.admin.command("ping")
        db = client[args.db]

        # 1. Controllo preventivo che gli indici corrispondano all'inventario finale
        for name in COLLECTIONS:
            actual = set(db[name].index_information().keys())
            expected = EXPECTED_INDEXES[name]
            if actual != expected:
                print(
                    f"ATTENZIONE: indici su {name} diversi dall'inventario finale.\n"
                    f"  Attesi:  {sorted(expected)}\n"
                    f"  Trovati: {sorted(actual)}",
                    file=sys.stderr,
                )

        # 2. db.stats() completo
        db_stats = db.command("dbStats")
        (out_dir / "db_stats.json").write_text(
            json_util.dumps(db_stats, indent=2), encoding="utf-8"
        )

        # 3. coll.stats() completo per ciascuna collezione
        summary = {
            "exportedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
            "database": args.db,
            "dbStats": {
                "collections": db_stats.get("collections"),
                "objects": db_stats.get("objects"),
                "dataSizeMB": to_mb(db_stats.get("dataSize", 0)),
                "storageSizeMB": to_mb(db_stats.get("storageSize", 0)),
                "indexes": db_stats.get("indexes"),
                "indexSizeMB": to_mb(db_stats.get("indexSize", 0)),
                "totalSizeMB": to_mb(db_stats.get("totalSize", 0)),
            },
            "collections": {},
        }

        try:
            display_dir = out_dir.relative_to(ROOT).as_posix()
        except ValueError:
            display_dir = out_dir.as_posix()

        print(f"Statistiche esportate per {args.db} in {display_dir}/")
        print("-" * 78)
        print(
            f"{'Collezione':<12} {'Documenti':>10} {'Dati (MB)':>11} "
            f"{'Storage (MB)':>13} {'Indici':>7} {'Indici (MB)':>12}"
        )
        print("-" * 78)

        for name in COLLECTIONS:
            coll_stats = db.command("collStats", name)
            (out_dir / f"coll_stats_{name}.json").write_text(
                json_util.dumps(coll_stats, indent=2), encoding="utf-8"
            )

            index_sizes_mb = {
                idx_name: to_mb(size_bytes)
                for idx_name, size_bytes in coll_stats.get("indexSizes", {}).items()
            }
            coll_summary = {
                "count": coll_stats.get("count"),
                "avgObjSizeBytes": coll_stats.get("avgObjSize"),
                "dataSizeMB": to_mb(coll_stats.get("size", 0)),
                "storageSizeMB": to_mb(coll_stats.get("storageSize", 0)),
                "nindexes": coll_stats.get("nindexes"),
                "totalIndexSizeMB": to_mb(coll_stats.get("totalIndexSize", 0)),
                "indexSizesMB": index_sizes_mb,
            }
            summary["collections"][name] = coll_summary

            print(
                f"{name:<12} {coll_summary['count']:>10} {coll_summary['dataSizeMB']:>11.2f} "
                f"{coll_summary['storageSizeMB']:>13.2f} {coll_summary['nindexes']:>7} "
                f"{coll_summary['totalIndexSizeMB']:>12.2f}"
            )

        print("-" * 78)
        print(
            f"Totale DB: {summary['dbStats']['objects']} documenti, "
            f"dati {summary['dbStats']['dataSizeMB']:.2f} MB, "
            f"storage {summary['dbStats']['storageSizeMB']:.2f} MB, "
            f"{summary['dbStats']['indexes']} indici "
            f"({summary['dbStats']['indexSizeMB']:.2f} MB)"
        )
        print("\nDimensione singoli indici su studies (MB):")
        for idx_name, mb in summary["collections"]["studies"]["indexSizesMB"].items():
            print(f"  - {idx_name:<22} {mb:>8.2f} MB")

        (out_dir / "stats_summary.json").write_text(
            json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
        )


if __name__ == "__main__":
    try:
        main()
    except (PyMongoError, OSError) as error:
        sys.exit(f"Errore in indexes/export_stats.py: {error}")