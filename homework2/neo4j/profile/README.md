# Riprodurre i PROFILE del capitolo 4

Dalla radice del repository, con il grafo già importato nel database locale
`neo4j` e senza scritture concorrenti, eseguire il blocco seguente in Bash.
Su Linux e macOS aprire Bash con `bash`. Su Windows usare Bash in WSL 2
con l'integrazione Docker Desktop attiva per la propria distribuzione.
In tutti i casi, `docker ps` deve mostrare il container `clinicaltrials_neo4j`
e il terminale deve essere aperto nella radice del repository.
I nuovi report vengono salvati in una directory temporanea separata da quelli
della relazione. I tempi possono variare tra esecuzioni.

```bash
(
  set -e
  set -o pipefail
  reports=$(mktemp -d "${TMPDIR:-/tmp}/neo4j-profile.XXXXXX")
  printf 'Report: %s\n' "$reports"

  cypher() {
    docker exec -i clinicaltrials_neo4j sh -c \
      'exec cypher-shell -d neo4j -u neo4j -p "${NEO4J_AUTH#*/}" "$@"' sh "$@"
  }

  restore() {
    cypher "$restore_ddl"
    cypher 'CALL db.awaitIndexes(300);'
  }

  measure_pair() {
    local name=$1 drop=$2 create=$3 parameters=$4 query_file=$5
    restore_ddl=$create
    trap restore EXIT
    cypher "$drop"
    cypher --format verbose -P "$parameters" < "$query_file" > "$reports/${name}_before.txt"
    restore
    trap - EXIT
    cypher --format verbose -P "$parameters" < "$query_file" > "$reports/${name}_after.txt"
  }

  schema=homework2/neo4j/schema
  for op in OP2 OP4 OP5 OP7; do
    awk '/^MATCH / && !done {print "PROFILE"; done=1} {print} END {if (!done) exit 1}' \
      "homework2/neo4j/queries/$op.cypher" > "$reports/$op.cypher"
  done

  measure_pair OP4 'DROP INDEX centro_paese_citta IF EXISTS;' \
    "$(cat "$schema/indici.cypher")" \
    "{paese: 'United States', citta: 'Boston', malattia: null}" "$reports/OP4.cypher"
  measure_pair OP2 'DROP CONSTRAINT termine_unico IF EXISTS;' \
    "$(awk '/^CREATE CONSTRAINT termine_unico /' "$schema/vincoli.cypher")" \
    "{malattia: 'neoplasms', stato: 'RECRUITING', minPartecipanti: 100, pagina: 1}" "$reports/OP2.cypher"
  measure_pair OP5 'DROP CONSTRAINT sponsor_unico IF EXISTS;' \
    "$(awk '/^CREATE CONSTRAINT sponsor_unico /' "$schema/vincoli.cypher")" \
    "{sponsor: 'incyte'}" "$reports/OP5.cypher"
  measure_pair OP7 'DROP CONSTRAINT studio_unico IF EXISTS;' \
    "$(awk '/^CREATE CONSTRAINT studio_unico /' "$schema/vincoli.cypher")" \
    "{nct: 'NCT03392025', pagina: 1}" "$reports/OP7.cypher"
  cat > "$reports/centro_unico.cypher" <<'CYPHER'
PROFILE MATCH (c:Centro {centerId: $centerId})
RETURN c.centerId AS centerId;
CYPHER
  measure_pair centro_unico 'DROP CONSTRAINT centro_unico IF EXISTS;' \
    "$(awk '/^CREATE CONSTRAINT centro_unico /' "$schema/vincoli.cypher")" \
    "{centerId: 'massachusettsgeneralhospitalid273608|boston|unitedstates'}" "$reports/centro_unico.cypher"

  cypher 'SHOW INDEXES YIELD name, state RETURN name, state ORDER BY name;'
)
```

Per ogni coppia confrontare l'operatore di accesso nella tabella del piano e
`Rows`, `DbHits` e `Time` nel riepilogo PROFILE.
