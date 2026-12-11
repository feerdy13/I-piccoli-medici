// OP7: studi collegati a uno studio tramite centri condivisi, entro due passaggi.
// Un passaggio studio-centro-studio comprende due archi SI_SVOLGE_PRESSO: il pattern a
// lunghezza variabile arriva a 4 archi (i cammini di 1 e 3 archi finiscono su un Centro).
// La query chiede solo la lunghezza minima per ogni studio raggiunto: Neo4j la calcola con
// una visita in ampiezza (VarLengthExpand(Pruning,BFS)), senza elencare tutti i cammini.
// Parametri: nct (studio di partenza), pagina (da 1, 20 studi per pagina).
// Casi di verifica (homework2/mongodb/README.md): NCT03392025 e NCT05750823.
//   cypher-shell -P "{nct: 'NCT03392025', pagina: 1}" -f OP7.cypher
MATCH (s:Studio {nctId: $nct})
MATCH p = (s)-[:SI_SVOLGE_PRESSO*1..4]-(altro:Studio)
WHERE altro <> s
WITH altro, min(length(p)) / 2 AS distance
RETURN altro.nctId AS nct, distance
ORDER BY distance, nct
SKIP ($pagina - 1) * 20
LIMIT 20;
