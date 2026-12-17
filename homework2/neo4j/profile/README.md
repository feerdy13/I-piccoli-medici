# Riprodurre i PROFILE del capitolo 4

Tutti i comandi vanno eseguiti dalla **radice del repository**, con il grafo già importato nel database `neo4j` e senza scritture concorrenti. Usare la stessa istanza Neo4j in cui è stata eseguita l'importazione descritta nel [README principale di Homework 2](../../README.md).

I nuovi report vengono salvati in una directory temporanea separata da quelli della relazione. Al completamento della procedura restano `ONLINE` tutti i 4 vincoli di unicità e l'indice composito `centro_paese_citta`. I tempi possono variare tra esecuzioni.

## Scelta della modalità di esecuzione

| Modalità | Prerequisiti |
|---|---|
| Con Docker | Container `clinicaltrials_neo4j` attivo e grafo già importato nel relativo database `neo4j`. `cypher-shell` viene eseguito nel container. |
| Senza Docker | Istanza locale Neo4j 5 Community, versione 5.23 o successiva della serie 5.x (preferibilmente 5.26 LTS), attiva su `bolt://localhost:7687`, grafo già importato nel database `neo4j` e comando `cypher-shell` della distribuzione installata disponibile nel PATH. |

Scegliere la modalità e il sistema operativo, quindi copiare ed eseguire **un solo blocco completo** della sezione corrispondente. Le funzioni e le variabili definite all'inizio del blocco servono a tutte le misure successive.

La procedura confronta OP4, OP2, OP5, OP7 e la ricerca del centro tramite `centerId`. Per ogni coppia rimuove temporaneamente l'indice o il vincolo interessato, acquisisce il primo `PROFILE`, ripristina lo schema, attende la disponibilità degli indici e acquisisce il secondo `PROFILE`. Le funzioni di ripristino previste nei blocchi sono mantenute anche per la modalità locale.

## Avvio di Neo4j

**Con Docker — macOS/Linux e Windows PowerShell**

Dalla radice del repository eseguire:

```bash
docker compose -f homework1/docker-compose.yml up -d neo4j
```

Il grafo deve essere già stato caricato nell'istanza del container.

**Senza Docker — macOS/Linux e Windows PowerShell**

Se l'istanza locale contenente il grafo è già attiva, proseguire con le misure. Per riavviare l'istanza installata secondo il README principale di HW2, aprire un secondo terminale con gli strumenti Neo4j disponibili nel PATH ed eseguire:

```bash
neo4j console
```

Attendere il completamento dell'avvio e lasciare aperto il terminale del server. Dal terminale principale, nella radice del repository, verificare la connessione:

```bash
cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p clinicaltrials2026 "RETURN 1 AS connessione;"
```

La risposta deve contenere `connessione` con valore `1`. Se l'istanza locale usa una password diversa, sostituirla nel comando di verifica e nell'assegnazione della password all'inizio del blocco locale scelto.

## Esecuzione dei PROFILE

### Con Docker

La password viene letta da `NEO4J_AUTH` nel container, come nella procedura originale.

#### Windows PowerShell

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

#### macOS / Linux / WSL 2 (Bash)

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

### Senza Docker

Eseguire il blocco dal terminale del sistema operativo con `cypher-shell` disponibile nel PATH. I comandi usano `bolt://localhost:7687`, il database `neo4j` e l'utente `neo4j`, come il README principale di HW2. Usare le credenziali dell'istanza contenente il grafo già importato.

#### Windows PowerShell

La password è impostata nella variabile `$neo4jPass`. I file Cypher vengono eseguiti da `cypher-shell` locale tramite `-f`. Le istruzioni contenute in `$Query`, incluso il DDL letto dai file dello schema, vengono inviate tramite standard input per gestire anche testo su più righe. I report sono scritti in UTF-8 senza BOM.

```powershell
$ErrorActionPreference = "Stop"
$utf8NoBom = New-Object System.Text.UTF8Encoding $false
[Console]::OutputEncoding = $utf8NoBom
$OutputEncoding = $utf8NoBom

$reports = Join-Path ([IO.Path]::GetTempPath()) ("neo4j-profile-" + [Guid]::NewGuid().ToString("N").Substring(0, 8))
New-Item -ItemType Directory -Path $reports | Out-Null
Write-Host "Report: $reports"

$neo4jPass = "clinicaltrials2026"

function Invoke-Cypher {
  param([string]$Query, [string]$Parameters, [string]$QueryFile, [switch]$VerboseFormat)
  $argsList = @("-a", "bolt://localhost:7687", "-d", "neo4j", "-u", "neo4j", "-p", $neo4jPass)
  if ($VerboseFormat) { $argsList += @("--format", "verbose") }
  if ($Parameters) { $argsList += @("-P", $Parameters) }
  if ($QueryFile) {
    $argsList += @("-f", $QueryFile)
    & cypher-shell @argsList
  } else {
    $Query | & cypher-shell @argsList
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

#### macOS / Linux / WSL 2 (Bash)

La password è impostata nella variabile `neo4j_pass`. Eseguire il blocco con Bash. In WSL 2 i prerequisiti della modalità locale comprendono un comando `cypher-shell` utilizzabile nell'ambiente WSL e l'accesso all'istanza indicata dall'indirizzo Bolt.

```bash
(
  set -e
  set -o pipefail
  reports=$(mktemp -d "${TMPDIR:-/tmp}/neo4j-profile.XXXXXX")
  printf 'Report: %s\n' "$reports"

  neo4j_pass='clinicaltrials2026'

  cypher() {
    cypher-shell -a bolt://localhost:7687 -d neo4j -u neo4j -p "$neo4j_pass" "$@"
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

## Risultati e verifica finale

Ogni blocco stampa il percorso della directory dopo `Report:` e genera cinque coppie di file:

| Confronto | Prima | Dopo |
|---|---|---|
| OP4 | `OP4_before.txt` | `OP4_after.txt` |
| OP2 | `OP2_before.txt` | `OP2_after.txt` |
| OP5 | `OP5_before.txt` | `OP5_after.txt` |
| OP7 | `OP7_before.txt` | `OP7_after.txt` |
| Ricerca del centro | `centro_unico_before.txt` | `centro_unico_after.txt` |

La tabella finale prodotta da `SHOW INDEXES` deve riportare tutti gli indici in stato `ONLINE`.

Per ogni coppia confrontare l'operatore di accesso nella tabella del piano e
`Rows`, `DbHits` e `Time` nel riepilogo `PROFILE` (per `OP4_before.txt` e
`OP4_after.txt`, che includono le 443 righe di risultato, il piano è nelle
ultime ~48 righe del file).
