"""Carica gli studi puliti in MongoDB, nelle tre collezioni del modello: studies, centers e sponsors.

Lo script realizza il modello descritto nella relazione (capitolo 3) e rispetta i validatori
$jsonSchema della cartella schema/ (capitolo 4). Lavora in sei passi:
  1. controlla che ci siano il file pulito e i tre validatori, e che MongoDB risponda;
  2. prima lettura del file: raccoglie tutti gli sponsor e tutti i centri clinici e, quando
     lo stesso sponsor o centro compare con valori diversi, sceglie quelli da tenere;
  3. crea da capo le tre collezioni con i validatori attivi (strict, error), prima di
     inserire qualunque documento, e controlla che siano davvero attivi;
  4. inserisce le anagrafiche: prima gli sponsor, poi i centri;
  5. seconda lettura del file: trasforma ogni studio e lo inserisce, a blocchi di 1.000;
  6. controlla il risultato e scrive il rapporto sul caricamento.

Regole della trasformazione (le stesse della sezione "Trasformazione nelle tre collezioni"
del README):
  - sponsor: uno per ogni nameKey, che è anche il suo _id. Il nome è la variante più
    frequente; la classe è la più frequente, ma UNKNOWN vale solo se non c'è un'altra classe;
  - centri: l'_id è nome|città|paese, normalizzati con la stessa funzione di nameKey. Per i
    nomi generici, che finiscono con "Site" (per esempio "Research Site"), si aggiunge il
    codice postale. Le sedi senza nome diventano centri a parte, con _id codice NCT|città|paese.
    Per ogni campo il centro tiene il valore più frequente tra le sue sedi;
  - studi: l'_id è il codice NCT. Sponsor e centri diventano copie sintetiche delle anagrafiche:
    codice, nome e classe per gli sponsor; codice, nome, città, paese e stato della
    partecipazione per i centri. Se lo stesso centro compare più volte nello stesso studio,
    resta una sola partecipazione: la prima con uno stato dichiarato, altrimenti la prima.
    Lo stato mancante diventa NOT_REPORTED. Gli studi senza centri ricevono una lista vuota;
  - campi derivati: sponsorIds (codici di sponsor principale e collaboratori, senza doppioni)
    e conditionSearchTerms (condizioni, termini MeSH e antenati, in minuscolo e con gli spazi
    uniformati, senza doppioni);
  - date: 02_clean.py le ha scritte come {"$date": ...}; bson.json_util.loads le trasforma in
    date BSON vere.
Tutto il resto dello studio resta come l'ha lasciato 02_clean.py.

Lo script non crea indici, oltre a quello automatico su _id: gli indici si creano dopo,
misurando con explain() le query prima e dopo (capitolo 6).

Legge:   data/processed/mongo/clinicaltrials_clean.jsonl
         schema/studies.validator.json, schema/centers.validator.json, schema/sponsors.validator.json
Scrive:  le collezioni studies, centers e sponsors del database clinical_trials_db
         import/report_caricamento.json   numeri del caricamento, rifiuti e controlli finali

Prima di lanciarlo servono: le librerie (pip install -r requirements.txt), MongoDB avviato
(docker compose up -d mongodb) e il file pulito (python import/02_clean.py).

Come si lancia, dalla radice del progetto:
  python import/03_load_mongo.py                 carica tutto in clinical_trials_db
  python import/03_load_mongo.py --sovrascrivi   cancella le tre collezioni e ricarica tutto
  python import/03_load_mongo.py --prova 2000    prova veloce sui primi 2.000 studi, nel database
                                                 clinical_trials_db_prova; il rapporto va in data/prova/
"""
import argparse
import importlib
import json
import sys
from collections import Counter
from datetime import datetime

import bson
from bson import json_util
from pymongo import MongoClient
from pymongo.errors import BulkWriteError, PyMongoError

import config

# I nomi si normalizzano con la stessa funzione che 02_clean.py usa per nameKey, così le
# regole restano identiche. Il nome del file inizia con una cifra: si importa con importlib.
name_key = importlib.import_module("02_clean").name_key

# Collezioni del modello, nell'ordine di inserimento: prima le anagrafiche, poi gli studi
COLLECTIONS = ("sponsors", "centers", "studies")

BATCH_SIZE = 1000                 # documenti inviati a MongoDB con ogni insert_many
MAX_BSON_SIZE = 16 * 1024 * 1024  # limite di MongoDB per un singolo documento: 16 MB
MAX_EXAMPLES = 20                 # documenti rifiutati descritti per esteso nel rapporto
NOT_REPORTED = "NOT_REPORTED"     # stato di una partecipazione che la fonte non riporta
UNKNOWN = "UNKNOWN"               # classe che la fonte dà agli enti che non ha riconosciuto

CENTER_FIELDS = ("facility", "city", "state", "zip", "country")   # anagrafica di un centro
COPY_FIELDS = ("facility", "city", "country")                     # campi copiati negli studi
LOCATIONS = "protocolSection.contactsLocationsModule.locations"   # partecipazioni dei centri


def now():
    """Data e ora attuali con il fuso orario, per esempio 2026-12-01T15:20:26+01:00."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def read_studies(parse, limit=None):
    """Legge il file pulito uno studio (una riga) alla volta, senza caricarlo tutto in memoria."""
    count = 0
    with open(config.CLEAN_STUDIES_JSONL, encoding="utf-8") as source:
        for line in source:
            if not line.strip():
                continue
            if limit is not None and count >= limit:
                break
            count += 1
            if count % 20000 == 0:
                print(f"  studi letti: {count}", end="\r", flush=True)
            yield parse(line)
    print(f"  studi letti: {count}")


# ======================= A. Codici di sponsor e centri =======================

def normalize(value):
    """Normalizza un testo come nameKey; se il testo manca restituisce una stringa vuota."""
    if isinstance(value, str) and value.strip():
        return name_key(value)
    return ""


def sponsor_key(organization, nct_id):
    """Codice di uno sponsor o collaboratore: il suo nameKey, scritto da 02_clean.py."""
    name = organization.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError(f"{nct_id}: sponsor o collaboratore senza nome")
    # nameKey c'è sempre; se mancasse, lo si ricalcola con la stessa funzione
    return organization.get("nameKey") or name_key(name)


def center_key(location, nct_id):
    """Codice di un centro: nome|città|paese normalizzati, con le due eccezioni del README."""
    name = normalize(location.get("facility"))
    city = normalize(location.get("city"))
    country = normalize(location.get("country"))

    # Sede senza nome: non si può riconoscere negli altri studi, quindi diventa un centro a parte
    if not name:
        return f"{normalize(nct_id)}|{city}|{country}"

    # Nome generico come "Research Site": centri diversi della stessa città avrebbero la
    # stessa chiave, quindi si aggiunge il codice postale, se c'è
    key = f"{name}|{city}|{country}"
    zip_code = normalize(location.get("zip"))
    if name.endswith("site") and zip_code:
        key += f"|{zip_code}"
    return key


def organizations(protocol, nct_id):
    """Sponsor principale e collaboratori di uno studio, in quest'ordine."""
    module = protocol.get("sponsorCollaboratorsModule", {})
    if not module.get("leadSponsor"):
        raise ValueError(f"{nct_id}: manca lo sponsor principale")
    return [module["leadSponsor"]] + module.get("collaborators", [])


def locations(protocol):
    """Sedi (centri clinici) di uno studio; lista vuota se lo studio non ne ha."""
    return protocol.get("contactsLocationsModule", {}).get("locations", [])


# ======================= B. Anagrafiche (prima lettura) =======================

def collect_registries(studies, stats):
    """Prima lettura: per ogni sponsor e centro conta quante volte compare ogni valore.

    Per ogni codice si tiene un Counter con chiavi (campo, valore): per esempio lo sponsor
    "incyte" ha ("name", "Incyte Corporation") -> 301 e ("name", "Incyte, Inc") -> 1.
    """
    sponsors, centers = {}, {}
    for study in studies:
        protocol = study["protocolSection"]
        nct_id = protocol["identificationModule"]["nctId"]

        for organization in organizations(protocol, nct_id):
            values = sponsors.setdefault(sponsor_key(organization, nct_id), Counter())
            values[("name", organization["name"])] += 1
            if organization.get("class"):
                values[("class", organization["class"])] += 1

        for location in locations(protocol):
            values = centers.setdefault(center_key(location, nct_id), Counter())
            if not normalize(location.get("facility")):
                stats["sedi senza nome, diventate centri a parte"] += 1
            for field in CENTER_FIELDS:
                value = location.get(field)
                if isinstance(value, str) and value.strip():
                    values[(field, value)] += 1
            # Le coordinate diventano una tupla, perché un Counter vuole valori non modificabili
            if location.get("geoPoint"):
                values[("geoPoint", tuple(location["geoPoint"]["coordinates"]))] += 1
    return sponsors, centers


def most_frequent(values, field, skip=None):
    """Valore più frequente di un campo; a parità vince quello comparso per primo."""
    best, best_count = None, 0
    for (name, value), count in values.items():
        if name == field and value != skip and count > best_count:
            best, best_count = value, count
    return best


def distinct(values, field):
    """Quanti valori diversi ha un campo (per esempio quante grafie del nome)."""
    return sum(1 for name, _ in values if name == field)


def build_sponsor(key, values):
    """Documento di sponsors: nome più frequente, classe più frequente (UNKNOWN solo se unica)."""
    sponsor_class = most_frequent(values, "class", skip=UNKNOWN) or most_frequent(values, "class")
    return {"_id": key, "name": most_frequent(values, "name"), "class": sponsor_class, "nameKey": key}


def build_center(key, values):
    """Documento di centers: per ogni campo, il valore più frequente tra le sedi del centro."""
    center = {"_id": key}
    for field in CENTER_FIELDS:
        value = most_frequent(values, field)
        if value is not None:
            center[field] = value
    point = most_frequent(values, "geoPoint")
    if point is not None:
        center["geoPoint"] = {"type": "Point", "coordinates": list(point)}
    return center


# ======================= C. Studi (seconda lettura) =======================

def sponsor_copy(key, sponsors):
    """Copia sintetica di uno sponsor dentro lo studio: codice, nome e classe dell'anagrafica."""
    sponsor = sponsors[key]
    return {"sponsorId": key, "name": sponsor["name"], "class": sponsor["class"]}


def center_copy(key, centers, status):
    """Copia sintetica di un centro dentro lo studio: codice, nome, città, paese e stato."""
    center = centers[key]
    copy = {"centerId": key}
    copy.update({field: center[field] for field in COPY_FIELDS if field in center})
    copy["status"] = status
    return copy


def search_terms(study):
    """conditionSearchTerms: condizioni, termini MeSH e antenati, normalizzati e senza doppioni."""
    terms = list(study["protocolSection"].get("conditionsModule", {}).get("conditions", []))
    browse = study.get("derivedSection", {}).get("conditionBrowseModule", {})
    terms += [item.get("term") for item in browse.get("meshes", []) + browse.get("ancestors", [])]
    # Minuscolo e un solo spazio tra le parole; dict.fromkeys toglie i doppioni senza cambiare l'ordine
    normalized = [" ".join(term.split()).lower() for term in terms if isinstance(term, str) and term.strip()]
    return list(dict.fromkeys(normalized))


def build_study(study, centers, sponsors, stats):
    """Trasforma uno studio pulito nel documento della collezione studies."""
    stats["studi trasformati"] += 1
    protocol = study["protocolSection"]
    nct_id = protocol["identificationModule"]["nctId"]

    # Sponsor principale e collaboratori diventano copie dell'anagrafica.
    # I codici si calcolano prima di sostituire gli oggetti originali.
    sponsor_ids = [sponsor_key(organization, nct_id) for organization in organizations(protocol, nct_id)]
    module = protocol["sponsorCollaboratorsModule"]
    module["leadSponsor"] = sponsor_copy(sponsor_ids[0], sponsors)
    if "collaborators" in module:
        module["collaborators"] = [sponsor_copy(key, sponsors) for key in sponsor_ids[1:]]

    # Centri: una sola partecipazione per centro, nell'ordine in cui compaiono nella fonte
    contacts = protocol.setdefault("contactsLocationsModule", {})
    if not contacts.get("locations"):
        stats["studi senza centri, con lista vuota aggiunta"] += 1
    participations = {}
    for location in contacts.get("locations", []):
        key = center_key(location, nct_id)
        status = location.get("status") or NOT_REPORTED
        if key not in participations:
            participations[key] = center_copy(key, centers, status)
            continue
        # Lo stesso centro compare di nuovo: resta la prima partecipazione con uno stato dichiarato
        stats["partecipazioni unite (stesso centro ripetuto nello studio)"] += 1
        if participations[key]["status"] == NOT_REPORTED:
            participations[key]["status"] = status
    contacts["locations"] = list(participations.values())
    stats["partecipazioni senza stato (NOT_REPORTED)"] += sum(
        1 for participation in contacts["locations"] if participation["status"] == NOT_REPORTED)

    # Campi derivati, subito dopo _id come nell'esempio del capitolo 3; poi tutto lo studio
    terms = search_terms(study)
    if not terms:
        stats["studi senza termini di ricerca delle malattie"] += 1
    return {"_id": nct_id, "sponsorIds": list(dict.fromkeys(sponsor_ids)),
            "conditionSearchTerms": terms, **study}


# ======================= D. Database, inserimento e controlli =======================

def load_validators():
    """Legge i tre validatori prima di toccare il database: se ne manca uno, non si cancella niente."""
    validators = {}
    for name in COLLECTIONS:
        path = config.SCHEMA_DIR / f"{name}.validator.json"
        validator = json.loads(path.read_text(encoding="utf-8"))
        if validator.get("$jsonSchema", {}).get("bsonType") != "object":
            raise ValueError(f"validatore non valido: {path}")
        validators[name] = validator
    return validators


def create_collections(db, validators):
    """Crea da capo le tre collezioni con i validatori attivi e controlla che lo siano davvero."""
    for name in COLLECTIONS:
        db.drop_collection(name)
        # strict: si controllano tutti gli inserimenti e gli aggiornamenti;
        # error: un documento che non rispetta il validatore viene rifiutato
        db.create_collection(name, validator=validators[name],
                             validationLevel="strict", validationAction="error")
        options = next(db.list_collections(filter={"name": name}))["options"]
        if (options.get("validationLevel") != "strict" or options.get("validationAction") != "error"
                or "$jsonSchema" not in options.get("validator", {})):
            raise RuntimeError(f"il validatore di {name} non risulta attivo")
        print(f"  validatore attivo: {db.name}.{name} (strict, error)")


def record_rejection(report, collection, document_id, code, message, details):
    """Conta un documento rifiutato e, per i primi, ne salva il motivo nel rapporto."""
    report["documenti_rifiutati"][collection] += 1
    if len(report["esempi_di_rifiuti"]) < MAX_EXAMPLES:
        report["esempi_di_rifiuti"].append({"collezione": collection, "_id": document_id,
                                            "codice": code, "messaggio": message, "dettagli": details})


def send_batch(collection, batch, report):
    """Un insert_many non ordinato: se un documento viene rifiutato, gli altri entrano comunque."""
    try:
        result = collection.insert_many(batch, ordered=False)
        report["documenti_caricati"][collection.name] += len(result.inserted_ids)
    except BulkWriteError as error:
        report["documenti_caricati"][collection.name] += error.details.get("nInserted", 0)
        for failure in error.details.get("writeErrors", []):
            record_rejection(report, collection.name, batch[failure["index"]]["_id"],
                             failure.get("code"), failure.get("errmsg"), failure.get("errInfo"))


def insert_documents(collection, documents, report):
    """Inserisce i documenti a blocchi di BATCH_SIZE e annota il documento più grande."""
    batch = []
    for document in documents:
        size = len(bson.encode(document))
        largest = report["dimensione_massima_bson"].get(collection.name)
        if largest is None or size > largest["byte"]:
            report["dimensione_massima_bson"][collection.name] = {"_id": document["_id"], "byte": size}
        # Un documento oltre i 16 MB farebbe fallire l'inserimento: lo si segnala e si va avanti
        if size > MAX_BSON_SIZE:
            record_rejection(report, collection.name, document["_id"], None,
                             "documento oltre il limite di 16 MB", None)
            continue
        batch.append(document)
        if len(batch) == BATCH_SIZE:
            send_batch(collection, batch, report)
            batch = []
    if batch:
        send_batch(collection, batch, report)


def count_matches(collection, pipeline):
    """Numero di risultati di una pipeline di aggregation."""
    result = list(collection.aggregate(pipeline + [{"$count": "n"}], allowDiskUse=True))
    return result[0]["n"] if result else 0


def final_checks(db):
    """Controlli che i validatori non possono fare, perché guardano un documento alla volta."""
    center_ids = {"$ifNull": [f"${LOCATIONS}.centerId", []]}
    lead_id = "$protocolSection.sponsorCollaboratorsModule.leadSponsor.sponsorId"
    collaborator_ids = {"$ifNull": ["$protocolSection.sponsorCollaboratorsModule.collaborators.sponsorId", []]}
    not_found = {"$match": {"trovati": {"$size": 0}}}
    return {
        # Ogni centro citato da uno studio deve esistere in centers
        "riferimenti a centri mancanti": count_matches(db.studies, [
            {"$unwind": f"${LOCATIONS}"},
            {"$group": {"_id": f"${LOCATIONS}.centerId"}},
            {"$lookup": {"from": "centers", "localField": "_id", "foreignField": "_id", "as": "trovati"}},
            not_found]),
        # Ogni sponsor citato da uno studio deve esistere in sponsors
        "riferimenti a sponsor mancanti": count_matches(db.studies, [
            {"$unwind": "$sponsorIds"},
            {"$group": {"_id": "$sponsorIds"}},
            {"$lookup": {"from": "sponsors", "localField": "_id", "foreignField": "_id", "as": "trovati"}},
            not_found]),
        # sponsorIds deve contenere esattamente i codici di sponsor principale e collaboratori
        "studi con sponsorIds diverso da sponsor e collaboratori": count_matches(db.studies, [
            {"$match": {"$expr": {"$not": [{"$setEquals": [
                "$sponsorIds", {"$setUnion": [[lead_id], collaborator_ids]}]}]}}}]),
        # In ogni studio un centro deve comparire una sola volta
        "studi con lo stesso centro ripetuto": count_matches(db.studies, [
            {"$match": {"$expr": {"$ne": [{"$size": center_ids},
                                          {"$size": {"$setUnion": [center_ids, []]}}]}}}]),
    }


# ======================= Programma principale =======================

def main():
    # Opzioni della riga di comando. Senza opzioni lo script carica tutto in clinical_trials_db.
    parser = argparse.ArgumentParser(description="Carica gli studi puliti in MongoDB (studies, centers, sponsors).")
    parser.add_argument("--prova", type=int, metavar="N",
                        help="prova veloce: carica solo i primi N studi, nel database di prova")
    parser.add_argument("--sovrascrivi", action="store_true",
                        help="cancella e ricarica le tre collezioni anche se contengono già dati")
    args = parser.parse_args()
    if args.prova is not None and args.prova < 1:
        parser.error("--prova vuole un numero di studi maggiore di zero")
    is_test = args.prova is not None

    # Dove caricare: la prova va in un database a parte e il suo rapporto in data/prova/,
    # così non tocca il database vero e non finisce su Git
    db_name = config.MONGO_DB_NAME + ("_prova" if is_test else "")
    report_path = (config.TEST_DIR / "report_caricamento_prova.json" if is_test
                   else config.IMPORT_DIR / "report_caricamento.json")

    # 1. Controlli iniziali: il file pulito, i validatori e MongoDB
    if not config.CLEAN_STUDIES_JSONL.exists():
        sys.exit(f"Manca {config.CLEAN_STUDIES_JSONL}: lancia prima import/02_clean.py")
    validators = load_validators()
    client = MongoClient(config.MONGO_URI, serverSelectionTimeoutMS=5000)
    client.admin.command("ping")
    db = client[db_name]

    # Il database vero non si cancella per sbaglio: se contiene già dati serve --sovrascrivi
    filled = [name for name in COLLECTIONS if db[name].estimated_document_count() > 0]
    if filled and not is_test and not args.sovrascrivi:
        sys.exit(f"Il database {db_name} contiene già dati ({', '.join(filled)}). "
                 "Per cancellarli e ricaricare tutto da capo usa --sovrascrivi.")

    started = now()
    stats = Counter()

    # 2. Prima lettura: anagrafiche di sponsor e centri, con i valori da tenere
    print("Prima lettura: raccolgo sponsor e centri clinici")
    sponsor_values, center_values = collect_registries(read_studies(json.loads, args.prova), stats)
    sponsors = {key: build_sponsor(key, values) for key, values in sponsor_values.items()}
    centers = {key: build_center(key, values) for key, values in center_values.items()}
    stats["sponsor con più grafie del nome (tenuta la più frequente)"] = sum(
        1 for values in sponsor_values.values() if distinct(values, "name") > 1)
    stats["sponsor con più classi (tenuta la più frequente, UNKNOWN solo se unica)"] = sum(
        1 for values in sponsor_values.values() if distinct(values, "class") > 1)
    stats["centri con valori diversi tra le sedi (tenuto il più frequente)"] = sum(
        1 for values in center_values.values() if any(distinct(values, field) > 1
                                                      for field in CENTER_FIELDS + ("geoPoint",)))
    stats["centri con nome generico, distinti dal codice postale"] = sum(
        1 for key in centers if key.count("|") == 3)
    del sponsor_values, center_values  # i contatori non servono più: si libera la memoria

    # 3. Collezioni nuove con i validatori attivi, prima di inserire qualunque documento
    print(f"Preparo il database {db_name}")
    create_collections(db, validators)

    report = {
        "eseguito": {"inizio": started, "fine": None},
        "script": "import/03_load_mongo.py",
        "file_letto": config.CLEAN_STUDIES_JSONL.relative_to(config.BASE_DIR).as_posix(),
        "database": db_name,
        "prova": args.prova,
        "studi_letti": None,
        "documenti_caricati": Counter({name: 0 for name in COLLECTIONS}),
        "documenti_rifiutati": Counter({name: 0 for name in COLLECTIONS}),
        "documenti_nel_database": None,
        "trasformazioni": None,
        "controlli": None,
        "dimensione_massima_bson": {},
        "esempi_di_rifiuti": [],
        "esito": None,
    }

    # 4. Anagrafiche, prima degli studi che le citano
    print(f"Inserisco {len(sponsors)} sponsor e {len(centers)} centri")
    insert_documents(db.sponsors, sponsors.values(), report)
    insert_documents(db.centers, centers.values(), report)

    # 5. Seconda lettura: ogni studio viene trasformato e inserito
    print("Seconda lettura: trasformo e inserisco gli studi")
    studies = (build_study(study, centers, sponsors, stats)
               for study in read_studies(json_util.loads, args.prova))
    insert_documents(db.studies, studies, report)

    # 6. Controlli finali: il caricamento è riuscito solo se non manca niente
    print("Controlli finali")
    report["studi_letti"] = stats.pop("studi trasformati", 0)
    report["documenti_nel_database"] = {name: db[name].count_documents({}) for name in COLLECTIONS}
    report["trasformazioni"] = dict(stats)
    report["controlli"] = final_checks(db)
    expected = {"sponsors": len(sponsors), "centers": len(centers), "studies": report["studi_letti"]}
    ok = (report["documenti_nel_database"] == expected
          and sum(report["documenti_rifiutati"].values()) == 0
          and not any(report["controlli"].values()))
    report["esito"] = "ok" if ok else "da controllare"
    report["eseguito"]["fine"] = now()

    # Rapporto su file; default=str serve per le date dentro i dettagli dei rifiuti
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    # Riepilogo a video
    print(f"Documenti nel database {db_name}:")
    for name in COLLECTIONS:
        print(f"  {report['documenti_nel_database'][name]:>9}  {name} "
              f"(attesi {expected[name]}, rifiutati {report['documenti_rifiutati'][name]})")
    print("Trasformazioni:")
    for kind, number in report["trasformazioni"].items():
        print(f"  {number:>9}  {kind}")
    print("Controlli (devono essere tutti 0):")
    for kind, number in report["controlli"].items():
        print(f"  {number:>9}  {kind}")
    print(f"Esito: {report['esito']}. Rapporto: {report_path}")
    if not ok:
        sys.exit(1)


if __name__ == "__main__":
    try:
        main()
    except PyMongoError as error:
        sys.exit(f"Errore di MongoDB: {error}\nMongoDB è avviato? (docker compose up -d mongodb)")
    except (OSError, ValueError, RuntimeError) as error:
        # Problemi previsti (file mancante, dato inatteso, validatore non attivo): messaggio
        # breve. Gli errori imprevisti mostrano invece il traceback completo.
        sys.exit(f"Caricamento interrotto: {error}")
