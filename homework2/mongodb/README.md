# Prove MongoDB per OP7 e OP8

Dalla radice del progetto, con HW1 caricato e MongoDB attivo, eseguire:

```bash
.venv/bin/python homework2/mongodb/op7.py NCT03392025
.venv/bin/python homework2/mongodb/op8.py incyte stanforduniversity
.venv/bin/python homework2/mongodb/op8.py incyte oregonmedicalresearchcenter
.venv/bin/python homework2/mongodb/op8.py incyte shanjiaoluo
```

Gli script leggono clinical_trials_db. La connessione predefinita è mongodb://localhost:27017, configurabile tramite MONGO_URI.

- OP7 su NCT03392025 (prima pagina) produce NCT06124937 a distanza 1, poi NCT04595942, NCT05086679 e NCT05705089 a distanza 2. Ogni unità di distanza è un passaggio studio–centro–studio.
- OP8 Incyte–Stanford produce un cammino di due archi. Sono validi sia NCT03801434 sia NCT06551584 come studio intermedio.
- OP8 Incyte–Oregon produce un cammino di quattro archi. Un esempio verificato attraversa NCT03874052, abbvie e NCT05283135.
- OP8 Incyte–shanjiaoluo produce una lista vuota entro quattro archi.

Per confrontare i cammini minimi controllare estremi, lunghezza e appartenenza degli sponsor agli studi intermedi. L'ordine di visita può selezionare cammini diversi a pari distanza.


## Paginazione di OP7

L'opzione `--page` accetta interi da 1 in poi. Il valore predefinito è 1.
Ogni pagina contiene fino a 20 studi distinti, in ordine crescente di distanza
minima e, a parità di distanza, di NCT. Una pagina oltre l'ultima restituisce
`[]`. La dimensione della pagina limita i risultati restituiti. Per pagine
profonde può servire esplorare entrambi i livelli.

Verifica sulla base HW1 con 259.037 studi:

```bash
.venv/bin/python homework2/mongodb/op7.py NCT05750823 --page 1
.venv/bin/python homework2/mongodb/op7.py NCT05750823 --page 2
.venv/bin/python homework2/mongodb/op7.py NCT05750823 --page 2932
.venv/bin/python homework2/mongodb/op7.py NCT05750823 --page 2933
```

Per questo NCT il risultato completo di riferimento contiene 58.624 studi,
di cui 205 a distanza 1. Le pagine controllate coincidono con le corrispondenti
porzioni del risultato completo ordinato della versione precedente.

| Pagina | Studi | Primo NCT | Ultimo NCT |
|---:|---:|---|---|
| 1 | 20 | NCT03392168 | NCT03642639 |
| 2 | 20 | NCT03654755 | NCT04040192 |
| 2932 | 4 | NCT07960095 | NCT07960342 |
| 2933 | 0 | — | — |

Nel caso breve NCT03392025, la prima pagina contiene i quattro studi elencati
sopra e la seconda è vuota.
