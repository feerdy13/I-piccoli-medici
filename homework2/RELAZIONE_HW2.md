# Relazione HW2 – Gruppo 5 (I piccoli medici)

**Componenti:** Gabriele Pannuto (IE22700110), Ferdinando Paparo (IE22700107), Pasquale Piccolo (IE22700104)

## 1. Workload esteso

| ID | Operazione | Tipo (R/W) | Frequenza stimata | Campi di filtro/ordinamento | Motivazione della stima (1 riga) |
|---|---|---|---|---|---|
| **OP2** (HW1) | Cercare studi per malattia o gruppo. Mostrare fino a 20 studi per pagina con titolo, stato, fase, data di prima pubblicazione e numero di partecipanti. | R | Alta | Termine di malattia o gruppo obbligatorio. Stato dello studio e soglia minima di partecipanti facoltativi. Ordinare per data di prima pubblicazione decrescente, poi per codice NCT crescente. | Ricerca per paziente. |
| **OP4** (HW1) | Consultare i centri che reclutano in una zona. Restituire ogni centro una sola volta, con localizzazione, studi corrispondenti e relativo conteggio. | R | Media | Paese, città e stato `RECRUITING` della stessa sede nello studio. Filtro facoltativo per malattia. Nessun ordinamento richiesto. | Ricerca locale mirata. |
| **OP5** (HW1) | Consultare la scheda di uno sponsor, gli studi associati e il ruolo ricoperto. Contare gli studi separatamente per stato e per fase. | R | Bassa | Identificativo dello sponsor. Includere sponsor principale e collaboratori. Contare ogni studio una volta in ciascun gruppo. Nessun ordinamento richiesto. | Esame di singoli enti. |
| **OP7** | Da uno studio, trovare altri studi collegati tramite centri condivisi. Un passaggio studio–centro–studio comprende due archi. | R | Bassa | NCT iniziale e pagina richiesta (da 1). Escludere lo studio iniziale. Entro due passaggi, restituire ogni NCT una sola volta con la distanza minima. Ordinare per distanza e poi per NCT crescenti. Mostrare fino a 20 studi per pagina. | Analisi occasionale. |
| **OP8** | Trovare un cammino minimo tra due sponsor distinti attraverso gli studi a cui partecipano. Restituire la sequenza di sponsor e studi e la lunghezza in archi. | R | Bassa | Identificativi dei due sponsor. Ammettere entrambi i ruoli e al massimo quattro archi. A parità di lunghezza restituire un solo cammino. Se nessuno soddisfa il limite, restituire zero righe. | Confronto tra due enti. |

## 2. Modellazione a grafo (max 120 parole per elemento)

**Diagramma:** [`Immagini/Grafo.png`](Immagini/Grafo.png) (esempio istanza Neo4j: [`Immagini/bloom-visualisation.png`](Immagini/bloom-visualisation.png))

![Diagramma del modello a grafo](Immagini/Grafo.png)

![Esempio estratto da Neo4j: lo studio NCT04055948](Immagini/bloom-visualisation.png)

*Figura 1 – Esempio estratto da Neo4j: lo studio `NCT04055948` con i suoi sponsor, centri e termini di malattia.*

**Elemento del dominio 1 (Studio):**
- **Scelta (nodo / relazione / proprietà / label):** Un nodo con label `Studio`, identificato da `nctId`, conserva titolo breve, stato complessivo, data di prima pubblicazione, numero di partecipanti e lista delle fasi.
- **Alternativa scartata:** Modellare stati e fasi come nodi richiederebbe attraversamenti aggiuntivi per filtrare e raggruppare gli studi.
- **Operazioni che motivano la scelta:** OP2 filtra e ordina gli studi; OP4 ne mostra i dati sintetici; OP5 raggruppa per stato e fase; OP7 e OP8 usano `nctId`.
- **Rischio al crescere dei dati (supernodi):** Uno studio multicentrico può collegare centinaia di centri, ampliando i candidati da esplorare in OP7.

---

**Elemento del dominio 2 (Centro clinico):**
- **Scelta (nodo / relazione / proprietà / label):** Un nodo con label `Centro`, identificato da `centerId`, conserva nome della struttura, paese, città, stato o regione, codice postale e coordinate quando presenti.
- **Alternativa scartata:** Duplicare il centro in ogni studio obbligherebbe a confrontare gli identificativi per riconoscere sedi condivise.
- **Operazioni che motivano la scelta:** OP4 filtra per paese e città senza duplicati; OP7 riconosce le sedi condivise tramite lo stesso nodo, anche senza coordinate.
- **Rischio al crescere dei dati (supernodi):** Un centro molto attivo diventa un supernodo (massimo 1.720 studi nel dataset), generando molti candidati già al primo passaggio di OP7.

---

**Elemento del dominio 3 (Sponsor):**
- **Scelta (nodo / relazione / proprietà / label):** Un nodo con label `Sponsor`, identificato da `sponsorId`, conserva denominazione, classe e nome normalizzato; l'identificativo resta stabile se la denominazione cambia.
- **Alternativa scartata:** Usare il nome come chiave separerebbe in nodi distinti le partecipazioni dello stesso ente con grafie diverse.
- **Operazioni che motivano la scelta:** OP5 recupera scheda e studi dello sponsor; OP8 usa gli identificativi per individuare gli estremi del cammino.
- **Rischio al crescere dei dati (supernodi):** Gli sponsor più attivi diventano supernodi (massimo 3.732 studi nel dataset), aumentando i record da aggregare in OP5 e gli studi da espandere in OP8.

---

**Elemento del dominio 4 (Termine di malattia):**
- **Scelta (nodo / relazione / proprietà / label):** Ogni valore distinto di `conditionSearchTerms` diventa un nodo `TermineMalattia` con proprietà `termine`, che conserva la forma normalizzata usata in MongoDB anche per i gruppi di malattie.
- **Alternativa scartata:** Una lista su `Studio` replicherebbe i termini e richiederebbe ricerche per appartenenza.
- **Operazioni che motivano la scelta:** OP2 raggiunge gli studi del termine cercato; OP4 usa lo stesso arco per il filtro facoltativo sulla malattia.
- **Rischio al crescere dei dati (supernodi):** Termini generici diventano supernodi (fino a 60.202 studi; 40.626 per `neoplasms`), lasciando decine di migliaia di studi da filtrare e ordinare in OP2.

---

**Elemento del dominio 5 (Studio – Centro clinico):**
- **Scelta (nodo / relazione / proprietà / label):** La relazione `SI_SVOLGE_PRESSO` collega `Studio` a `Centro`. La proprietà `stato` registra il reclutamento della coppia, usando `NOT_REPORTED` quando la fonte lo omette.
- **Alternativa scartata:** Porre lo stato su `Centro` sarebbe ambiguo, perché una sede può reclutare per uno studio e non per un altro.
- **Operazioni che motivano la scelta:** OP4 seleziona gli archi `RECRUITING`; OP7 attraversa due archi per passaggio studio–centro–studio, indipendentemente dallo stato.
- **Rischio al crescere dei dati (supernodi):** Più centri condivisi possono raggiungere lo stesso studio; OP7 conserva la distanza minima per NCT prima di paginare.

---

**Elemento del dominio 6 (Sponsor – Studio):**
- **Scelta (nodo / relazione / proprietà / label):** Una relazione `PARTECIPA_A` collega `Sponsor` a `Studio` per ogni coppia distinta; la lista `ruoli` contiene `LEAD_SPONSOR`, `COLLABORATOR` o entrambi.
- **Alternativa scartata:** Due tipi di relazione distinti creerebbero archi paralleli nei 28 studi in cui lo stesso ente ricopre entrambi i ruoli.
- **Operazioni che motivano la scelta:** OP5 espone i ruoli contando ogni studio una volta per gruppo; OP8 attraversa le partecipazioni nei due versi entro quattro archi.
- **Rischio al crescere dei dati (supernodi):** Sponsor intermedi molto attivi moltiplicano i cammini candidati in OP8, pur restando circoscritti dal limite di quattro archi.

---

**Elemento del dominio 7 (Studio – Termine di malattia):**
- **Scelta (nodo / relazione / proprietà / label):** La relazione `INDICIZZATO_CON` collega `Studio` a `TermineMalattia` con un unico arco privo di proprietà per ciascuna coppia distinta.
- **Alternativa scartata:** Separare gli archi per provenienza duplicherebbe la coppia quando più campi della fonte contengono lo stesso termine normalizzato.
- **Operazioni che motivano la scelta:** OP2 e il filtro facoltativo di OP4 verificano l'associazione con il termine di `conditionSearchTerms`, indipendentemente dalla sua origine.
- **Rischio al crescere dei dati (supernodi):** Su termini supernodo cresce il numero di archi incidenti, ma l'unicità della coppia impedisce di visitare due volte lo stesso studio dallo stesso termine.

---

**Corrispondenza tra i modelli:**

| Elemento MongoDB | Elemento Neo4j | Cosa cambia |
|---|---|---|
| Documento della collezione `studies` | Nodo `Studio` | Il codice `_id` diventa `nctId` e identifica lo stesso studio nei due modelli. |
| Moduli di identificazione, stato e disegno in `protocolSection` | Proprietà di `Studio` | Titolo breve, stato, fasi e numero di partecipanti sono proprietà del nodo. Le fasi rimangono una lista; la data di prima pubblicazione diventa di tipo `DATE`. |
| Campi non usati dal workload (descrizioni, criteri di eleggibilità, bracci e interventi, esiti, tipo di arruolamento, array originali delle malattie, `resultsSection`) | Nessun elemento | Non vengono importati, perché nessuna operazione di HW2 li usa. La scheda completa dello studio (OP3 di HW1) resta in MongoDB. |
| Documento della collezione `centers` | Nodo `Centro` | Il codice `_id` diventa `centerId`. Gli studi condividono la stessa anagrafica. Le coordinate, quando presenti, diventano un valore di tipo `POINT`. |
| Oggetti nell'array `locations` | Relazione `SI_SVOLGE_PRESSO` | Il riferimento `centerId` individua il centro di destinazione. Nome, città e paese si leggono dal nodo; lo stato della partecipazione si legge dall'arco. |
| Documento della collezione `sponsors` | Nodo `Sponsor` | Il codice `_id` diventa `sponsorId`. Denominazione, classe e nome normalizzato rimangono proprietà dell'ente. |
| Oggetto `leadSponsor` e array `collaborators` | Relazione `PARTECIPA_A` con proprietà `ruoli` | Lo sponsor principale e i collaboratori sono collegati allo studio. Nome e classe si leggono dal nodo. Se un ente ricopre entrambi i ruoli, un unico arco li conserva entrambi. |
| Array di riferimenti `sponsorIds` | Relazioni `PARTECIPA_A` entranti in `Studio` | Gli sponsor associati si individuano percorrendo gli archi verso i rispettivi nodi. L'array derivato diventa superfluo. |
| Array `conditionSearchTerms` | Nodo `TermineMalattia` e relazione `INDICIZZATO_CON` | Gli studi che contengono lo stesso termine normalizzato condividono il nodo corrispondente. Ogni coppia studio–termine genera un solo arco. |

## 3. Import (max 100 parole)

| Nodo/relazione | Numero di nodi/relazioni |
|---|---:|
| Nodo `Studio` | 259.037 |
| Nodo `Centro` | 457.361 |
| Nodo `Sponsor` | 59.391 |
| Nodo `TermineMalattia` | 78.807 |
| Relazione `SI_SVOLGE_PRESSO` | 1.310.516 |
| Relazione `PARTECIPA_A` | 407.890 |
| Relazione `INDICIZZATO_CON` | 2.112.295 |

**Eventuali trasformazioni e dati persi o duplicati:** Lo script [`homework2/neo4j/import/load_neo4j.py`](neo4j/import/load_neo4j.py) legge il database MongoDB di HW1. I documenti di `studies`, `centers` e `sponsors` diventano nodi; `locations`, `sponsorIds` e `conditionSearchTerms` diventano archi, mantenendo i conteggi di HW1. Ogni termine distinto diventa un nodo. Stato sede e ruoli passano sugli archi; data e coordinate diventano `DATE` e `POINT`. Le copie negli studi si scartano. Gli sponsor ripetuti generano un solo arco per coppia (28 studi con entrambi i ruoli, 7 con collaboratori duplicati). I campi inutilizzati restano solo in MongoDB.

## 4. Vincoli e indici

**Vincoli definiti:** Quattro vincoli di unicità in [`homework2/neo4j/schema/vincoli.cypher`](neo4j/schema/vincoli.cypher) su `Studio.nctId`, `Centro.centerId`, `Sponsor.sponsorId` e `TermineMalattia.termine` (ciascuno crea un indice `RANGE`).

**Cosa garantiva `$jsonSchema` e ora non è più garantito, e come lo si compensa:** Presenza, tipi, valori ammessi, coordinate e formato degli ID non sono vincolati in Neo4j 5 Community; l'import parte da dati già validati e gli 8 audit post-import verificano le regole elencate in [`homework2/neo4j/schema/controlli.cypher`](neo4j/schema/controlli.cypher) (unicità degli archi, sponsor principale unico e proprietà attese), con 0 violazioni nella prova.

| Indice | OP che lo usano | Neo4j Operatore prima → dopo | db hits prima → dopo | ms prima → dopo | File PROFILE |
|---|---|---|---:|---:|---|
| `centro_paese_citta` | OP4 | `NodeByLabelScan` → `NodeIndexSeek` | 960.758 → 45.939 | 183 → 125 | [`OP4_before.txt`](neo4j/profile/OP4_before.txt), [`OP4_after.txt`](neo4j/profile/OP4_after.txt) |
| `termine_unico` | OP2, OP4 | `NodeByLabelScan` → `NodeUniqueIndexSeek` | 265.217 → 107.604 | 178 → 63 | [`OP2_before.txt`](neo4j/profile/OP2_before.txt), [`OP2_after.txt`](neo4j/profile/OP2_after.txt) |
| `sponsor_unico` | OP5, OP8 | `NodeByLabelScan` → `NodeUniqueIndexSeek` | 123.020 → 4.239 | 215 → 65 | [`OP5_before.txt`](neo4j/profile/OP5_before.txt), [`OP5_after.txt`](neo4j/profile/OP5_after.txt) |
| `studio_unico` | OP7 | `NodeByLabelScan` → `NodeUniqueIndexSeek` | 518.117 → 44 | 246 → 32 | [`OP7_before.txt`](neo4j/profile/OP7_before.txt), [`OP7_after.txt`](neo4j/profile/OP7_after.txt) |
| `centro_unico` | Import | `NodeByLabelScan` → `NodeUniqueIndexSeek` | 914.723 → 2 | 223 → 9 | [`centro_unico_before.txt`](neo4j/profile/centro_unico_before.txt), [`centro_unico_after.txt`](neo4j/profile/centro_unico_after.txt) |

- **`centro_paese_citta`:** Indice composto su `Centro(country, city)`, definito in [`homework2/neo4j/schema/indici.cypher`](neo4j/schema/indici.cypher) e motivato da OP4. La ricerca su Boston, United States, passa da `NodeByLabelScan` a `NodeIndexSeek`. I nodi prodotti dall'operatore di accesso scendono da 457.361 a 1.735 e i DB hits da 960.758 a 45.939. Il tempo passa da 183 a 125 ms, mantenendo 443 centri restituiti.
- **`termine_unico`:** Indice del vincolo su `TermineMalattia.termine`, motivato da OP2 e dal filtro facoltativo di OP4. Cercando `neoplasms`, con stato `RECRUITING` e almeno 100 partecipanti, si passa da `NodeByLabelScan` a `NodeUniqueIndexSeek`. I nodi prodotti dall'operatore di accesso scendono da 78.807 a uno, i DB hits da 265.217 a 107.604 (residui dovuti all'espansione del supernodo da 40.626 studi) e il tempo da 178 a 63 ms, con 20 studi restituiti.
- **`sponsor_unico`:** Indice del vincolo su `Sponsor.sponsorId`, motivato da OP5 e dalla ricerca degli estremi del cammino in OP8. Per OP5 sullo sponsor `incyte`, l'accesso passa da `NodeByLabelScan` a `NodeUniqueIndexSeek`. I nodi prodotti dall'operatore di accesso scendono da 59.391 a uno, i DB hits da 123.020 a 4.239 e il tempo da 215 a 65 ms. Rimane una riga contenente la scheda aggregata dello sponsor.
- **`studio_unico`:** Indice del vincolo su `Studio.nctId`, motivato da OP7. Con `NCT03392025`, l'accesso passa da `NodeByLabelScan` a `NodeUniqueIndexSeek`. I nodi prodotti dall'operatore di accesso scendono da 259.037 a uno, i DB hits da 518.117 a 44 e il tempo da 246 a 32 ms. L'attraversamento in ampiezza richiede 32 DB hits in entrambi i piani. Restano quattro studi restituiti.
- **`centro_unico`:** Indice del vincolo su `Centro.centerId`, usato durante l'importazione per individuare il centro da collegare allo studio. Il `PROFILE` misura una ricerca per identificativo. L'accesso passa da `NodeByLabelScan` a `NodeUniqueIndexSeek`, con righe prodotte dall'operatore in calo da 457.361 a una. I DB hits complessivi scendono da 914.723 a 2 e il tempo da 223 a 9 ms. La query restituisce una riga in entrambi i piani.

## 5. Query in Cypher

| OP | File MongoDB | File Cypher | Più semplice da scrivere e perché (1 riga) |
|---|---|---|---|
| **OP2** | [`homework1/crud/read.py`](../homework1/crud/read.py) | [`homework2/neo4j/queries/OP2.cypher`](neo4j/queries/OP2.cypher) | Pari: MongoDB cerca il termine nell'array, Cypher segue una relazione. |
| **OP4** | [`homework1/crud/read.py`](../homework1/crud/read.py) | [`homework2/neo4j/queries/OP4.cypher`](neo4j/queries/OP4.cypher) | Cypher: un solo pattern al posto di `$unwind` e `$lookup`. |
| **OP5** | [`homework1/crud/read.py`](../homework1/crud/read.py) | [`homework2/neo4j/queries/OP5.cypher`](neo4j/queries/OP5.cypher) | Pari: i ruoli sono sull'arco, ma servono tre `CALL` al posto di `$facet`. |
| **OP7** | [`homework2/mongodb/op7.py`](mongodb/op7.py) | [`homework2/neo4j/queries/OP7.cypher`](neo4j/queries/OP7.cypher) | Cypher: un pattern a lunghezza variabile invece del ciclo in Python. |
| **OP8** | [`homework2/mongodb/op8.py`](mongodb/op8.py) | [`homework2/neo4j/queries/OP8.cypher`](neo4j/queries/OP8.cypher) | Cypher: `shortestPath` invece di due cicli in Python. |

## 6. Analisi comparativa (max 600 parole)

### Somiglianze

I due modelli rappresentano lo stesso insieme di studi, centri e sponsor e mantengono gli identificativi di HW1. Le verifiche sui dati caricati confermano la corrispondenza dei risultati nei casi provati. In OP2 coincidono l'ordine e i campi comuni dei primi 20 studi per `neoplasms`, con stato `RECRUITING` e almeno 100 partecipanti. In OP5, per `incyte`, coincidono i 302 studi, i ruoli e i conteggi per stato e fase.

### Differenze

MongoDB incorpora nello studio copie sintetiche di centri e sponsor e usa gli array `sponsorIds` e `conditionSearchTerms` per le ricerche. Neo4j rappresenta le associazioni con relazioni verso nodi condivisi. Lo stato di reclutamento della sede e i ruoli dello sponsor sono proprietà delle relazioni, perché dipendono dallo studio. Il grafo conserva le proprietà necessarie al workload, mentre il documento MongoDB conserva anche i dati della scheda completa.

### Esempi

Per OP4, a Boston entrambi i sistemi restituiscono 443 centri e 2.339 partecipazioni studio–centro. Per ogni centro coincidono gli NCT associati e il conteggio. MongoDB filtra le sedi incorporate e recupera l'anagrafica con `$lookup`. Cypher esprime la ricerca con un pattern tra centro e studio.

In OP7, da `NCT03392025` si raggiungono quattro studi, uno a distanza di un passaggio e tre a distanza di due. Coincidono anche le pagine 1 e 2932 per `NCT05750823`. In OP8 i casi verificati danno cammini minimi di due e quattro archi oppure zero risultati entro il limite. A parità di lunghezza minima, i due motori possono selezionare studi intermedi diversi.

### Vantaggi e limiti

Il documento MongoDB è adatto alla lettura della scheda completa di uno studio. Le copie sintetiche evitano alcuni recuperi delle anagrafiche, ma vanno aggiornate se cambia il dato originario. Neo4j condivide le anagrafiche ed esprime OP7 e OP8 direttamente con pattern a lunghezza variabile e `shortestPath`. In MongoDB le stesse operazioni richiedono più interrogazioni e logica Python. Nel grafo i centri e gli sponsor con molte partecipazioni possono ampliare il numero di candidati anche quando la profondità e la pagina sono limitate.

### Prestazioni delle query

Negli `explain` MongoDB con indici, OP2 riporta 5 ms. Per OP4 e OP5, la sezione `$cursor` riporta rispettivamente 173 e 30 ms e i documenti esaminati dallo stadio di accesso agli studi. I `PROFILE` Neo4j riportano 63, 125 e 65 ms per le tre query, oltre a 32 ms per OP7. Sono misure puntuali; documenti esaminati e DB hits descrivono attività diverse. Il confronto prima e dopo entro ciascun motore rende più chiaro l'effetto degli indici: in Neo4j l'indice composto di OP4 riduce i DB hits da 960.758 a 45.939, mantenendo 443 centri finali.

### Un'idea diffusa smentita o ridimensionata dai nostri dati

Si ritiene spesso che nei grafi gli indici sui nodi siano secondari; invece anche una query concisa può spendere gran parte del lavoro per trovare il nodo iniziale. In OP7, l'indice su `Studio.nctId` riduce i DB hits complessivi da 518.117 a 44, mentre l'espansione in ampiezza richiede 32 DB hits in entrambi i piani. Il guadagno deriva quindi dall'accesso allo studio di partenza, non dall'attraversamento.

## 7. Riflessione critica e uso dell'AI (max 250 parole)

**Parti in cui è stata usata l'AI:** Abbiamo usato l'AI generativa per preparare una prima versione del diagramma, discutere quali proprietà includere rispetto al workload, confrontare l'equivalenza tra query MongoDB e Cypher e rivedere la coerenza della relazione. Abbiamo verificato ogni proposta eseguendo lo script di importazione e le query, confrontando i piani `explain` in MongoDB e `PROFILE` in Neo4j.

**Un suggerimento rifiutato e perché:** L'AI aveva proposto di includere `enrollmentType` in `Studio` e `aliasKeys` in `Sponsor`, per avvicinare il grafo ai dati disponibili in MongoDB. Il tipo di arruolamento compare nell'output di OP2 in HW1, ma il workload di HW2 richiede il numero di partecipanti. In HW1 `aliasKeys` può conservare chiavi precedenti dopo una correzione anagrafica, anche per gli sponsor; in HW2, OP5 e OP8 individuano lo sponsor tramite `sponsorId`. Abbiamo quindi rimosso entrambe le proprietà dal diagramma per allinearlo ai campi importati e utilizzati in HW2.

**Cosa cambieremmo nel modello MongoDB dell'homework 1:** Ridurremmo le copie sintetiche delle anagrafiche negli studi. Per i centri conserveremmo il riferimento, lo stato della partecipazione e i campi geografici usati per filtrare OP4. Per gli sponsor conserveremmo i riferimenti e i ruoli, leggendo nome e classe dall'anagrafica quando servono. Questo ridurrebbe gli aggiornamenti da propagare dopo una correzione. Prima di adottare la modifica, misureremmo il costo dei recuperi aggiuntivi.