# Prove MongoDB per OP7 e OP8

Dalla radice del progetto, con HW1 caricato e MongoDB attivo, eseguire:

```bash
.venv/bin/python homework2/mongodb/op7.py NCT03392025
.venv/bin/python homework2/mongodb/op8.py incyte stanforduniversity
.venv/bin/python homework2/mongodb/op8.py incyte oregonmedicalresearchcenter
.venv/bin/python homework2/mongodb/op8.py incyte shanjiaoluo
```

Gli script leggono clinical_trials_db. La connessione predefinita è mongodb://localhost:27017, configurabile tramite MONGO_URI.

- OP7 produce NCT06124937 a distanza 1, poi NCT04595942, NCT05086679 e NCT05705089 a distanza 2. Ogni unità di distanza è un passaggio studio–centro–studio.
- OP8 Incyte–Stanford produce un cammino di due archi. Sono validi sia NCT03801434 sia NCT06551584 come studio intermedio.
- OP8 Incyte–Oregon produce un cammino di quattro archi. Un esempio verificato attraversa NCT03874052, abbvie e NCT05283135.
- OP8 Incyte–shanjiaoluo produce una lista vuota entro quattro archi.

Per confrontare i cammini minimi controllare estremi, lunghezza e appartenenza degli sponsor agli studi intermedi. L'ordine di visita può selezionare cammini diversi a pari distanza.
