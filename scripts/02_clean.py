"""Toglie i dati personali dagli studi scaricati da ClinicalTrials.gov.

Nel registro non ci sono dati dei singoli pazienti: ci sono solo conteggi e statistiche
di gruppo. I dati personali riguardano chi conduce gli studi: nomi, email e telefoni di
ricercatori e persone di contatto. Lo script legge i dati grezzi, senza modificarli,
e ne scrive una copia senza questi dati.

Cosa toglie da ogni studio:
  1. i contatti generali dello studio (nome, telefono, email);
  2. i contatti dei singoli centri clinici (nome, telefono, email);
  3. il nome dei responsabili scientifici: restano il ruolo e l'ente di appartenenza;
  4. nome e qualifica del ricercatore responsabile: restano il tipo e l'ente di appartenenza;
  5. il referente per i risultati (nome, telefono, email);
  6. la nota sul responsabile degli eventi non pubblicati, che è un testo libero con nomi;
  7. i nomi delle persone registrate come sponsor o collaboratori: sostituiti con un codice;
  8. gli indirizzi email scritti dentro i testi: sostituiti con "[email rimossa]".

Cosa non riesce a togliere: i nomi di persona scritti dentro i testi liberi (descrizioni,
criteri di inclusione, citazioni degli articoli), perché non si riconoscono in automatico.

Legge:   data/raw/clinicaltrials_raw.jsonl
Scrive:  data/processed/mongo/clinicaltrials_clean.jsonl

Come si lancia, dalla radice del progetto:
  python scripts/03_clean.py
"""
import json
import re
import sys
from collections import Counter

import config

# File prodotto: gli stessi studi dei dati grezzi, uno per riga, senza dati personali
CLEAN_STUDIES_JSONL = config.MONGO_OUT_DIR / "clinicaltrials_clean.jsonl"

# Riconosce un indirizzo email dentro un testo, per esempio mario.rossi@ospedale.it
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
EMAIL_MASK = "[email rimossa]"

# Conta quanti dati di ogni tipo sono stati tolti, per il riepilogo finale
removed = Counter()

# Codice assegnato a ogni persona registrata come sponsor: nome -> "Persona 1", "Persona 2"...
person_codes = {}


def person_code(name):
    """Restituisce il codice che sostituisce il nome di una persona."""
    # La stessa persona riceve sempre lo stesso codice: si vede ancora che due studi
    # hanno lo stesso sponsor, ma dal codice non si può risalire al nome.
    if name not in person_codes:
        person_codes[name] = f"Persona {len(person_codes) + 1}"
    return person_codes[name]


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

    # 7. Sponsor, collaboratori e organizzazione dello studio: quando la classe è INDIV
    #    non è un ente ma una persona, e il suo nome viene sostituito con un codice.
    organizations = [sponsors.get("leadSponsor", {})] + sponsors.get("collaborators", [])
    organizations.append(protocol.get("identificationModule", {}).get("organization", {}))
    for organization in organizations:
        for field in ("name", "fullName"):
            if organization.get("class") == "INDIV" and field in organization:
                organization[field] = person_code(organization[field])
                removed["nomi di persone registrate come sponsor"] += 1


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


def to_json_line(study):
    """Trasforma uno studio in una riga di testo JSON, nello stesso formato dei dati grezzi."""
    return json.dumps(study, ensure_ascii=False, separators=(",", ":"))


def main():
    # Senza i dati grezzi non c'è niente da pulire: prima va lanciato 01_download.py
    if not config.RAW_STUDIES_JSONL.exists():
        sys.exit(f"Manca {config.RAW_STUDIES_JSONL}: lancia prima scripts/01_download.py")

    # Si scrive su un file provvisorio (.part), che prende il nome definitivo solo alla fine:
    # se lo script si interrompe non resta un file pulito a metà.
    part_path = CLEAN_STUDIES_JSONL.with_name(CLEAN_STUDIES_JSONL.name + ".part")
    studies = 0

    # I dati grezzi vengono aperti in sola lettura e letti una riga (uno studio) alla volta,
    # così in memoria c'è sempre un solo studio e non tutti i 4 GB.
    with open(config.RAW_STUDIES_JSONL, encoding="utf-8") as source, \
            open(part_path, "w", encoding="utf-8", newline="\n") as out:
        for line in source:
            study = json.loads(line)
            remove_personal_data(study)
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

    # Riepilogo: quanti studi sono stati scritti e quanti dati di ogni tipo sono stati tolti
    size_gb = CLEAN_STUDIES_JSONL.stat().st_size / 1024**3
    print(f"Studi scritti: {studies}")
    print(f"File: {CLEAN_STUDIES_JSONL} ({size_gb:.2f} GB)")
    print("Dati personali tolti:")
    for kind, count in removed.most_common():
        print(f"  {count:>7}  {kind}")


if __name__ == "__main__":
    main()
