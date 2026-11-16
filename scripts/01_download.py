"""Scarica gli studi clinici da ClinicalTrials.gov con l'API ufficiale (versione 2).

Cosa fa, in ordine:
  1. decide dove salvare e controlla che i dati grezzi non ci siano già;
  2. chiede all'API a che data sono aggiornati i dati del registro;
  3. salva la descrizione dei campi fornita dall'API;
  4. scarica gli studi che rispettano il filtro di config.py, 1.000 alla volta,
     e li scrive in un file uno per riga, così come arrivano;
  5. controlla di averli presi tutti e che non ci siano doppioni;
  6. scrive il manifest con fonte, filtro, date e checksum dei file.

File prodotti in data/raw/:
  clinicaltrials_raw.jsonl   gli studi, uno per riga (formato JSON Lines)
  api_metadata.json          l'elenco dei campi di uno studio, con tipo e descrizione
  manifest.json              il registro dell'acquisizione

Come si lancia, dalla radice del progetto:
  python scripts/01_download.py                 download completo: circa 4 GB in 10 minuti
  python scripts/01_download.py --sovrascrivi   rifà il download al posto di quello già presente
  python scripts/01_download.py --prova 2000    prova veloce: solo 2.000 studi, in data/prova/

Documentazione dell'API: https://clinicaltrials.gov/data-api/api
"""
import argparse
import hashlib
import json
import sys
import time
from datetime import datetime

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

import config

# Nome con cui lo script si presenta al server. Non contiene dati personali.
USER_AGENT = "progetto-dbms-clinicaltrials/1.0 (progetto universitario; python-requests)"


def make_session():
    """Prepara la sessione HTTP usata per tutte le richieste."""
    # Se il server è sovraccarico (errore 429) o ha un guasto temporaneo (errori 5xx),
    # la richiesta viene ripetuta da sola fino a 5 volte, con attese via via più lunghe.
    retry = Retry(total=5, backoff_factor=2, status_forcelist=(429, 500, 502, 503, 504))
    session = requests.Session()
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers["User-Agent"] = USER_AGENT
    return session


def get_json(session, url, params=None):
    """Chiama un indirizzo dell'API e restituisce la risposta JSON come dizionario Python."""
    # Aspetta al massimo 15 secondi per collegarsi e 180 per ricevere la risposta
    response = session.get(url, params=params, timeout=(15, 180))
    # Se il server risponde con un errore (per esempio per un filtro scritto male),
    # qui parte un'eccezione e lo script si ferma
    response.raise_for_status()
    return response.json()


def file_info(path):
    """Restituisce percorso, dimensione e checksum SHA-256 di un file, da scrivere nel manifest."""
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        # Il file degli studi pesa alcuni GB: viene letto a pezzi da 1 MB, non tutto in memoria
        while chunk := f.read(1024 * 1024):
            sha.update(chunk)
    return {
        "file": path.relative_to(config.BASE_DIR).as_posix(),  # percorso dalla radice del progetto
        "byte": path.stat().st_size,
        "sha256": sha.hexdigest(),
    }


def now():
    """Data e ora attuali con il fuso orario, per esempio 2026-11-16T09:23:53+01:00."""
    return datetime.now().astimezone().isoformat(timespec="seconds")


def main():
    # Opzioni della riga di comando. Senza opzioni lo script fa il download completo.
    parser = argparse.ArgumentParser(description="Scarica gli studi da ClinicalTrials.gov (API v2).")
    parser.add_argument("--prova", type=int, metavar="N",
                        help="prova veloce: scarica solo N studi e li salva in data/prova/")
    parser.add_argument("--sovrascrivi", action="store_true",
                        help="rifà il download anche se i dati grezzi ci sono già")
    args = parser.parse_args()
    is_test = args.prova is not None

    # ---------- 1. Dove salvare ----------
    # Il download vero va in data/raw/. Una prova va in data/prova/, così non tocca i dati veri.
    out_dir = config.TEST_DIR if is_test else config.RAW_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    studies_path = out_dir / config.RAW_STUDIES_JSONL.name   # gli studi, uno per riga
    part_path = out_dir / (studies_path.name + ".part")      # file provvisorio usato durante il download
    metadata_path = out_dir / config.RAW_API_METADATA.name   # descrizione dei campi
    manifest_path = out_dir / config.MANIFEST_PATH.name      # registro dell'acquisizione

    # I dati grezzi non vanno mai modificati: se ci sono già lo script si ferma, e per rifare
    # il download bisogna chiederlo con --sovrascrivi. Le prove invece si possono ripetere.
    if studies_path.exists() and not is_test and not args.sovrascrivi:
        sys.exit(f"{studies_path} esiste già. Per rifare il download usa --sovrascrivi.")

    # ---------- 2. Versione dei dati ----------
    # ClinicalTrials.gov aggiorna il registro dal lunedì al venerdì. L'indirizzo /version
    # dice a che data e ora sono aggiornati i dati: i termini d'uso chiedono di riportarla.
    session = make_session()
    version = get_json(session, config.CT_VERSION_URL)
    data_timestamp = version["dataTimestamp"]
    print(f"Dati di ClinicalTrials.gov aggiornati al {data_timestamp} (ora UTC)")

    # ---------- 3. Descrizione dei campi ----------
    # L'API pubblica l'elenco di tutti i campi di uno studio, con tipo e significato.
    # Viene salvato accanto ai dati: servirà per scrivere il dizionario dei dati.
    metadata = get_json(session, config.CT_METADATA_URL)
    metadata_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")

    # ---------- 4. Download degli studi ----------
    # Parametri uguali per tutte le richieste:
    #   format           la risposta arriva in JSON
    #   markupFormat     i testi lunghi arrivano in markdown
    #   pageSize         studi per pagina: 1.000 è il massimo consentito dall'API
    #   filter.advanced  il filtro scritto in config.py (studi interventistici pubblicati dal 2018)
    params = {
        "format": "json",
        "markupFormat": "markdown",
        "pageSize": config.PAGE_SIZE,
        "filter.advanced": config.CT_FILTER_ADVANCED,
    }

    started = now()
    total = None        # studi che rispettano il filtro: lo comunica l'API con la prima pagina
    downloaded = 0      # studi scritti nel file fino a questo momento
    pages = 0           # pagine richieste
    nct_ids = set()     # codici NCT già incontrati, per accorgersi di eventuali doppioni
    page_token = None   # "segnalibro" che l'API restituisce per chiedere la pagina successiva

    # Durante il download si scrive su un file provvisorio (.part).
    # newline="\n" fa andare a capo allo stesso modo su Windows, macOS e Linux,
    # così il contenuto del file e il suo checksum non dipendono dal computer usato.
    with open(part_path, "w", encoding="utf-8", newline="\n") as out:
        while True:
            # L'API non permette di chiedere "la pagina numero 5": ogni risposta contiene un
            # nextPageToken da rimandare indietro per ottenere la pagina dopo.
            # La prima richiesta non ha ancora il token e chiede invece il totale degli studi.
            request_params = dict(params)
            if page_token is None:
                request_params["countTotal"] = "true"
            else:
                request_params["pageToken"] = page_token
            page = get_json(session, config.CT_API_URL, request_params)
            pages += 1

            # Il totale arriva solo con la prima pagina
            if "totalCount" in page:
                total = page["totalCount"]
                print(f"Studi che rispettano il filtro: {total}")

            # In una prova l'ultima pagina viene tagliata per fermarsi esattamente a N studi
            studies = page["studies"]
            if is_test:
                studies = studies[:args.prova - downloaded]

            # Ogni studio diventa una riga del file, con lo stesso contenuto mandato dall'API.
            # separators toglie gli spazi tra un campo e l'altro, che occuperebbero spazio inutile;
            # ensure_ascii=False lascia le lettere accentate così come sono.
            for study in studies:
                out.write(json.dumps(study, ensure_ascii=False, separators=(",", ":")) + "\n")
                nct_ids.add(study["protocolSection"]["identificationModule"]["nctId"])
            downloaded += len(studies)
            print(f"  scaricati finora: {downloaded}", end="\r", flush=True)

            # Il download finisce quando l'API non manda più il token (era l'ultima pagina)
            # oppure, in una prova, quando si è arrivati a N studi
            page_token = page.get("nextPageToken")
            if page_token is None or (is_test and downloaded >= args.prova):
                break

            # Pausa tra una richiesta e l'altra, per non sovraccaricare il servizio
            time.sleep(config.CT_REQUEST_PAUSE)
    print()

    # ---------- 5. Controlli ----------
    # Il file prende il nome definitivo solo adesso che il download è finito: se lo script
    # si interrompe prima resta soltanto il .part, e non si rischia di usare un file a metà.
    part_path.replace(studies_path)
    finished = now()

    # Se ClinicalTrials.gov ha aggiornato il registro durante il download, le pagine non
    # appartengono tutte alla stessa versione dei dati: in quel caso conviene rifarlo.
    data_timestamp_end = get_json(session, config.CT_VERSION_URL)["dataTimestamp"]
    updated_meanwhile = data_timestamp_end != data_timestamp

    # Il download è a posto se ci sono tutti gli studi attesi, nessun codice NCT compare
    # due volte e i dati non sono cambiati nel frattempo.
    expected = min(args.prova, total) if is_test else total
    duplicates = downloaded - len(nct_ids)
    all_ok = downloaded == expected and duplicates == 0 and not updated_meanwhile
    outcome = "ok" if all_ok else "da verificare"

    # ---------- 6. Manifest ----------
    # Il manifest è il registro dell'acquisizione: dice da dove vengono i dati, quando e con
    # quali filtri sono stati scaricati, e riporta il checksum dei file per poter verificare
    # in futuro che non siano cambiati.
    # Se un manifest esiste già viene aggiornata solo la parte di ClinicalTrials.gov,
    # così le altre fonti (per esempio MeSH) non vanno perse.
    manifest = {}
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if "fonti" not in manifest:
        manifest["fonti"] = {}
    manifest["fonti"]["clinicaltrials_gov"] = {
        "nome": "ClinicalTrials.gov",
        "ente": "U.S. National Library of Medicine (NIH)",
        "sito": "https://clinicaltrials.gov",
        "endpoint": config.CT_API_URL,
        "documentazione_api": [
            "https://clinicaltrials.gov/data-api/api",
            "https://clinicaltrials.gov/api/oas/v2",
        ],
        "termini_uso": config.CT_TERMS_URL,
        "obblighi_termini_uso": [
            "Citare ClinicalTrials.gov come fonte dei dati",
            "Indicare la data in cui ClinicalTrials.gov ha elaborato i dati (data_timestamp)",
            "Descrivere tutte le modifiche apportate ai dati",
        ],
        "versione_api": version["apiVersion"],
        "data_timestamp_utc": {"inizio": data_timestamp, "fine": data_timestamp_end},
        "acquisizione": {"inizio": started, "fine": finished},
        "parametri_richiesta": params,
        "filtri": config.CT_FILTER_DESCRIPTION,
        "campione_di_prova": is_test,
        "pagine": pages,
        "verifica": {
            "studi_attesi": expected,
            "studi_scaricati": downloaded,
            "nct_duplicati": duplicates,
            "dati_aggiornati_durante_il_download": updated_meanwhile,
            "esito": outcome,
        },
        "file": [file_info(studies_path), file_info(metadata_path)],
        "script": "scripts/01_download.py",
    }
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Riepilogo finale a video
    size_gb = studies_path.stat().st_size / 1024**3
    print(f"Studi scaricati: {downloaded} su {expected} attesi. Doppioni: {duplicates}")
    print(f"File: {studies_path} ({size_gb:.2f} GB)")
    print(f"Verifica: {outcome}")
    if updated_meanwhile:
        print("Attenzione: ClinicalTrials.gov ha aggiornato i dati durante il download. "
              "Conviene rifarlo in un altro orario: gli aggiornamenti avvengono nei giorni "
              "feriali, di solito entro le 14:00 UTC.")


if __name__ == "__main__":
    try:
        main()
    except requests.RequestException as error:
        # Errore di rete o del server anche dopo i tentativi automatici: lo script si ferma.
        # Rilanciandolo, il file .part viene riscritto e il download riparte da capo.
        sys.exit(f"Download non riuscito: {error}\nRilancia lo script per ricominciare.")
