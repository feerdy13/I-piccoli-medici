"""Esporta in sample/ un campione casuale di 1.000 documenti per ciascuna collezione MongoDB.

Lo script legge il database definitivo clinical_trials_db (dopo 03_load_mongo.py e prima delle
operazioni CRUD di test) ed estrae un campione casuale di documenti distinti da sponsors,
centers e studies usando la fase di aggregation $sample.

Formato di uscita:
  JSON Lines in Extended JSON rilassato (un documento per riga, date come {"$date": "..."}),
  compatto per Git e direttamente reimportabile con mongoimport o bson.json_util.loads.

File prodotti:
  sample/sponsors_sample.jsonl   1.000 documenti casuali di sponsors
  sample/centers_sample.jsonl    1.000 documenti casuali di centers
  sample/studies_sample.jsonl    1.000 documenti casuali di studies
  sample/sample_summary.json     riepilogo dell'estrazione (conteggi, dimensioni e SHA-256)

Come si lancia, dalla radice del progetto:
  python import/04_export_sample.py                 esporta 1.000 documenti per collezione
  python import/04_export_sample.py --sovrascrivi   rigenera i file anche se esistono già
"""
import argparse
import hashlib
import json
import sys
from datetime import datetime

from bson.json_util import RELAXED_JSON_OPTIONS, dumps as bson_dumps
from pymongo import MongoClient
from pymongo.errors import PyMongoError

import config

COLLECTIONS = ("sponsors", "centers", "studies")
DEFAULT_SAMPLE_SIZE = 1000
GITHUB_WARN_BYTES = 45 * 1024 * 1024  # soglia prudenziale rispetto all'avviso GitHub (50 MB)
SUMMARY_PATH = config.SAMPLE_DIR / "sample_summary.json"


def now():
    """Data e ora attuali con il fuso orario."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path):
    """Calcola il checksum SHA-256 di un file leggendolo a blocchi."""
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(1024 * 1024):
            sha.update(chunk)
    return sha.hexdigest()


def sample_documents(collection, size):
    """Estrae size documenti casuali con _id distinti tramite $sample."""
    total = collection.count_documents({})
    if total == 0:
        raise RuntimeError(
            f"La collezione {collection.name} è vuota: lancia prima import/03_load_mongo.py"
        )
    target = min(size, total)
    seen = set()
    docs = []

    # Piccolo margine per compensare eventuali duplicati rari di $sample su WiredTiger
    request_size = min(total, max(target, int(target * 1.05) + 10))
    for _ in range(5):
        cursor = collection.aggregate([{"$sample": {"size": request_size}}])
        for doc in cursor:
            doc_id = doc["_id"]
            if doc_id not in seen:
                seen.add(doc_id)
                docs.append(doc)
                if len(docs) == target:
                    return docs, total

    raise RuntimeError(
        f"{collection.name}: estratti {len(docs)} documenti unici su {target} attesi"
    )


def export_collection(collection, out_path, size):
    """Scrive il campione su file .part e lo rinomina solo a scrittura completata."""
    docs, total = sample_documents(collection, size)
    part_path = out_path.with_name(out_path.name + ".part")

    with open(part_path, "w", encoding="utf-8", newline="\n") as out:
        for doc in docs:
            line = bson_dumps(
                doc,
                json_options=RELAXED_JSON_OPTIONS,
                ensure_ascii=False,
                separators=(",", ":"),
            )
            out.write(line + "\n")

    part_path.replace(out_path)
    size_bytes = out_path.stat().st_size
    return {
        "file": out_path.relative_to(config.BASE_DIR).as_posix(),
        "documenti_totali_collezione": total,
        "documenti_esportati": len(docs),
        "byte": size_bytes,
        "mb": round(size_bytes / (1024 * 1024), 2),
        "sha256": sha256_file(out_path),
    }


def main():
    parser = argparse.ArgumentParser(
        description="Esporta un campione casuale di documenti per ogni collezione in sample/."
    )
    parser.add_argument(
        "--dimensione",
        type=int,
        default=DEFAULT_SAMPLE_SIZE,
        metavar="N",
        help=f"numero di documenti per collezione (predefinito: {DEFAULT_SAMPLE_SIZE})",
    )
    parser.add_argument(
        "--sovrascrivi",
        action="store_true",
        help="rigenera i file campione anche se esistono già in sample/",
    )
    args = parser.parse_args()
    if args.dimensione < 1:
        parser.error("--dimensione vuole un numero maggiore di zero")

    out_paths = {name: config.SAMPLE_DIR / f"{name}_sample.jsonl" for name in COLLECTIONS}
    existing = [p.name for p in out_paths.values() if p.exists()]
    if existing and not args.sovrascrivi:
        sys.exit(
            f"In sample/ esistono già: {', '.join(existing)}. "
            "Per rigenerarli usa --sovrascrivi."
        )

    client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")
    db = client[config.MONGO_DB_NAME]

    started = now()
    summary = {
        "eseguito": {"inizio": started, "fine": None},
        "script": "import/04_export_sample.py",
        "database": config.MONGO_DB_NAME,
        "dimensione_richiesta": args.dimensione,
        "formato": "Extended JSON Lines (RELAXED_JSON_OPTIONS)",
        "collezioni": {},
    }

    print(f"Esporto {args.dimensione} documenti casuali per collezione da {config.MONGO_DB_NAME}")
    for name in COLLECTIONS:
        info = export_collection(db[name], out_paths[name], args.dimensione)
        summary["collezioni"][name] = info
        print(
            f"  {name:<10} {info['documenti_esportati']:>5} / {info['documenti_totali_collezione']:>6} "
            f"-> {info['file']} ({info['mb']:.2f} MB)"
        )
        if info["byte"] > GITHUB_WARN_BYTES:
            print(
                f"  Attenzione: {info['file']} supera {GITHUB_WARN_BYTES // (1024**2)} MB "
                "(limite consigliato GitHub: 50 MB)."
            )

    summary["eseguito"]["fine"] = now()
    SUMMARY_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Riepilogo salvato in {SUMMARY_PATH.relative_to(config.BASE_DIR).as_posix()}")


if __name__ == "__main__":
    try:
        main()
    except PyMongoError as error:
        sys.exit(f"Errore di MongoDB: {error}\nMongoDB è avviato? (docker compose up -d mongodb)")
    except (OSError, RuntimeError) as error:
        sys.exit(f"Esportazione interrotta: {error}")