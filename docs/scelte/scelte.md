# Scelte e motivi

Ogni voce: cosa abbiamo scelto, perché, cosa abbiamo scartato.

## Dalla proposta (4 e 28 dicembre 2026)

**Spark per i tre job.** Sono elaborazioni batch su tutto lo storico, con grandi raggruppamenti e join. MapReduce scriverebbe su disco a ogni passo; un database singolo non risponde alla richiesta di distribuzione del corso.

**HDFS come archivio.** È il modulo Distributed Data Storage: blocchi, repliche, località. Un object store come MinIO sarebbe più attuale, ma perderebbe la località dei dati, che è parte di ciò che vogliamo mostrare.

**Iceberg sopra Parquet.** Parquet dà lettura per colonne. Iceberg aggiunge commit atomici, snapshot e l'elenco dei file, che semplici cartelle non hanno.

**Tre strati (raw, processed, curated).** Se cambia il parser si riparte dal grezzo; se cambia la definizione di sessione si riparte da `seats`, senza rileggere i file di testo.

**`seats` ripete ora, tavolo e livello della mano.** Occupa un po' di più, ma le due analisi non devono fare il join con `hands`. Con Parquet le colonne ripetute si comprimono molto.

**Dimensione ridotta = solo 100NL.** È l'unico modo semplice per avere tutti e sei i siti con una selezione per cartelle, quindi riproducibile e di dimensione nota. Una selezione per giorni taglierebbe le sessioni ai bordi; una casuale di mani romperebbe sessioni e coppie. Il limite è che un giocatore attivo su più livelli viene visto in parte: per questo gli indicatori si interpretano solo sul completo.

**Tre worker da 2 CPU e 4 GB.** Tre è il minimo per confrontare replica 2 e 3. Le CPU totali (8 con il coordinatore) sono i thread del portatile.

**Due confronti a nodo singolo.** A ha le risorse di un worker e mostra il limite del singolo nodo. B ha le risorse di tutti e tre e separa l'effetto della distribuzione da quello delle risorse in più. B può essere più veloce del cluster: è onesto dirlo prima.

**Requisito di disponibilità.** Su una sola macchina fisica il vantaggio di velocità può essere modesto. Sopravvivere alla perdita di un worker è invece qualcosa che un nodo singolo non può fare in nessun caso.

**Confronti a nodo singolo su disco locale, senza HDFS.** Un HDFS con un solo nodo aggiungerebbe lavoro inutile, e il corso chiede che il confronto non sia volutamente inefficiente.

## Preparazione dell'ambiente (28 dicembre 2026)

**Spark 4.1.4, non 4.2.** A lezione abbiamo usato la 4.2.0, ma Iceberg 1.12.0 ha un runtime solo fino a Spark 4.1.

**Hadoop 3.5.0.** Gira con Java 17, lo stesso di Spark: basta una sola immagine.

**Una sola immagine per tutti i nodi.** DataNode e worker Spark stanno nello stesso container, come su un vero nodo, così la località dei dati ha senso e il limite di memoria vale per il nodo intero.

**Catalogo JDBC su PostgreSQL.** Vedi [catalogo.md](catalogo.md).

**PostgreSQL senza password.** La porta non è esposta fuori dai container. Da non fare in un sistema vero.

**`submit.sh` uguale per tutte le configurazioni.** Il codice dei job non cambia tra cluster e confronti: cambiano solo le variabili d'ambiente.

**`pyarrow` e `pandas` nell'immagine.** Servono a `mapInArrow`, che passa i dati a Python per colonne. Nella prova ha ridotto il caricamento da 141 a 84 secondi.

**Scaricare solo HandHQ.** 1,86 GB invece di 13,9.

**File grezzi accorpati prima di HDFS.** 1.276 file piccoli hanno richiesto 155 secondi, gli stessi dati in 9 file 12 secondi. Le mani non cambiano. Il job legge il testo usando la riga vuota come separatore, così Spark può dividere i file grandi tra più task.

## Archiviazione (29 dicembre 2026)

**Sorgente e destinazione dei dati configurabili.** Il dataset completo non entra nel disco interno. Motivi, misure e limiti in [archiviazione.md](../benchmark/archiviazione.md).

## Indicatori di frode (1 gennaio 2027)

**Cinque formule.** Incontri, passaggio di fiches, guadagno comune, sedute anomale e vincite improbabili, ispirate ai documenti in `dominio/fonti`. Definizioni e limiti in [indicatori.md](../dominio/indicatori.md). Le vincite improbabili non erano nella proposta: costano un solo raggruppamento. Scartati per ora soft play e best-hand play, che richiedono l'ordine delle azioni tra due giocatori e le carte coperte.

**Incontri contati in tavoli, non in mani.** Una seduta insieme produce centinaia di mani in comune, che farebbero sembrare sospetta ogni coppia che si siede una volta allo stesso tavolo. Il costo è escludere iPoker, che non ha il tavolo.

**`invested` e `vpip` calcolati dal parser.** `winnings` non è il profitto e `calls` conta anche chi passa. Calcolarli al caricamento evita di conservare le azioni in `seats`; il costo è un caricamento più lento.

**`invested` nullo se i conti non tornano.** Scartare la mano toglierebbe incontri validi; tenere un importo sbagliato falserebbe i profitti.

## Job della collusione (1 gennaio 2027)

**Un tavolo è in comune solo se i due hanno giocato almeno una mano insieme.** Le fonti parlano di chi condivide il tavolo (RTS 11A) o gioca insieme (Mazrooei et al. 2013): due giocatori mai presenti nello stesso momento non possono accordarsi lì. Scartato: stesso tavolo nella stessa ora. Il costo è che l'atteso conta anche chi si alza prima che l'altro arrivi, quindi i punteggi sono un po' bassi: una coppia che si incontra per caso sta poco sotto lo zero.

**Punteggio del passaggio di fiches nullo se i due non si sono mai scambiati fiches.** La formula dà 0/0. Uno zero direbbe che gli scambi si compensano, che è un altro caso, e nasconderebbe coppie che forse evitano di affrontarsi. Chi combina i punteggi deve gestire il valore nullo.

**Self-join dentro partizioni per sito, giorno, ora e tavolo.** Ogni mano sta in una sola partizione, quindi le righe di coppie (95 milioni nel ridotto) si sommano sul posto e tra i nodi passano solo i totali parziali. Partizionare per mano sposterebbe molte più righe. Richiede `spark.sql.requireAllClusterKeysForCoPartition=false`, impostato dal job. Su iPoker, senza tavolo, le mani di un'ora finiscono tutte nella stessa partizione.

## Sessioni e analisi sui singoli giocatori (1 gennaio 2027)

**Una pausa di oltre 30 minuti chiude la sessione.** È il tempo dopo il quale GLI-19 chiede di autenticarsi di nuovo (v3.0, 2.5.4; v4.0, 3.3.4). È un argomento del job: resta da confrontare con la distribuzione delle pause nei dati.

**Tavoli contemporanei contati in finestre di 5 minuti, in media.** Contare i tavoli di tutta la seduta gonfia il numero per chi cambia tavolo. Una mano dura al massimo un paio di minuti, quindi un tavolo in uso compare in ogni finestra. Scartati: il massimo tra le finestre, che sale a 2 con un solo cambio; la sovrapposizione tra prima e ultima mano di ogni tavolo, sbagliata se il giocatore torna a un tavolo.

**Una seduta su più livelli resta intera.** Si confronta con quelle del livello con più mani. Dividerla accorcerebbe proprio le sedute lunghe che cerchiamo.

**Se il MAD è 0 si usa la media degli scarti assoluti.** Succede quando più di metà delle sedute ha lo stesso valore, per esempio un tavolo solo. Togliere l'attributo ignorerebbe il multi-tabling proprio dove è raro. Il costo è una misura meno robusta ai valori estremi.

**Regolarità solo con almeno 5 blocchi da 100 mani.** Nella simulazione di un gioco casuale con 2 blocchi, il 6,5% delle sedute sembra quasi perfettamente costante. Il costo è che poche sedute arrivano a 500 mani; per le altre il punteggio è la media degli attributi rimasti, come su iPoker senza i tavoli.

**Sedute sotto le 100 mani fuori da mediane e classifica.** Due mani a pochi secondi danno oltre mille mani all'ora, e le molte sedute brevi abbasserebbero la durata mediana. Restano in `curated.sessions`.

**Formula 4 invariata, anche se la regolarità pesa poco.** Usare il logaritmo di `R` o un peso maggiore sarebbe una scelta arbitraria, senza etichette per verificarla. Il punteggio di ogni attributo è salvato accanto al totale, quindi si può ordinare anche solo per regolarità.

**Valori nulli dove le formule non sono definite.** `R` se il VPIP è 0 o 1, `z` se la deviazione standard è 0.

## Da decidere
- Come trattare iPoker, che non ha tavoli né stack.
- Limiti di CPU e tempo massimo della proposta: le prove suggeriscono 0,5 CPU per worker e 55 minuti (vedi [fattibilita.md](../benchmark/fattibilita.md)).
