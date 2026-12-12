# Prove MongoDB per OP7 e OP8

Dalla radice del progetto, con HW1 caricato in `clinical_trials_db` e il container
MongoDB attivo (`docker compose -f homework1/docker-compose.yml up -d mongodb`),
eseguire i comandi seguenti.

**Windows (PowerShell):**

```powershell
.venv\Scripts\python homework2/mongodb/op7.py NCT03392025
.venv\Scripts\python homework2/mongodb/op8.py incyte stanforduniversity
.venv\Scripts\python homework2/mongodb/op8.py incyte oregonmedicalresearchcenter
.venv\Scripts\python homework2/mongodb/op8.py incyte shanjiaoluo
```

**macOS / Linux (bash/zsh):**

```bash
.venv/bin/python homework2/mongodb/op7.py NCT03392025
.venv/bin/python homework2/mongodb/op8.py incyte stanforduniversity
.venv/bin/python homework2/mongodb/op8.py incyte oregonmedicalresearchcenter
.venv/bin/python homework2/mongodb/op8.py incyte shanjiaoluo
```

Gli script leggono `clinical_trials_db`. La connessione predefinita è
`mongodb://localhost:27017`, configurabile tramite `MONGO_URI`.
*Nota:* poiché in HW1 non è presente un indice su `locations.centerId`, ogni esecuzione
di `op7.py` effettua scansioni complete su `studies` e può richiedere alcuni minuti.

- OP7 su `NCT03392025` (prima pagina) produce `NCT06124937` a distanza 1, poi
  `NCT04595942`, `NCT05086679` e `NCT05705089` a distanza 2. Ogni unità di distanza è
  un passaggio studio–centro–studio.
- OP8 `incyte`–`stanforduniversity` produce un cammino di due archi. Sono validi sia
  `NCT03801434` sia `NCT06551584` come studio intermedio.
- OP8 `incyte`–`oregonmedicalresearchcenter` produce un cammino di quattro archi.
  Un esempio verificato attraversa `NCT03874052`, `abbvie` e `NCT05283135`.
- OP8 `incyte`–`shanjiaoluo` produce una lista vuota entro quattro archi.

Per confrontare i cammini minimi controllare estremi, lunghezza e appartenenza degli
sponsor agli studi intermedi: l'ordine di visita può selezionare cammini diversi a
pari distanza.

## Paginazione di OP7

L'opzione `--page` accetta interi da 1 in poi (valore predefinito `1`).
Ogni pagina contiene fino a 20 studi distinti, in ordine crescente di distanza minima e,
a parità di distanza, di codice NCT. Una pagina oltre l'ultima restituisce `[]`.
Per pagine profonde può essere necessario esplorare entrambi i livelli.

Verifica sulla base HW1 con 259.037 studi:

**Windows (PowerShell):**

```powershell
.venv\Scripts\python homework2/mongodb/op7.py NCT05750823 --page 1
.venv\Scripts\python homework2/mongodb/op7.py NCT05750823 --page 2
.venv\Scripts\python homework2/mongodb/op7.py NCT05750823 --page 2932
.venv\Scripts\python homework2/mongodb/op7.py NCT05750823 --page 2933
```

**macOS / Linux (bash/zsh):**

```bash
.venv/bin/python homework2/mongodb/op7.py NCT05750823 --page 1
.venv/bin/python homework2/mongodb/op7.py NCT05750823 --page 2
.venv/bin/python homework2/mongodb/op7.py NCT05750823 --page 2932
.venv/bin/python homework2/mongodb/op7.py NCT05750823 --page 2933
```

Per `NCT05750823` il risultato completo ordinato per `(distance, nct)` contiene
58.624 studi, di cui 205 a distanza 1. Le pagine controllate coincidono con le
corrispondenti porzioni dell'insieme completo ordinato:

| Pagina | Studi | Primo NCT | Ultimo NCT |
|---:|---:|---|---|
| 1 | 20 | `NCT03392168` | `NCT03642639` |
| 2 | 20 | `NCT03654755` | `NCT04040192` |
| 2932 | 4 | `NCT07960095` | `NCT07960342` |
| 2933 | 0 | — | — |

Nel caso breve `NCT03392025`, la prima pagina contiene i quattro studi elencati sopra
e la seconda è vuota.