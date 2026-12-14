# Relazione – Gruppo 5 (I piccoli medici)

**Componenti:** Gabriele Pannuto (IE22700110), Ferdinando Paparo (IE22700107), Pasquale Piccolo (IE22700104)

## Dominio e applicazione (max 150 parole)

**Dominio:** Il database raccoglie 259.037 studi clinici interventistici pubblicati su ClinicalTrials.gov dal 1° gennaio 2018 (dati elaborati il 25 novembre 2026, acquisiti il 26 novembre 2026). Ogni studio descrive malattie, trattamenti, centri clinici e organizzazioni, usando i termini MeSH presenti nella fonte.

**Applicazione e attori:** L'applicazione aiuta i medici a individuare studi clinici per i pazienti consultando studi, centri e sponsor. I revisori curano acquisizione, correzione e cancellazione dei dati.

**Flusso delle operazioni:**
1. Caricamento iniziale: acquisizione, rimozione dei dati personali individuati dal preprocessing e caricamento.
2. Inserimento mensile: acquisizione dei nuovi studi.
3. Revisione: correzione di anomalie e rimozione di record dopo verifica.
4. Riallineamento: recepimento delle rettifiche ufficiali verificando le correzioni locali.
5. Consultazione: ricerca studi per malattia, apertura schede, ricerca centri per zona e approfondimento sponsor.

## 1. Operazioni e workload

R indica una lettura, W una scrittura; A, M e B indicano frequenza stimata alta, media e bassa (per le scritture riferita alle sessioni). Ogni studio è identificato dal codice univoco NCT (es. `NCT05750823`).

| ID | Operazione | Tipo (R/W) | Frequenza stimata (A/M/B) | Campi di filtro/ordinamento | Motivazione della stima (1-2 righe) |
|---|---|---|---|---|---|
| OP1 | **Create e Upsert.** I revisori acquisiscono mensilmente gli studi nuovi da ClinicalTrials.gov, aggiungendo centri e sponsor mancanti. Su rettifica ufficiale di un dato corretto localmente, riallineano lo studio con upsert (verificando prima eventuali cancellazioni). Dati coinvolti: studi completi, centri e sponsor dopo preprocessing. | W | B | Codice NCT (`=`) per il riallineamento; criteri di identificazione per centri e sponsor. Nessun ordinamento. | Acquisizione mensile e riallineamento dopo verifica. Ogni sessione può elaborare numerosi studi. |
| OP2 | **Read.** I medici cercano studi per malattia o gruppo ampio (es. `Neoplasms`), paginati 20 alla volta. Dati coinvolti: titolo, stato, fase, data di prima pubblicazione e numero di partecipanti. | R | A | Malattia/gruppo (`=`), stato (`=`, es. `RECRUITING`), partecipanti (`>=` soglia facoltativa). Ordine: prima pubblicazione DESC, NCT ASC. | È la ricerca principale dell'applicazione, ripetuta per pazienti e condizioni differenti. |
| OP3 | **Read.** I medici aprono la scheda completa di uno studio con tutti i centri e il relativo stato di reclutamento. Dati coinvolti: studio, malattie, trattamenti, sponsor e centri. | R | A | Codice NCT (`=`). Nessun filtro sullo stato dei centri e nessun ordinamento richiesto. | Segue frequentemente OP2, quando il medico approfondisce uno studio individuato. |
| OP4 | **Read.** I medici consultano i centri clinici di una zona (paese, città ed eventuale malattia) che reclutano, con studi corrispondenti e localizzazione. Dati coinvolti: centri, coordinate, stato partecipazioni e dati sintetici degli studi. | R | M | Paese (`=`), città (`=`) e stato partecipazione (`= RECRUITING`) sulla stessa sede; malattia (`=`, facoltativa) sullo studio. Nessun ordinamento. | È una ricerca mirata alla disponibilità locale, stimata meno frequente di OP2. |
| OP5 | **Read.** I medici consultano uno sponsor e gli studi in cui è sponsor principale o collaboratore, con conteggi per fase e stato. Dati coinvolti: organizzazione, studi, ruolo, fase e stato. | R | B | Organizzazione (`=`) in entrambi i ruoli. Raggruppamento per fase e stato contando ogni studio una sola volta per gruppo. Nessun ordinamento. | È un approfondimento occasionale rispetto alle ricerche degli studi e dei centri. |
| OP6 | **Update e Delete.** I revisori correggono o rimuovono studi, centri, sponsor o elementi di array annidati (es. stato di una sede in uno studio). Dati coinvolti: record interessati e copie da mantenere coerenti. | W | B | Codice NCT (`=`) per studi; criteri di identificazione per centri/sponsor; studio e sede per aggiornare una partecipazione. Nessun ordinamento. | Correzioni e cancellazioni sono interventi eccezionali, successivi alla verifica dei dati. |

## 2. Modellazione (max 120 parole per relazione)

Il modello comprende tre collezioni (`studies`, `centers`, `sponsors`) con `_id` immutabili (`nameKey` e `aliasKeys` gestiscono le correzioni in OP6) e stato locale `NOT_REPORTED` se assente.

**Relazione 1: Studio–Centro clinico**
- **Cardinalità:** N:M: uno studio coinvolge più centri; un centro partecipa a più studi.
- **Scelta:** Ibrido: anagrafica in `centers` con chiave normalizzata (nome, città, paese; più CAP per nomi generici o NCT se senza nome); codice, nome, città, paese e stato copiati nello studio.
- **Alternativa scartata (eventuale):** Soli riferimenti (unioni in OP3); solo embedding (niente anagrafica per OP4 e update ripetuti in OP6).
- **Operazioni che motivano la scelta:** OP3 legge le copie; OP4 consulta centri e partecipazioni; OP6 aggiorna i campi condivisi.
- **Rischio al crescere dei dati:** Array e duplicazioni aumentano spazio e update. BSON massimo 3,31 MB (`NCT03688620`, entro 16 MB); i centri non accumulano studi.
- **Esempio:** Documento di `centers`.

```json
{
  "_id": "centerfordermatologyclinicalresearch|fremont|unitedstates",
  "facility": "Center for Dermatology Clinical Research, Inc.",
  "city": "Fremont",
  "state": "California",
  "zip": "94538",
  "country": "United States",
  "geoPoint": {
    "type": "Point",
    "coordinates": [-121.98857, 37.54827]
  }
}
```

---

**Relazione 2: Studio–Sponsor**
- **Cardinalità:** N:M considerando sponsor principale e collaboratori.
- **Scelta:** Ibrido: anagrafica in `sponsors`, al caricamento una per `nameKey` (minuscolo senza accenti, spazi, `the` iniziale e suffissi societari); codice, nome e classe copiati in `leadSponsor` e `collaborators`; `sponsorIds` unifica gli identificativi senza duplicati.
- **Alternativa scartata (eventuale):** Soli riferimenti, che richiederebbero accessi aggiuntivi per OP3. Solo embedding: niente anagrafica per OP5 e aggiornamenti ripetuti in OP6.
- **Operazioni che motivano la scelta:** OP3 legge le copie; OP5 cerca tramite `sponsorIds`; OP6 mantiene coerenti anagrafiche, copie e collegamenti.
- **Rischio al crescere dei dati:** Copie e campi derivati richiedono aggiornamenti coordinati. Gli sponsor non accumulano liste di studi. Eliminando uno studio, le anagrafiche restano, anche senza studi associati.
- **Esempio:** Documento di `sponsors`.

```json
{
  "_id": "incyte",
  "name": "Incyte Corporation",
  "class": "INDUSTRY",
  "nameKey": "incyte"
}
```

---

**Relazione 3: Studio–Malattia**
- **Cardinalità:** N:M: uno studio riguarda più malattie; una malattia compare in più studi.
- **Scelta:** Embedding dei dati originali e di `conditionSearchTerms`, unione deduplicata di condizioni, termini MeSH e antenati, normalizzati in minuscolo e negli spazi.
- **Alternativa scartata (eventuale):** Collezione separata, che aggiungerebbe unioni a OP2 e OP3, oppure ricerca separata sulle tre rappresentazioni.
- **Operazioni che motivano la scelta:** OP2 e OP4 filtrano sul campo unificato; OP3 mostra i dati originali.
- **Rischio al crescere dei dati:** Termini e indici aumentano lo spazio. OP1 e OP6 rigenerano il campo derivato. Senza classificazione rimane il testo libero, senza categorie inferite.
- **Esempio:** Estratto dello studio `NCT05750823` (documento completo nel campo `documents` di [`homework1/queries/results/Q2.json`](queries/results/Q2.json)).

```json
{
  "_id": "NCT05750823",
  "sponsorIds": ["incyte"],
  "conditionSearchTerms": [
    "nonsegmental vitiligo with genital involvement",
    "vitiligo",
    "hypopigmentation"
  ],
  "protocolSection": {
    "statusModule": {
      "overallStatus": "COMPLETED"
    },
    "conditionsModule": {
      "conditions": [
        "Nonsegmental Vitiligo With Genital Involvement"
      ]
    },
    "sponsorCollaboratorsModule": {
      "leadSponsor": {
        "sponsorId": "incyte",
        "name": "Incyte Corporation",
        "class": "INDUSTRY"
      }
    },
    "contactsLocationsModule": {
      "locations": [
        {
          "centerId": "centerfordermatologyclinicalresearch|fremont|unitedstates",
          "facility": "Center for Dermatology Clinical Research, Inc.",
          "city": "Fremont",
          "country": "United States",
          "status": "NOT_REPORTED"
        }
      ]
    }
  }
}
```

---

**Relazione 4: Studio–Trattamento**
- **Cardinalità:** N:M nel dominio: uno studio esamina più trattamenti; uno stesso trattamento può comparire in studi differenti.
- **Scelta:** Embedding in `protocolSection.armsInterventionsModule.interventions`, con descrizioni e collegamenti ai gruppi.
- **Alternativa scartata (eventuale):** Collezione condivisa, che richiederebbe riconciliazione delle denominazioni e accessi aggiuntivi per OP3.
- **Operazioni che motivano la scelta:** OP3 consulta gli interventi; OP1 li acquisisce; OP6 corregge i dati contestuali.
- **Rischio al crescere dei dati:** Liste e descrizioni aumentano la dimensione, misurata al massimo a 3,31 MB (`NCT03688620`, entro 16 MB). Nomi uguali non garantiscono interventi identici. Le correzioni distinguono dati contestuali e condivisi.
- **Esempio:** Elemento dell'array degli interventi.

```json
{
  "type": "DRUG",
  "name": "Ruxolitinib Cream",
  "description": "Ruxolitinib cream will be applied twice daily for upto 48 weeks",
  "armGroupLabels": ["Ruxolitinib Cream"],
  "otherNames": ["Opzelura"]
}
```

## 3. Validazione (max 100 parole)

Validatori `$jsonSchema` (`strict`, `error`) in [`studies.validator.json`](schema/studies.validator.json), [`centers.validator.json`](schema/centers.validator.json) e [`sponsors.validator.json`](schema/sponsors.validator.json):
- `studies`: NCT e campi di consultazione obbligatori garantiscono interrogabilità; date BSON, stati/fasi enumerati e partecipanti interi non negativi prevengono valori incoerenti.
- `centers`: `_id` obbligatorio e coordinate GeoJSON controllate evitano errori geografici; l'anagrafica resta facoltativa se assente.
- `sponsors`: `_id`, nome, classe e `nameKey` obbligatori supportano identificazione e riconciliazione.

**Esempio di inserimento rifiutato:** [`homework1/schema/test_validators.js`](schema/test_validators.js) → `studio_codice_nct_errato` (`_id: "ERRATO_TEST"`) → `pattern` su `_id`:

```json
{
  "code": 121,
  "codeName": "DocumentValidationFailure",
  "message": "Document failed validation",
  "errInfo": {
    "failingDocumentId": "ERRATO_TEST",
    "details": {
      "operatorName": "$jsonSchema",
      "schemaRulesNotSatisfied": [{
        "operatorName": "properties",
        "propertiesNotSatisfied": [{
          "propertyName": "_id",
          "description": "Codice ClinicalTrials.gov: NCT seguito da otto cifre.",
          "details": [{
            "operatorName": "pattern",
            "specifiedAs": { "pattern": "^NCT[0-9]{8}$" },
            "reason": "regular expression did not match",
            "consideredValue": "ERRATO_TEST"
          }]
        }]
      }]
    }
  }
}
```

**Vincolo NON imposto e motivo:** `completionDateStruct` non è obbligatorio (manca in 13 studi); se presente, `date` deve essere una data BSON.

## 4. CRUD (max 80 parole)

| Operazione | File | OP di riferimento (sezione 1) |
|---|---|---|
| Inserimento | [`homework1/crud/create.py`](crud/create.py) | OP1 |
| Lettura | [`homework1/crud/read.py`](crud/read.py) | OP2–OP5 |
| Update su array annidato | [`homework1/crud/update.py`](crud/update.py) | OP6 |
| Upsert | [`homework1/crud/upsert.py`](crud/upsert.py) | OP1 |
| Cancellazione | [`homework1/crud/delete.py`](crud/delete.py) | OP6 |

**Coerenza dei dati duplicati:** Le anagrafiche (`centers`, `sponsors`) hanno `_id` immutabile e fungono da fonte di verità: OP6 aggiorna prima l'anagrafica (con `nameKey` e `aliasKeys` per OP1) e propaga i campi copiati in `studies` via `update_many` idempotenti. Lo stato resta locale alla singola partecipazione (`arrayFilters`); `sponsorIds` e `conditionSearchTerms` si rigenerano atomicamente. Eliminare uno studio conserva le anagrafiche, bloccate se referenziate. Su MongoDB standalone (senza transazioni), rieseguire la sincronizzazione ripristina la coerenza dopo interruzioni ([`homework1/crud/test_crud.py`](crud/test_crud.py)).

## 5. Indici (max 100 parole per indice)

Misure `explain("executionStats")` sui 259.037 documenti di `studies` (script in `homework1/indexes/`, output e inventario [`indici_finali.json`](explain/indici_finali.json) in `homework1/explain/`; 65,04 MiB per i 3 indici aggiuntivi; OP3 e `$lookup` usano `_id_`). Per OP4 e OP5, `nReturned`, `docsExamined`, `keysExamined` e `ms` provengono dalla sezione `$cursor` dell'explain su `studies`; in OP4 i 1.925 studi selezionati producono 443 centri distinti.

| Indice | OP servite | Stage prima → dopo | docsExamined prima → dopo | keysExamined | nReturned | ms prima → dopo | File explain |
|---|---|---|---|---|---|---|---|
| `idx_op2_esr` | OP2 | `COLLSCAN` → `IXSCAN` | 259.037 → 20 | 0 → 66 | 20 | 3.369 → 5 | [`op2_prima.json`](explain/op2_prima.json), [`op2_dopo.json`](explain/op2_dopo.json) |
| `idx_op4_location` | OP4 | `COLLSCAN` → `IXSCAN` | 259.037 → 1.925 | 0 → 1.925 | 1.925 | 3.318 → 173 | [`op4_prima.json`](explain/op4_prima.json), [`op4_dopo.json`](explain/op4_dopo.json) |
| `idx_op5_sponsor_ids` | OP5 | `COLLSCAN` → `IXSCAN` | 259.037 → 302 | 0 → 302 | 302 | 2.986 → 30 | [`op5_prima.json`](explain/op5_prima.json), [`op5_dopo.json`](explain/op5_dopo.json) |

**Indici composti – ordine dei campi (ESR) e motivazioni:**

- **`idx_op2_esr` (OP2):** ricerca di `neoplasms`, `RECRUITING`, almeno 100 partecipanti, primi 20 risultati. Segue ESR: uguaglianza su `conditionSearchTerms` e stato; ordinamento per data di prima pubblicazione decrescente e NCT crescente; intervallo su partecipanti. Indice multikey: usa `IXSCAN`, elimina `SORT` ed esamina 20 documenti (`FETCH` per proiezione). File: [`create_op2_index.js`](indexes/create_op2_index.js).
- **`idx_op4_location` (OP4):** centri a Boston (United States) in `RECRUITING`, senza filtro malattia. Comprende paese, città e stato della partecipazione per uguaglianza (paese prima di città per prefisso geografico). `$elemMatch` vincola i tre campi alla stessa sede combinando i limiti multikey. Restituisce 443 centri; `$lookup` usa `_id_` di `centers`. File: [`create_op4_index.js`](indexes/create_op4_index.js).
- **`idx_op5_sponsor_ids` (OP5):** studi di Incyte Corporation (`incyte`). Indice multikey su `sponsorIds` (identificativi deduplicati di sponsor principale e collaboratori): seleziona ogni studio una sola volta via `IXSCAN`; `FETCH` e `$facet` producono il riepilogo dai 302 studi. File: [`create_op5_index.js`](indexes/create_op5_index.js).

**Indice scartato (e perché) – `idx_op2_ers`:** dopo malattia e stato, colloca il numero di partecipanti prima di data e codice NCT. Forzando i due indici con `hint` sulla stessa query OP2 ([`compare_op2_indexes.py`](indexes/compare_op2_indexes.py), [`create_op2_ers_candidate.js`](indexes/create_op2_ers_candidate.js), [`op2_confronto_idx_op2_esr.json`](explain/op2_confronto_idx_op2_esr.json), [`op2_confronto_idx_op2_ers.json`](explain/op2_confronto_idx_op2_ers.json)), ERS esamina 4.939 chiavi (3 ms) e richiede `SORT`, mentre ESR esamina 66 chiavi (1 ms) senza `SORT` (20 documenti esaminati e restituiti in entrambi i casi). Si scarta ERS per questo caso misurato e si rimuove l'indice temporaneo.

## 6. Query e aggregation

Le tre query e le tre pipeline sono definite in [`homework1/queries/workload.py`](queries/workload.py) ed eseguite da [`homework1/queries/run_queries.py`](queries/run_queries.py) (risultati in `homework1/queries/results/`).

**Query**

| ID | Scopo e operatori | Funzione | OP |
|---|---|---|---|
| Q1 | Cerca studi per malattia (`neoplasms`), stato (`RECRUITING`) e soglia partecipanti (`$gte: 100`), proietta la scheda sintetica, ordina per prima pubblicazione DESC / NCT ASC e applica `limit(20)`. | `build_q1()` | OP2 |
| Q2 | Recupera la scheda completa di `NCT05750823` per uguaglianza su `_id`, comprese tutte le sedi con il rispettivo stato. | `build_q2()` | OP3 |
| Q3 | Cerca studi con sedi `RECRUITING` a Boston (United States) usando `$elemMatch` nel filtro e `$filter` nella proiezione; ordina per NCT ASC e applica `limit(20)`. | `build_q3()` | OP4 |

**Pipeline A1 (`build_a1()` – centri in reclutamento a Boston, OP4)**

| Stage | Ruolo (1 riga) |
|---|---|
| `$match` | Seleziona con `$elemMatch` gli studi con almeno una sede idonea. |
| `$unwind` | Genera una riga per ogni sede degli studi selezionati. |
| `$match` | Conserva le sedi che soddisfano i criteri di zona e reclutamento. |
| `$group` | Raggruppa per centro, conta gli studi e ne raccoglie i dati. |
| `$lookup` | Recupera l'anagrafica del centro dalla collezione `centers`. |
| `$unwind` | Estrae l'anagrafica e conserva il centro anche se questa manca. |
| `$project` | Restituisce localizzazione, coordinate, conteggio ed elenco degli studi. |

**L'ordine degli stage influisce sulle prestazioni?** Sì: il filtro precede l'espansione delle sedi e il raggruppamento limita il `$lookup` a uno per centro.

**Pipeline A2 (`build_a2()` – studi di `incyte` per stato, OP5)**

| Stage | Ruolo (1 riga) |
|---|---|
| `$match` | Seleziona gli studi con `incyte` nell'array `sponsorIds`. |
| `$group` | Raggruppa gli studi per stato complessivo e li conta. |
| `$project` | Restituisce lo stato in `status` e il conteggio in `count`. |

**L'ordine degli stage influisce sulle prestazioni?** Sì: il filtro indicizzato su `sponsorIds` riduce gli studi da raggruppare.

**Pipeline A3 (`build_a3()` – studi di `incyte` per fase, OP5)**

| Stage | Ruolo (1 riga) |
|---|---|
| `$match` | Seleziona gli studi con `incyte` nell'array `sponsorIds`. |
| `$project` | Deduplica le fasi e assegna `NOT_SPECIFIED` se la lista è vuota o assente. |
| `$unwind` | Genera una riga per ogni fase distinta dello studio. |
| `$group` | Raggruppa per fase e conta gli studi in ciascun gruppo. |
| `$project` | Restituisce la fase in `phase` e il conteggio in `count`. |

**L'ordine degli stage influisce sulle prestazioni?** Sì: deduplicare prima di `$unwind` evita righe ripetute per la stessa coppia studio–fase (la somma può superare il totale degli studi per gli studi multifase; `NA` resta distinto da `NOT_SPECIFIED`).

## 7. Riflessione critica e uso dell'AI (max 250 parole)

**Parti in cui è stata usata l'AI:** Abbiamo utilizzato l'AI per discutere alternative di modellazione e per preparare e rivedere parti degli script di validazione, CRUD e interrogazione. Per i validatori ci ha aiutato a costruire casi di prova: MongoDB ha accettato uno studio privo della data di fine e ha rifiutato uno studio con un numero negativo di partecipanti. Per gli indici ci ha aiutato a predisporre il confronto tra ESR ed ERS per OP2. A parità di 20 studi restituiti, abbiamo misurato 66 chiavi esaminate con ESR e 4.939 con ERS. Solo il secondo piano richiedeva uno stage `SORT`.

**Un suggerimento rifiutato e perché:** Per Q3 l'AI aveva suggerito di usare `$elemMatch` nella proiezione del campo annidato delle sedi. Durante l'esecuzione, MongoDB ha restituito l'errore 31275: `Cannot use $elemMatch projection on a nested field`. Abbiamo mantenuto `$elemMatch` nel filtro affinché paese, città e stato si riferissero alla stessa sede. Nella proiezione abbiamo usato `$filter` e verificato che ogni sede restituita soddisfacesse tutte e tre le condizioni.

**La decisione di cui siamo meno convinti:** La scelta più incerta riguarda la riconciliazione di centri e sponsor. Per i centri costruiamo una chiave dal nome e dalla localizzazione. Due grafie dello stesso ospedale possono produrre chiavi diverse, mentre due sedi con lo stesso nome nella stessa città possono essere accorpate. La normalizzazione rende il criterio riproducibile. Per stabilire se due record ambigui rappresentino davvero lo stesso ente resta necessaria la verifica di un revisore.