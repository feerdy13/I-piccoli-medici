"""Pulisce gli studi scaricati da ClinicalTrials.gov e li prepara per MongoDB.

Lo script legge i dati grezzi, senza modificarli, e ne scrive una copia pulita.
Fa due lavori.

A. Toglie i dati personali.
   Nel registro non ci sono dati dei singoli pazienti: ci sono solo conteggi e statistiche
   di gruppo. I dati personali riguardano chi conduce gli studi: nomi, email e telefoni di
   ricercatori e persone di contatto. Da ogni studio toglie:
     1. i contatti generali dello studio (nome, telefono, email);
     2. i contatti dei singoli centri clinici (nome, telefono, email);
     3. il nome dei responsabili scientifici: restano il ruolo e l'ente di appartenenza;
     4. nome e qualifica del ricercatore responsabile: restano il tipo e l'ente di appartenenza;
     5. il referente per i risultati (nome, telefono, email);
     6. la nota sul responsabile degli eventi non pubblicati, che è un testo libero con nomi;
     7. i nomi delle persone registrate come sponsor, collaboratori o ente dello studio:
        sostituiti con un codice. Una persona si riconosce dalla classe INDIV oppure, se è
        registrata come ente, da un titolo come "Dr.", "MD" o "PhD";
     8. gli indirizzi email scritti dentro i testi: sostituiti con "[email rimossa]".
   Non riesce a togliere:
     - i nomi di persona scritti dentro i testi liberi (descrizioni, criteri di inclusione,
       citazioni degli articoli), perché non si riconoscono in automatico;
     - i nomi di persone registrate come ente senza nessun titolo (per esempio "Mario Rossi"
       con classe OTHER), perché non si distinguono dal nome di un ente;
     - i nomi di persona che compaiono dopo il nome di un ente (per esempio "Liver Clinic
       Prof Ali Sulaiman"), perché sono nomi di attività o di reparti.

B. Corregge i dati e ne controlla la qualità.
     9. date: le scrive come date vere per MongoDB. Quelle con solo anno e mese prendono
        il giorno 1 e vengono segnate; quelle impossibili (prima del 1950 o dopo il 2100)
        vengono tolte;
    10. età: aggiunge l'età minima e massima come numero di anni ("6 Months" diventa 0.5);
    11. partecipanti: segna come sospetti gli studi con più di 100.000 partecipanti;
    12. enti: aggiunge a sponsor e collaboratori un nome uniformato, così le varianti dello
        stesso ente ("Celgene" e "Celgene Corporation") diventano uguali;
    13. centri clinici: toglie i centri ripetuti nello stesso studio e scrive le coordinate
        nel formato richiesto dall'indice geografico di MongoDB; toglie le coordinate non valide;
    14. possibili studi doppi: li cerca e li elenca, ma non li cancella.
   I casi dubbi non vengono corretti a caso: vengono elencati nel rapporto sulla pulizia,
   per controllarli a mano.

Legge:   data/raw/clinicaltrials_raw.jsonl
Scrive:  data/processed/mongo/clinicaltrials_clean.jsonl   gli studi puliti, uno per riga
         import/report_pulizia.json                        cosa è stato tolto o corretto, e i casi da controllare

Come si lancia, dalla radice del progetto:
  python import/02_clean.py
"""
import json
import re
import sys
import unicodedata
from collections import Counter, defaultdict
from datetime import datetime

import config

# File prodotti: gli studi puliti, uno per riga, e il rapporto sulla pulizia
CLEAN_STUDIES_JSONL = config.CLEAN_STUDIES_JSONL
CLEANING_REPORT = config.CLEANING_REPORT

# Riconosce un indirizzo email dentro un testo, per esempio mario.rossi@ospedale.it
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EMAIL_MASK = "[email rimossa]"

# Persone registrate come ente. Il nome di una persona di solito contiene un titolo:
# "Dr." (dottore), "Prof." (professore), "MD" (medico), "PhD" (dottorato) e simili.
PERSON_TITLE = re.compile(
    r"\b(m\.?\s?d|ph\.?\s?d|dr|prof|mbbs|pharm\.?\s?d|dds|dmd|mph|msc|frcs|frcp|rn|bsn|dnp|mba|dsc)\b\.?",
    re.IGNORECASE)
# Però anche molti enti hanno un titolo nel nome, perché sono intitolati a una persona:
# "Dr. Soetomo General Hospital", "M.D. Anderson Cancer Center", "Dr. Reddy's Laboratories".
# Per riconoscerli si cercano le parole tipiche degli enti, anche in altre lingue
# (hastane = ospedale in turco, rumah sakit = ospedale in indonesiano) e le forme giuridiche.
INSTITUTION_WORD = re.compile(
    r"hospit|hopit|ospedal|krankenhaus|klinik|clinic|clinique|policlinic|sanatori|"
    r"universit|college|school|facult|institut|istitut|academ|"
    r"cent(er|re|ro)|laborat|labor\b|\blab\b|pharm|biotech|therapeut|medic|health|\bsante\b|"
    r"foundation|fundac|fondazion|stiftung|association|societ|network|group|"
    r"minist|department|organi[sz]ation|trust|council|agency|office|"
    r"research|science|surgery|\bcare\b|hastane|rumah sakit|\brsu?p?d?\b|azienda|irccs|praxis|cabinet|"
    r"\b(inc|ltd|llc|gmbh|corp|corporation|company|co|plc|sa|ag|kg|srl|spa|bv|nv|ab|as|oy|"
    r"sl|sas|sarl|pc|pllc|ltda|bhd)\b",
    re.IGNORECASE)
# La prima parte del nome è quella prima di una virgola, un punto e virgola, una parentesi,
# una barra o un trattino: in "Prof. Ana Rossi, University of Zagreb" è "Prof. Ana Rossi"
NAME_PARTS = re.compile(r"[,;()\[\]/]|\s[-–]\s")

# Date: riconosce "2023-05-10", "2023-05" e "2023". Sono accettati solo gli anni dal 1950
# al 2100: fuori da questo intervallo una data è certamente sbagliata (per esempio uno
# studio che inizia nel 1916).
DATE = re.compile(r"(\d{4})(?:-(\d{2}))?(?:-(\d{2}))?")
MIN_YEAR, MAX_YEAR = 1950, 2100

# Età: riconosce testi come "18 Years" o "6 Months", al singolare o al plurale,
# e dice quanti anni vale ogni unità di misura
AGE = re.compile(r"(\d+(?:\.\d+)?) (Year|Month|Week|Day|Hour|Minute)s?")
YEARS_PER_UNIT = {
    "Year": 1,
    "Month": 1 / 12,
    "Week": 7 / 365.25,
    "Day": 1 / 365.25,
    "Hour": 1 / (365.25 * 24),
    "Minute": 1 / (365.25 * 24 * 60),
}

# Partecipanti: sopra questa soglia, scelta da noi, il numero va controllato a mano.
# Alcuni valori sono veri (campagne di vaccinazione con milioni di persone), altri no
# (uno studio di laboratorio che dichiara 12 milioni di partecipanti).
SUSPICIOUS_ENROLLMENT = 100_000

# Parole che indicano la forma giuridica di un ente. Vengono tolte dalla fine del nome
# per riconoscere le varianti dello stesso ente: "Celgene Corporation" -> "celgene".
LEGAL_SUFFIXES = {"inc", "incorporated", "ltd", "limited", "llc", "co", "corp", "corporation",
                  "gmbh", "plc", "sa", "ag", "srl", "spa", "bv", "nv"}

# Codici interni troppo generici per riconoscere uno studio doppio
GENERIC_INTERNAL_IDS = {"", "na", "n/a", "none", "nil", "0", "1", "01", "001"}

# Contatori per il rapporto: quanti dati di ogni tipo sono stati tolti o corretti
removed = Counter()   # dati personali tolti
fixed = Counter()     # correzioni di qualità

# Casi da controllare a mano, divisi per tipo di problema
to_check = defaultdict(list)

# Codice assegnato a ogni persona registrata come sponsor: nome uniformato -> "Persona 1",
# "Persona 2"...
person_codes = {}

# Per ogni nome uniformato, i nomi originali trovati e il numero di studi in cui compare
name_variants = defaultdict(set)
name_studies = Counter()

# Per trovare i possibili studi doppi: codici NCT raggruppati per (ente, codice interno)
# e per (ente, titolo)
by_internal_id = defaultdict(list)
by_title = defaultdict(list)


def now():
    """Data e ora attuali con il fuso orario, per esempio 2026-11-18T15:20:26+01:00."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def to_ascii(text):
    """Toglie gli accenti da un testo: "İstinye Üniversitesi" -> "Istinye Universitesi"."""
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


# ======================= A. Dati personali =======================

def person_code(name):
    """Restituisce il codice che sostituisce il nome di una persona."""
    # La stessa persona riceve sempre lo stesso codice: si vede ancora che due studi
    # hanno lo stesso sponsor, ma dal codice non si può risalire al nome.
    # Il confronto si fa sul nome uniformato (vedi name_key), così "James Tarbox, MD"
    # e "James Tarbox MD" ricevono lo stesso codice.
    key = name_key(name)
    if key not in person_codes:
        person_codes[key] = f"Persona {len(person_codes) + 1}"
    return person_codes[key]


def looks_like_person(name):
    """Dice se il nome di un ente è in realtà il nome di una persona."""
    text = to_ascii(name)
    # Senza un titolo ("Dr.", "MD", "PhD"...) non si può dire che sia una persona
    if not PERSON_TITLE.search(text):
        return False
    # Si guarda la prima parte del nome, senza i titoli: se contiene una parola da ente
    # ("Hospital", "University", "GmbH"...) è un ente intitolato a una persona.
    # Esempi: "Anna Stanhewicz, PhD"        -> prima parte "Anna Stanhewicz"   -> persona
    #         "Dr. Soetomo General Hospital" -> contiene "Hospital"              -> ente
    first_part = PERSON_TITLE.sub(" ", NAME_PARTS.split(text)[0])
    return not INSTITUTION_WORD.search(first_part)


def remove_personal_data(study):
    """Toglie i dati personali da uno studio, modificando direttamente il dizionario."""
    protocol = study.get("protocolSection", {})
    contacts = protocol.get("contactsLocationsModule", {})
    sponsors = protocol.get("sponsorCollaboratorsModule", {})

    # 1. Contatti generali dello studio: nome, ruolo, telefono ed email. Si toglie tutto.
    removed["contatti generali dello studio"] += len(contacts.pop("centralContacts", []))

    # 2. Contatti dei centri clinici. Del centro restano nome, città, paese e coordinate.
    for location in contacts.get("locations", []):
        removed["contatti dei centri clinici"] += len(location.pop("contacts", []))

    # 3. Responsabili scientifici: si toglie il nome, restano ruolo ed ente di appartenenza
    for official in contacts.get("overallOfficials", []):
        if official.pop("name", None):
            removed["nomi dei responsabili scientifici"] += 1

    # 4. Ricercatore responsabile: si tolgono nome e qualifica (oldNameTitle è il vecchio
    #    formato dello stesso dato). Restano il tipo di responsabile e l'ente di appartenenza.
    party = sponsors.get("responsibleParty", {})
    for field in ("investigatorFullName", "investigatorTitle", "oldNameTitle"):
        if party.pop(field, None):
            removed["nome o qualifica del ricercatore responsabile"] += 1

    # 5. Referente per i risultati: nome, telefono ed email. Si toglie tutto.
    more_info = study.get("resultsSection", {}).get("moreInfoModule", {})
    if more_info.pop("pointOfContact", None):
        removed["referenti per i risultati"] += 1

    # 6. Nota sul responsabile degli eventi non pubblicati: è un testo libero che spesso
    #    contiene nome e qualifica di una persona, quindi si toglie per intero.
    annotation = study.get("annotationSection", {}).get("annotationModule", {})
    if annotation.get("unpostedAnnotation", {}).pop("unpostedResponsibleParty", None):
        removed["note sul responsabile degli eventi non pubblicati"] += 1

    # 7. Sponsor, collaboratori ed ente dello studio che sono persone: il nome viene
    #    sostituito con un codice. Una persona si riconosce in due modi:
    #    - la classe è INDIV, cioè "individuo";
    #    - la classe è quella di un ente (per esempio OTHER), ma il nome ha un titolo
    #      da persona: per esempio "Anna Stanhewicz, PhD" (vedi looks_like_person).
    #    La classe resta com'è: cambia solo il nome.
    organizations = [sponsors.get("leadSponsor", {})] + sponsors.get("collaborators", [])
    organizations.append(protocol.get("identificationModule", {}).get("organization", {}))
    for organization in organizations:
        for field in ("name", "fullName"):
            if field not in organization:
                continue
            if organization.get("class") == "INDIV":
                organization[field] = person_code(organization[field])
                removed["nomi di persone registrate come sponsor (classe INDIV)"] += 1
            elif looks_like_person(organization[field]):
                organization[field] = person_code(organization[field])
                removed["nomi di persone registrate come ente (riconosciute dal titolo)"] += 1


def mask_emails(value):
    """Sostituisce gli indirizzi email in tutti i testi di uno studio, a qualunque livello."""
    # Uno studio è fatto di dizionari e liste annidati: la funzione richiama se stessa
    # su ogni elemento finché non arriva ai testi, e lì fa la sostituzione.
    if isinstance(value, dict):
        return {key: mask_emails(item) for key, item in value.items()}
    if isinstance(value, list):
        return [mask_emails(item) for item in value]
    if isinstance(value, str):
        text, count = EMAIL.subn(EMAIL_MASK, value)
        removed["email scritte dentro i testi"] += count
        return text
    return value


# ======================= B. Qualità dei dati =======================

def fix_dates(study, nct_id):
    """9. Scrive le date dello studio come date vere per MongoDB."""
    status = study["protocolSection"].get("statusModule", {})
    complete_dates = {}   # date completate, per il controllo di coerenza alla fine

    # Le date principali (inizio, fine, pubblicazione...) stanno nei campi che finiscono
    # con "DateStruct" e hanno la forma {"date": "2023-05-10", "type": "ACTUAL"}
    for field in [name for name in status if name.endswith("DateStruct")]:
        text = status[field].get("date", "")
        match = DATE.fullmatch(text)
        if not match:
            to_check["date non riconosciute"].append({"nct": nct_id, "campo": field, "valore": text})
            continue
        year, month, day = match.groups()

        # Una data impossibile si toglie, perché è peggio di una data mancante
        if not MIN_YEAR <= int(year) <= MAX_YEAR:
            del status[field]
            fixed["date impossibili tolte"] += 1
            to_check["date impossibili tolte"].append({"nct": nct_id, "campo": field, "valore": text})
            continue

        # Se mancano il giorno o il mese si usa 1. Il campo datePrecision dice fin dove
        # la data è nota: DAY (giorno), MONTH (solo mese) o YEAR (solo anno).
        if day:
            precision = "DAY"
        elif month:
            precision = "MONTH"
            fixed["date senza giorno completate con il giorno 1"] += 1
        else:
            precision = "YEAR"
            fixed["date con solo l'anno completate con il 1° gennaio"] += 1
        complete = f"{year}-{month or '01'}-{day or '01'}"

        # {"$date": "..."} è il modo di scrivere una data in un file JSON perché MongoDB,
        # quando importa il file, la salvi come data vera e non come testo.
        # Solo con le date vere funzionano i confronti e gli indici sulle date.
        status[field]["date"] = {"$date": complete + "T00:00:00Z"}
        status[field]["datePrecision"] = precision
        complete_dates[field] = complete

    # Controllo di coerenza: uno studio non può finire prima di iniziare.
    # Non si corregge niente, perché non si sa quale delle due date sia sbagliata.
    start = complete_dates.get("startDateStruct")
    for end_field in ("primaryCompletionDateStruct", "completionDateStruct"):
        end = complete_dates.get(end_field)
        if start and end and end < start:
            to_check["fine prima dell'inizio"].append({"nct": nct_id, "inizio": start, end_field: end})


def add_ages_in_years(study, nct_id):
    """10. Aggiunge l'età minima e massima come numero di anni."""
    eligibility = study["protocolSection"].get("eligibilityModule", {})
    ages = {}
    for field in ("minimumAge", "maximumAge"):
        text = eligibility.get(field)
        # Se l'età manca vuol dire "nessun limite": si lascia vuota, senza inventare valori
        if text is None:
            continue
        match = AGE.fullmatch(text)
        if not match:
            to_check["età non riconosciute"].append({"nct": nct_id, "campo": field, "valore": text})
            continue
        # Il testo originale resta; accanto si aggiunge il numero di anni, arrotondato a
        # 4 decimali. Esempio: "6 Months" -> minimumAgeYears = 0.5
        years = round(float(match.group(1)) * YEARS_PER_UNIT[match.group(2)], 4)
        eligibility[field + "Years"] = years
        ages[field] = years
        fixed["età convertite in anni"] += 1

    # Controllo di coerenza: l'età minima non può superare quella massima
    if "minimumAge" in ages and "maximumAge" in ages and ages["minimumAge"] > ages["maximumAge"]:
        to_check["età minima maggiore della massima"].append({"nct": nct_id, **ages})


def check_enrollment(study, nct_id):
    """11. Segna come sospetti gli studi con un numero di partecipanti troppo alto."""
    protocol = study["protocolSection"]
    enrollment = protocol.get("designModule", {}).get("enrollmentInfo", {})
    count = enrollment.get("count")
    # Lo studio non viene cancellato: riceve il campo suspicious, così le query possono
    # escluderlo, e finisce nell'elenco da controllare a mano
    if count is not None and count > SUSPICIOUS_ENROLLMENT:
        enrollment["suspicious"] = True
        fixed["numeri di partecipanti segnati come sospetti"] += 1
        to_check["numero di partecipanti sospetto"].append({
            "nct": nct_id,
            "partecipanti": count,
            "tipo": enrollment.get("type"),
            "titolo": protocol["identificationModule"].get("briefTitle"),
        })


def name_key(name):
    """Restituisce il nome uniformato di un ente, che serve a riconoscerne le varianti."""
    # Toglie gli accenti (İstinye -> Istinye) e scrive tutto in minuscolo
    text = to_ascii(name).lower()
    # Tiene solo lettere e numeri, divisi in parole: "Celgene, Corp." -> ["celgene", "corp"]
    words = re.findall(r"[a-z0-9]+", text)
    # Toglie "the" all'inizio e le forme giuridiche alla fine ("Co., Ltd." -> tolte tutte e due)
    if words[:1] == ["the"]:
        words = words[1:]
    while len(words) > 1 and words[-1] in LEGAL_SUFFIXES:
        words.pop()
    # Le parole vengono unite senza spazi, così coincidono anche "Advent Health" e "AdventHealth".
    # Un nome scritto solo con altri alfabeti (per esempio in cinese) resterebbe vuoto:
    # in quel caso si usa il nome originale in minuscolo.
    return "".join(words) or name.strip().lower()


def add_name_keys(study):
    """12. Aggiunge a sponsor e collaboratori il nome uniformato (campo nameKey)."""
    sponsors = study["protocolSection"].get("sponsorCollaboratorsModule", {})
    # Il nome originale resta com'è; nameKey serve per collegare gli studi allo stesso ente
    for organization in [sponsors.get("leadSponsor", {})] + sponsors.get("collaborators", []):
        if "name" in organization:
            key = name_key(organization["name"])
            organization["nameKey"] = key
            name_variants[key].add(organization["name"])
            name_studies[key] += 1


def fix_locations(study):
    """13. Toglie i centri ripetuti e scrive le coordinate nel formato di MongoDB."""
    contacts = study["protocolSection"].get("contactsLocationsModule", {})
    if "locations" not in contacts:
        return
    unique_locations = []
    seen = set()
    for location in contacts["locations"]:
        # Dopo aver tolto i contatti, lo stesso centro può comparire due volte identico:
        # succede quando nei dati grezzi aveva due referenti diversi. Si tiene una sola copia.
        fingerprint = json.dumps(location, sort_keys=True, ensure_ascii=False)
        if fingerprint in seen:
            fixed["centri ripetuti tolti"] += 1
            continue
        seen.add(fingerprint)

        # Coordinate: l'API le scrive come {"lat": 45.07, "lon": 7.68}. L'indice geografico
        # di MongoDB vuole invece il formato GeoJSON: {"type": "Point", "coordinates": [lon, lat]},
        # con la longitudine per prima. Le coordinate non valide vengono tolte, perché
        # l'indice rifiuterebbe tutto il documento.
        point = location.get("geoPoint")
        if point is not None:
            lat, lon = point.get("lat"), point.get("lon")
            valid = (isinstance(lat, (int, float)) and isinstance(lon, (int, float))
                     and -90 <= lat <= 90 and -180 <= lon <= 180
                     and (lat, lon) != (0, 0))   # (0, 0) è un punto nell'oceano: un valore di comodo
            if valid:
                location["geoPoint"] = {"type": "Point", "coordinates": [lon, lat]}
                fixed["coordinate scritte nel formato di MongoDB"] += 1
            else:
                del location["geoPoint"]
                fixed["coordinate non valide tolte"] += 1
        unique_locations.append(location)
    contacts["locations"] = unique_locations


def remember_for_duplicates(study, nct_id):
    """14. Prende nota di ente, codice interno e titolo, per cercare gli studi doppi alla fine."""
    identification = study["protocolSection"]["identificationModule"]
    organization = identification.get("organization", {}).get("fullName", "")
    # Due studi dello stesso ente con lo stesso codice interno potrebbero essere lo stesso
    # studio registrato due volte
    internal_id = identification.get("orgStudyIdInfo", {}).get("id", "").strip().lower()
    if internal_id not in GENERIC_INTERNAL_IDS:
        by_internal_id[(organization, internal_id)].append(nct_id)
    # Lo stesso vale per due studi dello stesso ente con lo stesso titolo
    title = identification.get("officialTitle") or identification.get("briefTitle", "")
    by_title[(organization, title.strip().lower())].append(nct_id)


# ======================= Programma principale =======================

def to_json_line(study):
    """Trasforma uno studio in una riga di testo JSON, nello stesso formato dei dati grezzi."""
    return json.dumps(study, ensure_ascii=False, separators=(",", ":"))


def main():
    # Senza i dati grezzi non c'è niente da pulire: prima va lanciato 01_download.py
    if not config.RAW_STUDIES_JSONL.exists():
        sys.exit(f"Manca {config.RAW_STUDIES_JSONL}: lancia prima import/01_download.py")

    # Si scrive su un file provvisorio (.part), che prende il nome definitivo solo alla fine:
    # se lo script si interrompe non resta un file pulito a metà.
    part_path = CLEAN_STUDIES_JSONL.with_name(CLEAN_STUDIES_JSONL.name + ".part")
    started = now()
    studies = 0

    # I dati grezzi vengono aperti in sola lettura e letti una riga (uno studio) alla volta,
    # così in memoria c'è sempre un solo studio e non tutti i 4 GB.
    with open(config.RAW_STUDIES_JSONL, encoding="utf-8") as source, \
            open(part_path, "w", encoding="utf-8", newline="\n") as out:
        for line in source:
            study = json.loads(line)
            nct_id = study["protocolSection"]["identificationModule"]["nctId"]

            # Prima si tolgono i dati personali, poi si fanno le correzioni di qualità.
            # L'ordine conta: i centri ripetuti si riconoscono solo dopo aver tolto i contatti.
            remove_personal_data(study)
            if "@" in line:
                study = mask_emails(study)
            fix_dates(study, nct_id)
            add_ages_in_years(study, nct_id)
            check_enrollment(study, nct_id)
            add_name_keys(study)
            fix_locations(study)
            remember_for_duplicates(study, nct_id)
            clean_line = to_json_line(study)

            # La ricerca delle email in tutti i testi è lenta, quindi si fa solo sugli studi
            # in cui è rimasta almeno una chiocciola
            if "@" in clean_line:
                clean_line = to_json_line(mask_emails(study))

            out.write(clean_line + "\n")
            studies += 1
            if studies % 20000 == 0:
                print(f"  studi puliti finora: {studies}", end="\r", flush=True)
    print()
    part_path.replace(CLEAN_STUDIES_JSONL)

    # Possibili studi doppi: i gruppi di due o più studi con lo stesso ente e lo stesso
    # codice interno, oppure con lo stesso ente e lo stesso titolo. Molti sono legittimi
    # (per esempio uno studio diviso in più parti), quindi non si cancella niente.
    to_check["possibili studi doppi: stesso ente e stesso codice interno"] = \
        [ncts for ncts in by_internal_id.values() if len(ncts) > 1]
    to_check["possibili studi doppi: stesso ente e stesso titolo"] = \
        [ncts for ncts in by_title.values() if len(ncts) > 1]

    # Enti con più varianti di nome. Nel rapporto si riportano come esempio i 20 enti
    # presenti in più studi, che servono a controllare che l'uniformazione funzioni.
    merged = [key for key, names in name_variants.items() if len(names) > 1]
    fixed["enti con più varianti di nome, ora uniformate"] = len(merged)
    examples = sorted(merged, key=lambda key: -name_studies[key])[:20]

    # Rapporto sulla pulizia: serve per documentare il preprocessing nella relazione
    report = {
        "eseguito": {"inizio": started, "fine": now()},
        "script": "import/02_clean.py",
        "file_letto": config.RAW_STUDIES_JSONL.relative_to(config.BASE_DIR).as_posix(),
        "file_scritto": CLEAN_STUDIES_JSONL.relative_to(config.BASE_DIR).as_posix(),
        "studi": studies,
        "dati_personali_tolti": dict(removed.most_common()),
        "correzioni": dict(fixed.most_common()),
        "esempi_di_nomi_uniformati": {key: sorted(name_variants[key]) for key in examples},
        "da_controllare_a_mano": {
            "quanti_casi": {kind: len(cases) for kind, cases in to_check.items()},
            **to_check,
        },
    }
    CLEANING_REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    # Riepilogo a video
    size_gb = CLEAN_STUDIES_JSONL.stat().st_size / 1024**3
    print(f"Studi scritti: {studies}")
    print(f"File: {CLEAN_STUDIES_JSONL} ({size_gb:.2f} GB)")
    print(f"Rapporto: {CLEANING_REPORT}")
    print("Dati personali tolti:")
    for kind, count in removed.most_common():
        print(f"  {count:>9}  {kind}")
    print("Correzioni:")
    for kind, count in fixed.most_common():
        print(f"  {count:>9}  {kind}")
    print("Da controllare a mano (elenco completo nel rapporto):")
    for kind, cases in to_check.items():
        print(f"  {len(cases):>9}  {kind}")


if __name__ == "__main__":
    main()
