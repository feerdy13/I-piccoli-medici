// OP2 (HW1): studi di una malattia o di un gruppo, 20 per pagina, dal più recente.
// Parametri: malattia (obbligatorio), stato (null = tutti), minPartecipanti (null = nessuna
//   soglia), pagina (da 1). Come la query MongoDB di HW1, riceve il termine già normalizzato
//   (minuscolo, spazi singoli: normalize_condition_term in homework1/crud/read.py).
// Misure, come in HW1: malattia 'neoplasms', stato 'RECRUITING', minPartecipanti 100, pagina 1.
//   cypher-shell -P "{malattia: 'neoplasms', stato: 'RECRUITING', minPartecipanti: 100, pagina: 1}" -f OP2.cypher
MATCH (t:TermineMalattia {termine: $malattia})<-[:INDICIZZATO_CON]-(s:Studio)
WHERE ($stato IS NULL OR s.overallStatus = $stato)
  AND ($minPartecipanti IS NULL OR s.enrollmentCount >= $minPartecipanti)
RETURN s.nctId AS nctId, s.briefTitle AS briefTitle, s.overallStatus AS overallStatus,
       coalesce(s.phases, []) AS phases, s.studyFirstPostDate AS studyFirstPostDate,
       s.enrollmentCount AS enrollmentCount
ORDER BY studyFirstPostDate DESC, nctId ASC
SKIP ($pagina - 1) * 20
LIMIT 20;
