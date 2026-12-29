# Dove tenere i dati

Valutazione del 29 dicembre 2026, su un portatile Windows con Docker Desktop.

## Quanto spazio serve
| | Dataset ridotto | Dataset completo (stima) |
|---|---|---|
| Mani estratte | dentro il completo | 28 GB |
| Mani accorpate | 5,2 GB | 28 GB |
| HDFS, due copie dei dati grezzi | 10,5 GB | 56 GB |
| Tabelle Parquet, due copie | circa 0,6 GB | circa 3 GB |
| Nodi singoli A e B, una copia ciascuno | 10,5 GB | 56 GB |

Il completo richiede circa 115 GB di volumi Docker, oltre alle mani di partenza. I nodi singoli potrebbero condividere una copia sola: così si scende a circa 87.

Sul disco interno restano 47 GB: basta per il ridotto, non per il completo.

## Due scelte indipendenti
`scripts/use_storage.py` decide da dove si leggono le mani (`--data`) e dove HDFS e i nodi singoli scrivono (`--storage`). NameNode, catalogo e file temporanei restano sempre in volumi Docker: sono piccoli, e PostgreSQL richiede un file system Linux.

Ogni cartella di archiviazione è un lake separato, con volumi che prendono il nome dalla cartella. Così un NameNode non si trova mai con i blocchi di un altro.

## Quanto costa usare una cartella Windows
Stessa prova da 1 GB, 0,5 CPU per worker, disco interno in entrambi i casi:

| | Volumi Docker | Cartella Windows | Differenza |
|---|---|---|---|
| Cluster, 3 worker | 104 s | 138 s | +33% |
| Nodo singolo A | 193 s | 208 s | +7% |

Una sola ripetizione per la cartella Windows. Ogni lettura passa da Linux a Windows, e il cluster ne fa di più. **I tempi presi in posti diversi non si confrontano.**

HDFS vuole restringere i permessi della sua cartella (700), ma una cartella Windows non lo permette. In questa modalità il DataNode accetta quindi 777.

## Il disco esterno provato
SSD NVMe Micron da 512 GB in un case USB, collegato tramite un hub.

- **Velocità buona:** 27,8 GB copiati in 36 secondi, circa 765 MB/s. Lettura e confronto di tutti i file a 453 MB/s.
- **Collegamento instabile:** si è scollegato per 2-3 secondi tre volte in 23 minuti (16:29, 16:43, 16:52), sempre alla prima scrittura dopo alcuni minuti di inattività. Sotto carico continuo non è successo.
- **Effetto su Docker:** dopo ogni interruzione Docker perde il disco finché non viene riavviato, e può mostrare una cartella vuota senza errori.

La causa non è accertata. Il momento in cui accade fa pensare al risparmio energetico del case o dell'hub. Da provare, in ordine: porta USB-C del portatile senza hub, un altro cavo, sospensione selettiva USB disattivata.

## Decisione
- **Ora:** mani e volumi sul disco interno. Una copia verificata delle mani è anche sul disco esterno.
- **Quando il disco resta collegato per qualche ora:** le mani si leggono da lì, liberando 28 GB.
- **Per il dataset completo:** conviene spostare sul disco esterno l'intero archivio di Docker Desktop (Settings, Resources, Disk image location). I volumi restano su un file system Linux, quindi senza il rallentamento della cartella Windows. Riguarda però tutti i container del computer, che non partono se il disco è scollegato.
