// OP4 (HW1): centri che reclutano in una zona; ogni centro una volta, con i suoi studi.
// Paese, città e stato RECRUITING riguardano la stessa sede: sono sul centro e sull'arco.
// Parametri: paese, citta (obbligatori), malattia (null = nessun filtro sulla malattia).
// Come la pipeline MongoDB di HW1, riceve paese e città senza spazi ai lati e la malattia
//   già normalizzata come in OP2.
// Misure, come in HW1: paese 'United States', citta 'Boston', malattia null.
//   cypher-shell -P "{paese: 'United States', citta: 'Boston', malattia: null}" -f OP4.cypher
MATCH (c:Centro {country: $paese, city: $citta})
      <-[sede:SI_SVOLGE_PRESSO {stato: 'RECRUITING'}]-(s:Studio)
WHERE $malattia IS NULL
   OR EXISTS { (s)-[:INDICIZZATO_CON]->(:TermineMalattia {termine: $malattia}) }
RETURN c.centerId AS centerId, c.facility AS facility, c.city AS city, c.state AS state,
       c.zip AS zip, c.country AS country, c.geoPoint AS geoPoint,
       count(s) AS studyCount,
       collect({nctId: s.nctId, briefTitle: s.briefTitle, overallStatus: s.overallStatus,
                phases: coalesce(s.phases, []), participationStatus: sede.stato}) AS studies;
