// OP8: un cammino minimo tra due sponsor distinti attraverso gli studi, al massimo 4 archi.
// Ammette entrambi i ruoli (lo stesso arco PARTECIPA_A) e restituisce un solo cammino.
// Parametri: partenza, arrivo (sponsorId). Zero righe se gli sponsor coincidono, se uno
// non esiste o se nessun cammino rispetta il limite.
// Casi di verifica (homework2/mongodb/README.md): incyte-stanforduniversity (2 archi),
//   incyte-oregonmedicalresearchcenter (4 archi).
//   cypher-shell -P "{partenza: 'incyte', arrivo: 'stanforduniversity'}" -f OP8.cypher
MATCH (da:Sponsor {sponsorId: $partenza}), (a:Sponsor {sponsorId: $arrivo})
WHERE da <> a
MATCH p = shortestPath((da)-[:PARTECIPA_A*..4]-(a))
RETURN [n IN nodes(p) | coalesce(n.sponsorId, n.nctId)] AS path, length(p) AS edges;
