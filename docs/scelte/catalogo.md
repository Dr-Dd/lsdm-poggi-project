# Il catalogo Iceberg

La professoressa ha chiesto di illustrarne l'uso in dettaglio all'esame.

## Il problema che risolve
Una tabella Iceberg è un insieme di file Parquet su HDFS, descritto da file di metadati. Ogni scrittura crea **nuovi** file di metadati e non modifica i vecchi. Serve quindi un posto che dica quale sia la versione corrente: è il catalogo.

```
catalogo (PostgreSQL)     lake.full.processed.seats -> 00007.metadata.json
                                                          |
HDFS    metadata.json     schema, partizioni, elenco degli snapshot
          -> manifest list    una per snapshot
            -> manifest       elenco dei file, con minimo e massimo delle colonne
              -> file Parquet i dati
```

## Cosa succede quando un job scrive
1. Scrive i file Parquet su HDFS. Nessuno li vede ancora.
2. Scrive manifest, manifest list e un nuovo `metadata.json`.
3. Chiede al catalogo: "se la versione corrente è ancora la 7, passa alla 8". Con il catalogo JDBC è un `UPDATE` con condizione, in una transazione.
4. Se nel frattempo un altro job è passato alla 8, l'aggiornamento non trova la riga: Iceberg rilegge la versione nuova e riprova.

Se il job muore prima del punto 3, la tabella resta quella di prima. Restano solo file orfani da ripulire.

## Come lo usiamo
- **Nomi:** `lake.<dimensione>.<strato>.<tabella>`, per esempio `lake.full.processed.seats`. Si cambia dimensione cambiando un parametro.
- **Commit atomici:** il job delle sessioni non può leggere un caricamento a metà.
- **Snapshot:** ogni esperimento annota l'ID di quello che ha letto. `VERSION AS OF` permette di rileggerlo.
- **Un database per configurazione** (`iceberg`, `baseline_a`, `baseline_b`), così le tabelle dei confronti non si mescolano.

Si può mostrare dal vivo:

```
docker compose exec catalog psql -U iceberg -c "select * from iceberg_tables"
```

La colonna `metadata_location` è il puntatore; `previous_metadata_location` è quello precedente.

## Alternative
| Catalogo | Perché no |
|---|---|
| Hadoop (solo cartelle su HDFS) | Nessun servizio in più, ma il puntatore è un file e il commit si basa sulla rinomina atomica. Funziona su HDFS; mostra peggio il ruolo del catalogo |
| Hive Metastore | Un servizio Java e comunque un database: più memoria sul coordinatore |
| REST (Polaris, Lakekeeper) | La direzione più moderna, ma un servizio in più da gestire per due utenti |

## Domande probabili
- **È un punto singolo di guasto?** Sì, come il NameNode. La proposta lo dichiara: il requisito di disponibilità riguarda solo i worker.
- **Contiene i dati?** No, una riga per tabella. Se si perde, i dati restano su HDFS e le tabelle si possono registrare di nuovo dal loro `metadata.json`.
- **Rallenta le query?** No: si consulta una volta all'inizio della lettura e una alla fine della scrittura.
