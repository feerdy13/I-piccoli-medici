// Vincoli di unicità del grafo (capitolo 4). Ognuno crea anche un indice.
// Si creano prima dell'import: load_neo4j.py li esegue da questo file, perché
// MERGE e MATCH dell'import cercano i nodi per codice.
// Neo4j 5 Community offre solo vincoli di unicità; le altre regole dei
// validatori $jsonSchema di HW1 si verificano con controlli.cypher.
CREATE CONSTRAINT studio_unico IF NOT EXISTS FOR (s:Studio) REQUIRE s.nctId IS UNIQUE;
CREATE CONSTRAINT centro_unico IF NOT EXISTS FOR (c:Centro) REQUIRE c.centerId IS UNIQUE;
CREATE CONSTRAINT sponsor_unico IF NOT EXISTS FOR (sp:Sponsor) REQUIRE sp.sponsorId IS UNIQUE;
CREATE CONSTRAINT termine_unico IF NOT EXISTS FOR (t:TermineMalattia) REQUIRE t.termine IS UNIQUE;
