// Controlli da eseguire dopo l'import: ogni riga deve dare 0 violazioni.
// Sostituiscono le regole dei validatori $jsonSchema di HW1 che Neo4j 5 Community
// non sa imporre: proprietà obbligatorie, tipi, testi non vuoti, valori ammessi,
// formato NCT, un solo sponsor principale per studio, un solo arco per coppia di nodi.
// Attenzione: in Cypher "x IS :: STRING" è vero anche se x manca; per le proprietà
// obbligatorie serve "IS :: STRING NOT NULL" e per liste senza elementi nulli
// serve "LIST<STRING NOT NULL>".
MATCH (s:Studio)
WHERE NOT (
  CASE WHEN s.nctId IS :: STRING NOT NULL THEN s.nctId =~ 'NCT[0-9]{8}' ELSE false END
  AND CASE WHEN s.briefTitle IS :: STRING NOT NULL THEN trim(s.briefTitle) <> '' ELSE false END
  AND coalesce(s.overallStatus IN ['ACTIVE_NOT_RECRUITING', 'COMPLETED', 'ENROLLING_BY_INVITATION',
      'NOT_YET_RECRUITING', 'RECRUITING', 'SUSPENDED', 'TERMINATED', 'UNKNOWN', 'WITHDRAWN'], false)
  AND s.studyFirstPostDate IS :: DATE NOT NULL
  AND CASE WHEN s.enrollmentCount IS NULL THEN true
           WHEN s.enrollmentCount IS :: INTEGER THEN s.enrollmentCount >= 0
           ELSE false END
  AND CASE WHEN s.phases IS NULL THEN true
           WHEN s.phases IS :: LIST<STRING NOT NULL> THEN size(s.phases) > 0
             AND all(f IN s.phases WHERE f IN
               ['EARLY_PHASE1', 'PHASE1', 'PHASE2', 'PHASE3', 'PHASE4', 'NA'])
           ELSE false END)
WITH count(s) AS n
RETURN 'Studio: proprietà, tipi, valori e formato NCT' AS controllo, n AS violazioni
UNION ALL
MATCH (s:Studio)
WHERE COUNT { (s)<-[r:PARTECIPA_A]-(:Sponsor) WHERE 'LEAD_SPONSOR' IN r.ruoli } <> 1
WITH count(s) AS n
RETURN 'Studio: un solo sponsor principale' AS controllo, n AS violazioni
UNION ALL
MATCH (:Sponsor)-[r:PARTECIPA_A]->(:Studio)
WHERE NOT CASE WHEN r.ruoli IS :: LIST<STRING NOT NULL> NOT NULL THEN size(r.ruoli) > 0
                 AND all(x IN r.ruoli WHERE x IN ['LEAD_SPONSOR', 'COLLABORATOR'])
               ELSE false END
WITH count(r) AS n
RETURN 'PARTECIPA_A: ruoli ammessi' AS controllo, n AS violazioni
UNION ALL
MATCH (:Studio)-[r:SI_SVOLGE_PRESSO]->(:Centro)
WHERE NOT coalesce(r.stato IN ['ACTIVE_NOT_RECRUITING', 'COMPLETED', 'ENROLLING_BY_INVITATION',
      'NOT_YET_RECRUITING', 'RECRUITING', 'SUSPENDED', 'TERMINATED', 'WITHDRAWN', 'NOT_REPORTED'], false)
WITH count(r) AS n
RETURN 'SI_SVOLGE_PRESSO: stato ammesso' AS controllo, n AS violazioni
UNION ALL
MATCH (s:Studio)
CALL (s) {
  MATCH (s)-[r]-(x)
  WITH x, type(r) AS tipo, count(*) AS archi
  WHERE archi > 1
  RETURN count(*) AS coppie
}
WITH sum(coppie) AS n
RETURN 'Archi ripetuti tra gli stessi nodi' AS controllo, n AS violazioni
UNION ALL
MATCH (sp:Sponsor)
WHERE NOT (
  all(v IN [sp.sponsorId, sp.name, sp.nameKey] WHERE
      CASE WHEN v IS :: STRING NOT NULL THEN trim(v) <> '' ELSE false END)
  AND coalesce(sp.class IN ['INDUSTRY', 'NIH', 'OTHER_GOV', 'FED', 'NETWORK', 'OTHER',
      'UNKNOWN', 'AMBIG', 'INDIV'], false))
WITH count(sp) AS n
RETURN 'Sponsor: codice, nomi e classe ammessa' AS controllo, n AS violazioni
UNION ALL
MATCH (c:Centro)
WHERE NOT (
  CASE WHEN c.centerId IS :: STRING NOT NULL THEN trim(c.centerId) <> '' ELSE false END
  AND all(v IN [c.facility, c.city, c.country] WHERE
      CASE WHEN v IS NULL THEN true WHEN v IS :: STRING THEN trim(v) <> '' ELSE false END)
  AND all(v IN [c.state, c.zip] WHERE v IS NULL OR v IS :: STRING)
  AND CASE WHEN c.geoPoint IS NULL THEN true
           WHEN c.geoPoint IS :: POINT THEN c.geoPoint.srid = 4326
             AND c.geoPoint.longitude >= -180 AND c.geoPoint.longitude <= 180
             AND c.geoPoint.latitude >= -90 AND c.geoPoint.latitude <= 90
           ELSE false END)
WITH count(c) AS n
RETURN 'Centro: codice, testi e coordinate WGS-84' AS controllo, n AS violazioni
UNION ALL
MATCH (t:TermineMalattia)
WHERE NOT CASE WHEN t.termine IS :: STRING NOT NULL THEN trim(t.termine) <> '' ELSE false END
WITH count(t) AS n
RETURN 'TermineMalattia: termine non vuoto' AS controllo, n AS violazioni;