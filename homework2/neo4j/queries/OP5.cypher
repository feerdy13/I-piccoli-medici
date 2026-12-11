// OP5 (HW1): scheda di uno sponsor, i suoi studi con il ruolo, conteggi per stato e per fase.
// Corrisponde alla pipeline di aggregation OP5 di HW1 ($facet con totalDistinctStudies,
// byStatus, byPhase, studies). Ogni studio conta una volta per stato e una volta per
// ciascuna fase distinta; gli studi senza fasi vanno in NOT_SPECIFIED.
// Parametri: sponsor (sponsorId, senza spazi ai lati come nella pipeline MongoDB di HW1).
// Zero righe se lo sponsor non esiste.
// Misure, come in HW1: sponsor 'incyte'.
//   cypher-shell -P "{sponsor: 'incyte'}" -f OP5.cypher
MATCH (sp:Sponsor {sponsorId: $sponsor})
CALL (sp) {
  MATCH (sp)-[p:PARTECIPA_A]->(s:Studio)
  WITH s, p
  ORDER BY s.nctId
  RETURN count(s) AS totalDistinctStudies,
         collect({nctId: s.nctId, briefTitle: s.briefTitle, overallStatus: s.overallStatus,
                  phases: coalesce(s.phases, []), roles: p.ruoli}) AS studies
}
CALL (sp) {
  MATCH (sp)-[:PARTECIPA_A]->(s:Studio)
  WITH s.overallStatus AS status, count(*) AS n
  ORDER BY status
  RETURN collect({status: status, count: n}) AS byStatus
}
CALL (sp) {
  MATCH (sp)-[:PARTECIPA_A]->(s:Studio)
  UNWIND CASE WHEN size(coalesce(s.phases, [])) > 0 THEN s.phases
              ELSE ['NOT_SPECIFIED'] END AS phase
  WITH DISTINCT s, phase
  WITH phase, count(*) AS n
  ORDER BY phase
  RETURN collect({phase: phase, count: n}) AS byPhase
}
RETURN sp {.sponsorId, .name, .class, .nameKey} AS sponsor,
       totalDistinctStudies, byStatus, byPhase, studies;
