"""OP7: studi raggiungibili tramite centri condivisi entro due passaggi."""
import argparse
import json
import os
import sys

from pymongo import MongoClient
from pymongo.errors import PyMongoError

PAGE_SIZE = 20
MODULE = "contactsLocationsModule"
FIELD = f"protocolSection.{MODULE}.locations.centerId"


def centers(study):
    locations = study.get("protocolSection", {}).get(MODULE, {}).get("locations", [])
    return {location["centerId"] for location in locations}


def related_studies(db, nct, page=1):
    if page < 1:
        raise ValueError("Il numero di pagina deve essere positivo")
    start = (page - 1) * PAGE_SIZE
    stop = start + PAGE_SIZE
    projection = {FIELD: 1}
    origin = db.studies.find_one({"_id": nct}, projection)
    if origin is None:
        raise ValueError(f"Studio sconosciuto: {nct}")
    visited = {nct}
    frontier = centers(origin)
    used_centers = set()
    rows = []
    for distance in (1, 2):
        if not frontier:
            break
        used_centers.update(frontier)
        next_centers = set()
        for study in db.studies.find({FIELD: {"$in": sorted(frontier)}}, projection):
            study_id = study["_id"]
            if study_id in visited:
                continue
            visited.add(study_id)
            rows.append({"nct": study_id, "distance": distance})
            if distance == 1:
                next_centers.update(centers(study))
        # I livelli successivi seguono tutte le righe del livello corrente.
        if len(rows) >= stop:
            break
        frontier = next_centers - used_centers
    rows.sort(key=lambda row: (row["distance"], row["nct"]))
    return rows[start:stop]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nct")
    parser.add_argument("--page", type=int, default=1, help="Pagina da 1 in poi (20 studi)")
    args = parser.parse_args()
    if args.page < 1:
        parser.error("--page deve essere almeno 1")
    try:
        with MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017")) as client:
            db = client[os.getenv("MONGO_DB", "clinical_trials_db")]
            print(json.dumps(related_studies(db, args.nct, args.page), indent=2))
    except (PyMongoError, ValueError) as error:
        sys.exit(f"Errore in mongodb/op7.py: {error}")
