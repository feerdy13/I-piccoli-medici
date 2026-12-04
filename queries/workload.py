"""Tre find e tre pipeline, collegate alle operazioni OP2, OP3, OP4, OP5.

Le funzioni costruiscono comandi; non scrivono documenti o indici.
Le pipeline sponsor riutilizzano i rami della OP5 per mantenere identiche
le regole su ruoli e fasi, eseguendoli come aggregazioni autonome.
"""
import copy

from crud.read import (
    build_op2_filter, OP2_PROJECTION, OP2_SORT,
    build_op4_pipeline, build_op5_pipeline,
)

LOCATIONS = "protocolSection.contactsLocationsModule.locations"


def build_q1(condition="Neoplasms", status="RECRUITING", min_enrollment=100):
    """OP2: prima pagina di studi, con uguaglianza, range e ordinamento."""
    return {
        "filter": build_op2_filter(
            condition, status=status, min_enrollment=min_enrollment
        ),
        "projection": copy.deepcopy(OP2_PROJECTION),
        "sort": list(OP2_SORT),
        "limit": 20,
    }


def build_q2(nct_id="NCT05750823"):
    """OP3: scheda completa per codice NCT, senza filtro sulle sedi."""
    if not isinstance(nct_id, str) or not nct_id.strip():
        raise ValueError("Il codice NCT non può essere vuoto")
    return {"filter": {"_id": nct_id.strip()}, "limit": 1}


def build_q3(country="United States", city="Boston", condition=None):
    """OP4: primi 20 studi con almeno una sede corrispondente.

    La proiezione $filter mostra tutte le sedi corrispondenti di ciascuno
    studio. Non sostituisce A1, che raggruppa i centri distinti.
    """
    pipeline = build_op4_pipeline(country, city, condition=condition)
    query = copy.deepcopy(pipeline[0]["$match"])
    location_match = copy.deepcopy(query[LOCATIONS]["$elemMatch"])
    return {
        "filter": query,
        "projection": {
            "_id": 1,
            "protocolSection.identificationModule.briefTitle": 1,
            LOCATIONS: {
                "$filter": {
                    "input": f"${LOCATIONS}",
                    "as": "loc",
                    "cond": {"$and": [
                        {"$eq": [f"$$loc.{field}", value]}
                        for field, value in location_match.items()
                    ]},
                }
            },
        },
        "sort": [("_id", 1)],
        "limit": 20,
    }


def build_a1(country="United States", city="Boston", condition=None):
    """OP4 completa: studi e anagrafica per ciascun centro distinto."""
    return build_op4_pipeline(country, city, condition=condition)


def build_a2(sponsor_id="incyte"):
    """OP5: pipeline autonoma di conteggio degli studi per stato."""
    full = build_op5_pipeline(sponsor_id)
    return [copy.deepcopy(full[0]), *copy.deepcopy(full[1]["$facet"]["byStatus"])]


def build_a3(sponsor_id="incyte"):
    """OP5: pipeline autonoma per fase, con fasi deduplicate per studio.

    Un array vuoto/assente contribuisce a NOT_SPECIFIED; NA è invece
    un valore di fase della fonte e rimane distinto dal dato mancante.
    """
    full = build_op5_pipeline(sponsor_id)
    return [copy.deepcopy(full[0]), *copy.deepcopy(full[1]["$facet"]["byPhase"])]
