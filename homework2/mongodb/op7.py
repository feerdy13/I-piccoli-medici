"""OP7: studi raggiungibili tramite centri condivisi entro due passaggi."""
import argparse
import json
import os

from pymongo import MongoClient

MODULE = "contactsLocationsModule"
FIELD = f"protocolSection.{MODULE}.locations.centerId"


def centers(study):
    locations = study.get("protocolSection", {}).get(MODULE, {}).get("locations", [])
    return {location["centerId"] for location in locations}


def related_studies(db, nct):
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
        frontier = next_centers - used_centers
    return sorted(rows, key=lambda row: (row["distance"], row["nct"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("nct")
    args = parser.parse_args()
    with MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017")) as client:
        print(json.dumps(related_studies(client["clinical_trials_db"], args.nct), indent=2))
