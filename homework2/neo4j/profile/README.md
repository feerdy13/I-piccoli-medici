# Riprodurre i PROFILE del capitolo 4

Dalla radice del repository, con il grafo già importato nel database locale
`neo4j`, il container `clinicaltrials_neo4j` attivo (`docker ps`) e senza
scritture concorrenti, eseguire il blocco relativo al proprio sistema operativo.

I nuovi report vengono salvati in una directory temporanea separata da quelli
della relazione; al termine restano `ONLINE` tutti i 4 vincoli di unicità e
l'indice composito `centro_paese_citta`. I tempi possono variare tra esecuzioni.

## Windows (PowerShell)

```powershell
$ErrorActionPreference = "Stop"
$utf8NoBom = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom

$reports = Join-Path ([IO.Path]::GetTempPath()) ("neo4j-profile-" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $reports | Out-Null
Write-Host "Report: $reports"

$neo4jPass = (docker exec clinicaltrials_neo4j sh -c 'set -f; IFS=; printf %s ${NEO4J_AUTH#*/}').Trim()

function Invoke-Cypher {
  param([string]$Query, [string]$Parameters, [string]$QueryFile, [switch]$VerboseFormat)
  $argsList = @("exec", "-i", "clinicaltrials_neo4j", "cypher-shell", "-d", "neo4j", "-u", "neo4j", "-p", $neo4jPass)
  if ($VerboseFormat) { $argsList += @("--format", "verbose") }
  if ($Parameters) { $argsList += @("-P", $Parameters) }
  if ($QueryFile) {
    Get-Content $QueryFile -Raw -Encoding UTF8 | & docker @argsList
  } else {
    $argsList += $Query
    & docker @argsList
  }
  if ($LASTEXITCODE -ne 0) { throw "Errore cypher-shell (exit $LASTEXITCODE)" }
}

function Measure-Pair {
  param([string]$Name, [string]$DropDdl, [string]$CreateDdl, [string]$Parameters, [string]$QueryFile)
  $restored = $false
  try {
    Invoke-Cypher -Query $DropDdl | Out-Null
    $before = Invoke-Cypher -VerboseFormat -Parameters $Parameters -QueryFile $QueryFile
    [IO.File]::WriteAllLines((Join-Path $reports "${Name}_before.txt"), $before, $utf8NoBom)
    Invoke-Cypher -Query $CreateDdl | Out-Null
    Invoke-Cypher -Query "CALL db.awaitIndexes(300);" | Out-Null
    $restored = $true
    $after = Invoke-Cypher -VerboseFormat -Parameters $Parameters -QueryFile $QueryFile
    [IO.File]::WriteAllLines((Join-Path $reports "${Name}_after.txt"), $after, $utf8NoBom)
  } finally {
    if (-not $restored) {
      Invoke-Cypher -Query $CreateDdl | Out-Null
      Invoke-Cypher -Query "CALL db.awaitIndexes(300);" | Out-Null
    }
  }
}

$schema = "homework2/neo4j/schema"
$vincoli = Get-Content "$schema/vincoli.cypher" -Encoding UTF8
foreach ($op in @("OP2", "OP4", "OP5", "OP7")) {
  $raw = Get-Content "homework2/neo4j/queries/$op.cypher" -Raw -Encoding UTF8
  $profiled = ([regex]'(?m)^MATCH ').Replace($raw, "PROFILE`nMATCH ", 1)
  [IO.File]::WriteAllText((Join-Path $reports "$op.cypher"), $profiled, $utf8NoBom)
}

$centroQuery = Join-Path $reports "centro_unico.cypher"
[IO.File]::WriteAllText($centroQuery, "PROFILE MATCH (c:Centro {centerId: `$centerId})`nRETURN c.centerId AS centerId;`n", $utf8NoBom)

Measure-Pair -Name "OP4" -DropDdl "DROP INDEX centro_paese_citta IF EXISTS;" `
  -CreateDdl (Get-Content "$schema/indici.cypher" -Raw -Encoding UTF8) `
  -Parameters "{paese: 'United States', citta: 'Boston', malattia: null}" `
  -QueryFile (Join-Path $reports "OP4.cypher")
Measure-Pair -Name "OP2" -DropDdl "DROP CONSTRAINT termine_unico IF EXISTS;" `
  -CreateDdl (($vincoli | Where-Object { $_ -match '^CREATE CONSTRAINT termine_unico ' }) -join "`n") `
  -Parameters "{malattia: 'neoplasms', stato: 'RECRUITING', minPartecipanti: 100, pagina: 1}" `
  -QueryFile (Join-Path $reports "OP2.cypher")
Measure-Pair -Name "OP5" -DropDdl "DROP CONSTRAINT sponsor_unico IF EXISTS;" `
  -CreateDdl (($vincoli | Where-Object { $_ -match '^CREATE CONSTRAINT sponsor_unico ' }) -join "`n") `
  -Parameters "{sponsor: 'incyte'}" `
  -QueryFile (Join-Path $reports "OP5.cypher")
Measure-Pair -Name "OP7" -DropDdl "DROP CONSTRAINT studio_unico IF EXISTS;" `
  -CreateDdl (($vincoli | Where-Object { $_ -match '^CREATE CONSTRAINT studio_unico ' }) -join "`n") `
  -Parameters "{nct: 'NCT03392025', pagina: 1}" `
  -QueryFile (Join-Path $reports "OP7.cypher")
Measure-Pair -Name "centro_unico" -DropDdl "DROP CONSTRAINT centro_unico IF EXISTS;" `
  -CreateDdl (($vincoli | Where-Object { $_ -match '^CREATE CONSTRAINT centro_unico ' }) -join "`n") `
  -Parameters "{centerId: 'massachusettsgeneralhospitalid273608|boston|unitedstates'}" `
  -QueryFile $centroQuery

Invoke-Cypher -Query "SHOW INDEXES YIELD name, state RETURN name, state ORDER BY name;"
```

## macOS / Linux / WSL 2 (Bash)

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
`Rows`, `DbHits` e `Time` nel riepilogo `PROFILE` (per `OP4_before.txt` e
`OP4_after.txt`, che includono le 443 righe di risultato, il piano è nelle
ultime ~48 righe del file).