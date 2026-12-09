"""Operazioni CRUD di aggiornamento (Update — OP6).

Implementa gli aggiornamenti previsti dal workload e i meccanismi di
coerenza dei dati duplicati e derivati:
  1. aggiornamento su array annidato: stato di una specifica partecipazione
     (arrayFilters $[loc]), aggiunta ($push) e rimozione ($pull) di una sede;
  2. correzione anagrafica di un centro (centers) con _id immutabile, registrazione
     di eventuali aliasKeys e propagazione idempotente di facility, city, country
     alle copie in studies (state, zip e geoPoint restano nell'anagrafica);
  3. correzione anagrafica di uno sponsor (sponsors) con _id immutabile, ricalcolo
     di nameKey e propagazione idempotente di name e class a leadSponsor e collaborators;
  4. aggiornamento delle associazioni agli sponsor di uno studio con rigenerazione
     atomica di sponsorIds;
  5. aggiornamento delle condizioni di uno studio con rigenerazione atomica di
     conditionSearchTerms.

Come si lancia, dalla radice del progetto:
  python crud/update.py --demo
"""
import argparse
import copy
import json
import sys

from pymongo.errors import PyMongoError

try:
    from crud import common
    from crud.create import _demo_study, create_study
except ImportError:
    import common
    from create import _demo_study, create_study

_UNSET = object()


def _action_from_result(result):
    """Classifica l'esito di un update distinguendo aggiornato, invariato e non trovato."""
    if result.matched_count == 0:
        return "not_found"
    if result.modified_count > 0:
        return "updated"
    return "unchanged"


# ======================= 1. Array annidato: locations =======================

def update_participation_status(db, nct_id, center_id, new_status):
    """Aggiorna lo stato di una singola partecipazione tramite $set + arrayFilters.

    Modifica soltanto la partecipazione (nct_id, center_id) senza toccare gli altri
    studi in cui lo stesso centro compare.
    """
    nct_id = nct_id.strip()
    center_id = center_id.strip()
    new_status = new_status.strip()

    result = db.studies.update_one(
        {"_id": nct_id, f"{common.LOCATIONS}.centerId": center_id},
        {"$set": {f"{common.LOCATIONS}.$[loc].status": new_status}},
        array_filters=[{"loc.centerId": center_id}],
    )
    return {
        "operation": "update_participation_status",
        "nctId": nct_id,
        "centerId": center_id,
        "new_status": new_status,
        "action": _action_from_result(result),
        "matched_count": result.matched_count,
        "modified_count": result.modified_count,
    }


def add_study_participation(db, nct_id, center_or_location, *, status=None):
    """Aggiunge una partecipazione a locations tramite $push, evitando centri duplicati.

    center_or_location può essere un centerId già presente in centers oppure un dizionario
    di sede (che risolve o crea l'anagrafica tramite common.resolve_or_create_center).
    """
    nct_id = nct_id.strip()
    if db.studies.find_one({"_id": nct_id}, {"_id": 1}) is None:
        raise KeyError(f"Studio non trovato in {db.name}.studies: {nct_id}")

    created_center = False
    if isinstance(center_or_location, str):
        center_doc = db.centers.find_one({"_id": center_or_location.strip()})
        if center_doc is None:
            raise KeyError(f"Centro non trovato in {db.name}.centers: {center_or_location}")
        eff_status = common.clean_optional_str(status) or common.NOT_REPORTED
    elif isinstance(center_or_location, dict):
        center_doc, created_center = common.resolve_or_create_center(db, center_or_location, nct_id)
        eff_status = (
            common.clean_optional_str(status)
            or common.clean_optional_str(center_or_location.get("status"))
            or common.NOT_REPORTED
        )
    else:
        raise TypeError("center_or_location deve essere un centerId (str) o un dizionario")

    center_id = center_doc["_id"]
    entry = common.center_copy_from_doc(center_doc, eff_status)

    result = db.studies.update_one(
        {"_id": nct_id, f"{common.LOCATIONS}.centerId": {"$ne": center_id}},
        {"$push": {common.LOCATIONS: entry}},
    )
    return {
        "operation": "add_study_participation",
        "nctId": nct_id,
        "centerId": center_id,
        "status": eff_status,
        "created_center": created_center,
        "action": "added" if result.modified_count > 0 else "already_present",
        "matched_count": result.matched_count,
        "modified_count": result.modified_count,
    }


def remove_study_participation(db, nct_id, center_id):
    """Rimuove una partecipazione da locations tramite $pull conservando l'anagrafica."""
    nct_id = nct_id.strip()
    center_id = center_id.strip()

    result = db.studies.update_one(
        {"_id": nct_id},
        {"$pull": {common.LOCATIONS: {"centerId": center_id}}},
    )
    return {
        "operation": "remove_study_participation",
        "nctId": nct_id,
        "centerId": center_id,
        "action": _action_from_result(result),
        "matched_count": result.matched_count,
        "modified_count": result.modified_count,
    }


# ======================= 2. Correzione anagrafica centro =======================

def update_center(
    db,
    center_id,
    *,
    facility=_UNSET,
    city=_UNSET,
    state=_UNSET,
    zip_code=_UNSET,
    country=_UNSET,
    geo_point=_UNSET,
    simulate_failure_before_sync=False,
):
    """Corregge un centro in centers e propaga facility, city, country alle copie in studies.

    Mantiene _id immutabile; se cambiano campi usati nella chiave, registra la nuova chiave
    in aliasKeys per evitare duplicati nelle future acquisizioni OP1.
    """
    center_id = center_id.strip()
    current = db.centers.find_one({"_id": center_id})
    if current is None:
        raise KeyError(f"Centro non trovato in {db.name}.centers: {center_id}")

    field_updates = {
        "facility": facility,
        "city": city,
        "state": state,
        "zip": zip_code,
        "country": country,
    }
    set_ops = {}
    unset_ops = {}
    projected = copy.deepcopy(current)

    for field, raw_val in field_updates.items():
        if raw_val is _UNSET:
            continue
        cleaned = common.clean_optional_str(raw_val)
        if cleaned is not None:
            set_ops[field] = cleaned
            projected[field] = cleaned
        else:
            unset_ops[field] = ""
            projected.pop(field, None)

    if geo_point is not _UNSET:
        if geo_point is None:
            unset_ops["geoPoint"] = ""
            projected.pop("geoPoint", None)
        else:
            set_ops["geoPoint"] = geo_point
            projected["geoPoint"] = geo_point

    if not set_ops and not unset_ops:
        raise ValueError("Nessun campo da aggiornare specificato per update_center")

    update_doc = {}
    if set_ops:
        update_doc["$set"] = set_ops
    if unset_ops:
        update_doc["$unset"] = unset_ops

    # Se cambia la chiave normalizzata di un centro dotato di nome, registra l'alias per OP1
    if common.normalize(projected.get("facility")):
        new_alias = common.center_key(projected, "")
        if new_alias != center_id:
            update_doc["$addToSet"] = {"aliasKeys": new_alias}

    registry_res = db.centers.update_one({"_id": center_id}, update_doc)

    # Propaga solo se almeno un campo copiato (facility, city, country) è stato toccato
    touches_copied = any(f in set_ops or f in unset_ops for f in common.COPY_FIELDS)
    if touches_copied and simulate_failure_before_sync:
        raise RuntimeError(
            f"Interruzione simulata dopo aggiornamento di centers._id={center_id}, "
            "prima della propagazione alle copie in studies."
        )

    sync_res = common.sync_center_copies(db, center_id) if touches_copied else None
    return {
        "operation": "update_center",
        "centerId": center_id,
        "registry_action": _action_from_result(registry_res),
        "registry_matched_count": registry_res.matched_count,
        "registry_modified_count": registry_res.modified_count,
        "propagated": touches_copied,
        "sync": sync_res,
    }


# ======================= 3. Correzione anagrafica sponsor =======================

def update_sponsor(
    db,
    sponsor_id,
    *,
    name=_UNSET,
    sponsor_class=_UNSET,
    simulate_failure_before_sync=False,
):
    """Corregge uno sponsor in sponsors e propaga name e class a leadSponsor e collaborators.

    Mantiene _id immutabile, ricalcola nameKey se cambia name e conserva eventuali chiavi
    precedenti in aliasKeys così OP1 riconosce sia la vecchia sia la nuova grafia.
    """
    sponsor_id = sponsor_id.strip()
    current = db.sponsors.find_one({"_id": sponsor_id})
    if current is None:
        raise KeyError(f"Sponsor non trovato in {db.name}.sponsors: {sponsor_id}")

    set_ops = {}
    alias_to_add = None

    if name is not _UNSET:
        cleaned_name = common.clean_optional_str(name)
        if not cleaned_name:
            raise ValueError("name dello sponsor non può essere vuoto")
        new_key = common.name_key(cleaned_name)
        set_ops["name"] = cleaned_name
        set_ops["nameKey"] = new_key
        old_key = current.get("nameKey")
        if old_key and old_key != new_key and old_key != sponsor_id:
            alias_to_add = old_key

    if sponsor_class is not _UNSET:
        cleaned_class = common.clean_optional_str(sponsor_class)
        if not cleaned_class:
            raise ValueError("class dello sponsor non può essere vuota")
        set_ops["class"] = cleaned_class

    if not set_ops:
        raise ValueError("Nessun campo da aggiornare specificato per update_sponsor")

    update_doc = {"$set": set_ops}
    if alias_to_add is not None:
        update_doc["$addToSet"] = {"aliasKeys": alias_to_add}

    registry_res = db.sponsors.update_one({"_id": sponsor_id}, update_doc)

    if simulate_failure_before_sync:
        raise RuntimeError(
            f"Interruzione simulata dopo aggiornamento di sponsors._id={sponsor_id}, "
            "prima della propagazione alle copie in studies."
        )

    sync_res = common.sync_sponsor_copies(db, sponsor_id)
    return {
        "operation": "update_sponsor",
        "sponsorId": sponsor_id,
        "registry_action": _action_from_result(registry_res),
        "registry_matched_count": registry_res.matched_count,
        "registry_modified_count": registry_res.modified_count,
        "sync": sync_res,
    }


# ======================= 4. Associazioni sponsor -> sponsorIds =======================

def _resolve_sponsor_input(db, item, nct_id):
    """Risolve uno sponsor passato come sponsorId (str) oppure dizionario anagrafico."""
    if isinstance(item, str):
        doc = db.sponsors.find_one({"_id": item.strip()})
        if doc is None:
            raise KeyError(f"Sponsor non trovato in {db.name}.sponsors: {item}")
        return doc, False
    if isinstance(item, dict):
        return common.resolve_or_create_sponsor(db, item, nct_id)
    raise TypeError("Ogni sponsor deve essere un sponsorId (str) oppure un dizionario")


def update_study_sponsors(
    db,
    nct_id,
    *,
    lead_sponsor=_UNSET,
    add_collaborators=None,
    remove_collaborator_ids=None,
):
    """Aggiorna leadSponsor e/o collaborators di uno studio rigenerando sponsorIds.

    Consente allo stesso sponsor di comparire sia come leadSponsor sia come collaboratore,
    mantenendo sponsorIds deduplicato e coerente in un unico update_one atomico.
    """
    nct_id = nct_id.strip()
    study = db.studies.find_one({"_id": nct_id})
    if study is None:
        raise KeyError(f"Studio non trovato in {db.name}.studies: {nct_id}")

    module = copy.deepcopy(study["protocolSection"]["sponsorCollaboratorsModule"])
    created_sponsors = []

    if lead_sponsor is not _UNSET:
        lead_doc, created = _resolve_sponsor_input(db, lead_sponsor, nct_id)
        if created:
            created_sponsors.append(lead_doc["_id"])
        module["leadSponsor"] = common.sponsor_copy_from_doc(lead_doc)

    collaborators = list(module.get("collaborators", []))
    if remove_collaborator_ids:
        to_remove = {sid.strip() for sid in remove_collaborator_ids}
        collaborators = [c for c in collaborators if c["sponsorId"] not in to_remove]

    if add_collaborators:
        existing_collab_ids = {c["sponsorId"] for c in collaborators}
        for item in add_collaborators:
            col_doc, created = _resolve_sponsor_input(db, item, nct_id)
            if created:
                created_sponsors.append(col_doc["_id"])
            if col_doc["_id"] not in existing_collab_ids:
                collaborators.append(common.sponsor_copy_from_doc(col_doc))
                existing_collab_ids.add(col_doc["_id"])

    module["collaborators"] = collaborators
    new_sponsor_ids = common.recompute_sponsor_ids(
        {"protocolSection": {"sponsorCollaboratorsModule": module}}
    )

    result = db.studies.update_one(
        {"_id": nct_id},
        {
            "$set": {
                common.LEAD_SPONSOR_PATH: module["leadSponsor"],
                common.COLLABORATORS_PATH: collaborators,
                "sponsorIds": new_sponsor_ids,
            }
        },
    )
    return {
        "operation": "update_study_sponsors",
        "nctId": nct_id,
        "action": _action_from_result(result),
        "matched_count": result.matched_count,
        "modified_count": result.modified_count,
        "created_sponsors": created_sponsors,
        "sponsorIds": new_sponsor_ids,
        "collaborators_count": len(collaborators),
    }


# ======================= 5. Condizioni -> conditionSearchTerms =======================

def update_study_conditions(
    db,
    nct_id,
    *,
    conditions=_UNSET,
    meshes=_UNSET,
    ancestors=_UNSET,
):
    """Aggiorna le condizioni o i termini MeSH di uno studio rigenerando conditionSearchTerms."""
    nct_id = nct_id.strip()
    study = db.studies.find_one({"_id": nct_id})
    if study is None:
        raise KeyError(f"Studio non trovato in {db.name}.studies: {nct_id}")

    if conditions is _UNSET and meshes is _UNSET and ancestors is _UNSET:
        raise ValueError("Specifica almeno uno tra conditions, meshes o ancestors")

    updated = copy.deepcopy(study)
    set_ops = {}

    if conditions is not _UNSET:
        cleaned = [c.strip() for c in conditions if isinstance(c, str) and c.strip()]
        updated["protocolSection"].setdefault("conditionsModule", {})["conditions"] = cleaned
        set_ops["protocolSection.conditionsModule.conditions"] = cleaned

    if meshes is not _UNSET:
        updated.setdefault("derivedSection", {}).setdefault("conditionBrowseModule", {})[
            "meshes"
        ] = list(meshes)
        set_ops["derivedSection.conditionBrowseModule.meshes"] = list(meshes)

    if ancestors is not _UNSET:
        updated.setdefault("derivedSection", {}).setdefault("conditionBrowseModule", {})[
            "ancestors"
        ] = list(ancestors)
        set_ops["derivedSection.conditionBrowseModule.ancestors"] = list(ancestors)

    new_terms = common.search_terms(updated)
    set_ops["conditionSearchTerms"] = new_terms

    result = db.studies.update_one({"_id": nct_id}, {"$set": set_ops})
    return {
        "operation": "update_study_conditions",
        "nctId": nct_id,
        "action": _action_from_result(result),
        "matched_count": result.matched_count,
        "modified_count": result.modified_count,
        "conditionSearchTerms": new_terms,
    }


def _run_demo(db):
    """Verifica rapida di OP6 Update su due studi sintetici in clinical_trials_crud_test."""
    if db.name == common.config.MONGO_DB_NAME:
        sys.exit("Errore: --demo non può essere eseguito sul database completo.")
    if not set(common.COLLECTIONS).issubset(set(db.list_collection_names())):
        common.reset_test_database(db)
    common.assert_validators_active(db)

    # Prepara due studi sintetici condividendo lo stesso centro e lo stesso sponsor
    for nct in ("NCT99991001", "NCT99991002"):
        if db.studies.find_one({"_id": nct}, {"_id": 1}) is None:
            create_study(db, _demo_study(nct))

    center_id = "democlinicalhospital|milano|italy"
    sponsor_id = "demobiotech"

    # 1. Aggiorna stato di una sola partecipazione in NCT99991001
    res_status = update_participation_status(db, "NCT99991001", center_id, "COMPLETED")
    # 2. Corregge anagrafica centro e propaga a entrambi gli studi
    res_center = update_center(
        db,
        center_id,
        facility="Demo Clinical Research Hospital",
        geo_point={"type": "Point", "coordinates": [9.191, 45.465]},
    )
    # 3. Corregge anagrafica sponsor e propaga
    res_sponsor = update_sponsor(db, sponsor_id, name="Demo Biotech Therapeutics")
    # 4. Aggiunge lo stesso sponsor anche come collaboratore in NCT99991001 (sponsorIds resta unico)
    res_assoc = update_study_sponsors(db, "NCT99991001", add_collaborators=[sponsor_id])
    # 5. Aggiorna condizioni di NCT99991001 rigenerando conditionSearchTerms
    res_cond = update_study_conditions(
        db, "NCT99991001", conditions=["Vitiligo", "Atopic Dermatitis"]
    )

    checks = common.check_consistency(db)
    return {
        "database": db.name,
        "update_participation_status": res_status,
        "update_center": res_center,
        "update_sponsor": res_sponsor,
        "update_study_sponsors": res_assoc,
        "update_study_conditions": res_cond,
        "consistency_checks": checks,
    }


def main():
    parser = argparse.ArgumentParser(description="OP6 Update: aggiornamenti e coerenza copie.")
    parser.add_argument(
        "--db",
        default=common.DEFAULT_CRUD_DB,
        help=f"database di destinazione (predefinito: {common.DEFAULT_CRUD_DB})",
    )
    parser.add_argument(
        "--demo",
        action="store_true",
        help="esegue una verifica completa di OP6 Update su un DB di test",
    )
    args = parser.parse_args()

    if not args.demo:
        parser.error("Specifica --demo oppure importa le funzioni da crud.update")

    client, db = common.get_database(args.db)
    try:
        output = _run_demo(db)
        print(json.dumps(output, ensure_ascii=False, indent=2, default=str))
    finally:
        client.close()


if __name__ == "__main__":
    try:
        main()
    except (PyMongoError, ValueError, KeyError, RuntimeError) as error:
        sys.exit(f"Errore in crud/update.py: {error}")