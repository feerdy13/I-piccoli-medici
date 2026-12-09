"""OP8: un cammino minimo tra sponsor entro quattro archi."""
import argparse
import json
import os

from pymongo import MongoClient


def shortest_path(db, start, end):
    if start == end:
        raise ValueError("Specificare due sponsor distinti")
    for sponsor in (start, end):
        if db.sponsors.find_one({"_id": sponsor}, {"_id": 1}) is None:
            raise ValueError(f"Sponsor sconosciuto: {sponsor}")

    # Ogni sponsor intermedio conserva uno studio che lo collega alla partenza.
    bridges = {}
    for study in db.studies.find({"sponsorIds": start}, {"sponsorIds": 1}):
        if end in study["sponsorIds"]:
            return [{"path": [start, study["_id"], end], "edges": 2}]
        for sponsor in study["sponsorIds"]:
            if sponsor != start:
                bridges.setdefault(sponsor, study["_id"])

    for study in db.studies.find({"sponsorIds": end}, {"sponsorIds": 1}):
        for sponsor in study["sponsorIds"]:
            if sponsor in bridges:
                return [{"path": [start, bridges[sponsor], sponsor, study["_id"], end], "edges": 4}]
    return []


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start")
    parser.add_argument("end")
    args = parser.parse_args()
    with MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017")) as client:
        print(json.dumps(shortest_path(client["clinical_trials_db"], args.start, args.end), indent=2))
