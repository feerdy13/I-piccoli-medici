"""Importa in Neo4j il grafo di HW2, leggendo il database MongoDB di HW1 (clinical_trials_db).

Modello del capitolo 2 della relazione:
  (:Studio {nctId, briefTitle, overallStatus, studyFirstPostDate, enrollmentCount, phases})
  (:Centro {centerId, facility, city, state, zip, country, geoPoint})
  (:Sponsor {sponsorId, name, class, nameKey})
  (:TermineMalattia {termine})
  (:Studio)-[:SI_SVOLGE_PRESSO {stato}]->(:Centro)    una per elemento di locations
  (:Sponsor)-[:PARTECIPA_A {ruoli}]->(:Studio)        una per elemento di sponsorIds
  (:Studio)-[:INDICIZZATO_CON]->(:TermineMalattia)    una per elemento di conditionSearchTerms

Lo script lavora in quattro passi:
  1. crea i vincoli di unicità di schema/vincoli.cypher, che servono anche a MERGE e MATCH;
  2. importa sponsor e centri dalle collezioni sponsors e centers;
  3. legge studies una volta e, a blocchi di studi, crea studi, termini e i tre tipi di arco;
  4. confronta i conteggi del grafo con quelli attesi da MongoDB e li stampa (capitolo 3).

Regole della trasformazione:
  - sponsor e centri vengono dalle anagrafiche; le loro copie dentro gli studi si scartano;
  - la data di prima pubblicazione diventa DATE, geoPoint diventa POINT (WGS-84);
  - lo stato della sede e i ruoli dello sponsor diventano proprietà degli archi;
  - phases e enrollmentCount mancano sul nodo quando mancano in MongoDB (anche phases vuoto);
  - ruoli: LEAD_SPONSOR se lo sponsor è leadSponsor, COLLABORATOR se è tra i collaborators,
    come nella pipeline OP5 di HW1; uno sponsor ripetuto nello studio dà un solo arco;
  - gli altri campi degli studi restano solo in MongoDB.
MERGE rende l'import ripetibile: rilanciato sugli stessi dati non crea doppioni.

Prima di lanciarlo servono: le librerie (pip install -r homework2/requirements.txt),
MongoDB con HW1 caricato, Neo4j avviato (servizio neo4j di homework1/docker-compose.yml)
e la password di Neo4j nella variabile NEO4J_PASSWORD (in PowerShell:
$env:NEO4J_PASSWORD = "...").
Variabili facoltative: MONGO_URI (mongodb://localhost:27017), MONGO_DB (clinical_trials_db),
NEO4J_URI (bolt://localhost:7687), NEO4J_USER (neo4j), NEO4J_DATABASE (neo4j).

Come si lancia, dalla radice del repository:
  python homework2/neo4j/import/load_neo4j.py            importa (o completa) il grafo
  python homework2/neo4j/import/load_neo4j.py --svuota   cancella nodi e archi, poi importa
Esce con codice 1 se un conteggio del grafo non coincide con quello atteso.
"""
import argparse
import os
import sys
import time
from datetime import datetime
from pathlib import Path

from neo4j import GraphDatabase
from pymongo import MongoClient
from tqdm import tqdm

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "schema" / "vincoli.cypher"
BATCH_STUDIES = 1000    # studi per transazione
BATCH_REGISTRY = 5000   # sponsor o centri per transazione

LOCATIONS = "protocolSection.contactsLocationsModule.locations"
STUDY_PROJECTION = {
    "sponsorIds": 1,
    "conditionSearchTerms": 1,
    "protocolSection.identificationModule.briefTitle": 1,
    "protocolSection.statusModule.overallStatus": 1,
    "protocolSection.statusModule.studyFirstPostDateStruct.date": 1,
    "protocolSection.designModule.phases": 1,
    "protocolSection.designModule.enrollmentInfo.count": 1,
    f"{LOCATIONS}.centerId": 1,
    f"{LOCATIONS}.status": 1,
    "protocolSection.sponsorCollaboratorsModule.leadSponsor.sponsorId": 1,
    "protocolSection.sponsorCollaboratorsModule.collaborators.sponsorId": 1,
}

Q_SPONSOR = """
UNWIND $righe AS r
MERGE (sp:Sponsor {sponsorId: r.sponsorId})
SET sp.name = r.name, sp.class = r.class, sp.nameKey = r.nameKey
"""

Q_CENTRI = """
UNWIND $righe AS r
MERGE (c:Centro {centerId: r.centerId})
SET c.facility = r.facility, c.city = r.city, c.state = r.state, c.zip = r.zip,
    c.country = r.country,
    c.geoPoint = CASE WHEN r.lon IS NULL THEN null
                      ELSE point({longitude: r.lon, latitude: r.lat}) END
"""

Q_STUDI = """
UNWIND $righe AS r
MERGE (s:Studio {nctId: r.nctId})
SET s.briefTitle = r.briefTitle, s.overallStatus = r.overallStatus,
    s.studyFirstPostDate = r.studyFirstPostDate, s.enrollmentCount = r.enrollmentCount,
    s.phases = r.phases
"""

# Se un codice non esiste nel grafo, MATCH scarta la riga: il confronto finale dei
# conteggi con MongoDB lo segnala.
Q_SEDI = """
UNWIND $righe AS r
MATCH (s:Studio {nctId: r.nctId})
UNWIND r.sedi AS sede
MATCH (c:Centro {centerId: sede.centerId})
MERGE (s)-[p:SI_SVOLGE_PRESSO]->(c)
SET p.stato = sede.stato
"""

Q_PARTECIPAZIONI = """
UNWIND $righe AS r
MATCH (s:Studio {nctId: r.nctId})
UNWIND r.sponsor AS x
MATCH (sp:Sponsor {sponsorId: x.sponsorId})
MERGE (sp)-[p:PARTECIPA_A]->(s)
SET p.ruoli = x.ruoli
"""

Q_TERMINI = """
UNWIND $righe AS r
MATCH (s:Studio {nctId: r.nctId})
UNWIND r.termini AS termine
MERGE (t:TermineMalattia {termine: termine})
MERGE (s)-[:INDICIZZATO_CON]->(t)
"""


def read_statements(path):
    """Istruzioni Cypher di un file: righe di commento tolte, separate da punto e virgola."""
    lines = [line for line in path.read_text(encoding="utf-8").splitlines()
             if not line.strip().startswith("//")]
    return [statement.strip() for statement in "\n".join(lines).split(";") if statement.strip()]


def batches(items, size):
    batch = []
    for item in items:
        batch.append(item)
        if len(batch) == size:
            yield batch
            batch = []
    if batch:
        yield batch


def write_batch(session, query, rows):
    return session.execute_write(lambda tx: tx.run(query, righe=rows).consume())


def sponsor_rows(db):
    for doc in db.sponsors.find({}, {"name": 1, "class": 1, "nameKey": 1}):
        yield {"sponsorId": doc["_id"], "name": doc.get("name"),
               "class": doc.get("class"), "nameKey": doc.get("nameKey")}


def center_rows(db):
    for doc in db.centers.find({}):
        coordinates = (doc.get("geoPoint") or {}).get("coordinates") or [None, None]
        yield {"centerId": doc["_id"], "facility": doc.get("facility"), "city": doc.get("city"),
               "state": doc.get("state"), "zip": doc.get("zip"), "country": doc.get("country"),
               "lon": None if coordinates[0] is None else float(coordinates[0]),
               "lat": None if coordinates[1] is None else float(coordinates[1])}


def study_row(doc):
    """Riga di import di uno studio: proprietà del nodo e liste per i tre tipi di arco."""
    protocol = doc.get("protocolSection", {})
    status = protocol.get("statusModule", {})
    design = protocol.get("designModule", {})
    first_post = status.get("studyFirstPostDateStruct", {}).get("date")
    module = protocol.get("sponsorCollaboratorsModule", {})
    lead = module.get("leadSponsor", {}).get("sponsorId")
    collaborators = {c.get("sponsorId") for c in module.get("collaborators", [])}
    locations = protocol.get("contactsLocationsModule", {}).get("locations", [])
    return {
        "nctId": doc["_id"],
        "briefTitle": protocol.get("identificationModule", {}).get("briefTitle"),
        "overallStatus": status.get("overallStatus"),
        "studyFirstPostDate": first_post.date() if isinstance(first_post, datetime) else None,
        "enrollmentCount": design.get("enrollmentInfo", {}).get("count"),
        "phases": design.get("phases") or None,
        "sedi": [{"centerId": loc["centerId"], "stato": loc.get("status")} for loc in locations],
        "sponsor": [{"sponsorId": key,
                     "ruoli": (["LEAD_SPONSOR"] if key == lead else [])
                              + (["COLLABORATOR"] if key in collaborators else [])}
                    for key in doc.get("sponsorIds", [])],
        "termini": list(doc.get("conditionSearchTerms", [])),
    }


def import_registry(session, name, query, rows, total):
    with tqdm(total=total, desc=name, unit=" nodi") as bar:
        for batch in batches(rows, BATCH_REGISTRY):
            write_batch(session, query, batch)
            bar.update(len(batch))


def import_studies(session, db, expected):
    """Una sola lettura di studies: per ogni blocco, studi e poi i tre tipi di arco."""
    terms = set()
    cursor = db.studies.find({}, STUDY_PROJECTION).batch_size(BATCH_STUDIES)
    with tqdm(total=expected["Studio"], desc="Studio e archi", unit=" studi") as bar:
        for docs in batches(cursor, BATCH_STUDIES):
            rows = [study_row(doc) for doc in docs]
            for row in rows:
                expected["SI_SVOLGE_PRESSO"] += len(row["sedi"])
                expected["PARTECIPA_A"] += len(row["sponsor"])
                expected["INDICIZZATO_CON"] += len(row["termini"])
                terms.update(row["termini"])

            def work(tx):
                for query in (Q_STUDI, Q_SEDI, Q_PARTECIPAZIONI, Q_TERMINI):
                    tx.run(query, righe=rows).consume()

            session.execute_write(work)
            bar.update(len(docs))
    expected["TermineMalattia"] = len(terms)


def graph_counts(session):
    """Conteggi del grafo per label e per tipo di relazione."""
    counts = {}
    for label in ("Studio", "Centro", "Sponsor", "TermineMalattia"):
        counts[label] = session.run(f"MATCH (n:{label}) RETURN count(n) AS n").single()["n"]
    for rel in ("SI_SVOLGE_PRESSO", "PARTECIPA_A", "INDICIZZATO_CON"):
        counts[rel] = session.run(f"MATCH ()-[r:{rel}]->() RETURN count(r) AS n").single()["n"]
    return counts


def main():
    parser = argparse.ArgumentParser(
        description="Importa in Neo4j il grafo di HW2 da MongoDB (HW1).")
    parser.add_argument("--svuota", action="store_true",
                        help="cancella tutti i nodi e gli archi prima di importare")
    args = parser.parse_args()

    password = os.getenv("NEO4J_PASSWORD")
    if not password:
        sys.exit("Imposta NEO4J_PASSWORD con la password di Neo4j (la stessa di NEO4J_AUTH "
                 "in homework1/docker-compose.yml).")
    start = time.perf_counter()
    mongo = MongoClient(os.getenv("MONGO_URI", "mongodb://localhost:27017"),
                        serverSelectionTimeoutMS=5000)
    db = mongo[os.getenv("MONGO_DB", "clinical_trials_db")]
    driver = GraphDatabase.driver(os.getenv("NEO4J_URI", "bolt://localhost:7687"),
                                  auth=(os.getenv("NEO4J_USER", "neo4j"), password))
    try:
        driver.verify_connectivity()
        expected = {name: db[name].count_documents({})
                    for name in ("studies", "centers", "sponsors")}
        if expected["studies"] == 0:
            sys.exit(f"La collezione studies di {db.name} è vuota: carica prima HW1.")
        expected = {"Studio": expected["studies"], "Centro": expected["centers"],
                    "Sponsor": expected["sponsors"], "TermineMalattia": 0,
                    "SI_SVOLGE_PRESSO": 0, "PARTECIPA_A": 0, "INDICIZZATO_CON": 0}

        with driver.session(database=os.getenv("NEO4J_DATABASE", "neo4j")) as session:
            if args.svuota:
                # Prima gli archi, poi i nodi, a blocchi: DETACH DELETE di molti nodi con
                # decine di migliaia di archi supera la memoria per transazione.
                print("Cancello archi e nodi esistenti...")
                session.run("MATCH ()-[r]->() CALL (r) { DELETE r } "
                            "IN TRANSACTIONS OF 10000 ROWS").consume()
                session.run("MATCH (n) CALL (n) { DELETE n } "
                            "IN TRANSACTIONS OF 10000 ROWS").consume()

            # 1. Vincoli di unicità, prima di qualunque nodo
            for statement in read_statements(SCHEMA_FILE):
                session.run(statement).consume()
            session.run("CALL db.awaitIndexes(300)").consume()
            print(f"Vincoli creati da {SCHEMA_FILE.name}")

            # 2. Anagrafiche; 3. studi, termini e archi
            import_registry(session, "Sponsor", Q_SPONSOR, sponsor_rows(db), expected["Sponsor"])
            import_registry(session, "Centro", Q_CENTRI, center_rows(db), expected["Centro"])
            import_studies(session, db, expected)

            # 4. Conteggi del grafo confrontati con MongoDB
            counts = graph_counts(session)
    finally:
        driver.close()
        mongo.close()

    print(f"\n{'Elemento':<20}{'Atteso':>12}{'Nel grafo':>12}")
    for name, value in expected.items():
        mark = "" if counts[name] == value else "   <-- diverso"
        print(f"{name:<20}{value:>12,}{counts[name]:>12,}{mark}".replace(",", "."))
    print(f"\nImport finito in {time.perf_counter() - start:.0f} s")
    if counts != expected:
        sys.exit("Alcuni conteggi non coincidono: controlla i dati o rilancia con --svuota.")


if __name__ == "__main__":
    main()
