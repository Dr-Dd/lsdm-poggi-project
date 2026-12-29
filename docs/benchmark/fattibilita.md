# La proposta è fattibile?

Valutazione del 28 dicembre 2026.

## Risposta breve
**Sì, con una correzione.** Dati, architettura, catalogo e i tre job funzionano. Il punto debole è dimostrare che la distribuzione serve per rispettare un tempo massimo: con i limiti scritti nella proposta, sul portatile a batteria il cluster non è risultato più veloce di un nodo singolo. Il requisito di disponibilità invece regge già.

Prima dell'invio conviene cambiare i limiti di CPU. Il tempo massimo va fissato solo dopo una prova con il portatile collegato alla corrente.

## Cosa ho misurato
Un prototipo minimo dei tre job (`prova-pilota.py`) su tutte le mani di Absolute Poker: 1.276 file, 0,97 GB, 6,8 milioni di posti. È un ventinovesimo del dataset completo.

Secondi per job, con i file già accorpati:

| Configurazione | Caricamento | Sessioni | Collusione | Totale |
|---|---|---|---|---|
| Nodo singolo, 2 CPU (baseline A della proposta) | 77 | 29 | 34 | 139 |
| Cluster 3 x 2 CPU (proposta) | 73 | 87 | 44 | 204 |
| Nodo singolo, 1 CPU | 86 | 35 | 35 | 156 |
| Cluster 3 x 1 CPU | 72 | 32 | 34 | 138 |
| Nodo singolo, 0,5 CPU | 205 | 80 | 86 | 371 |
| Cluster 3 x 0,5 CPU | 124 | 47 | 49 | 220 |

**Quanto fidarsi.** Poco sui valori assoluti: una sola ripetizione, portatile a batteria con la CPU tra il 46% e l'81% della frequenza nominale, WSL con 6 GB, executor da 640 MB invece di 2 GB, altri programmi aperti. Gli 87 secondi delle sessioni sono probabilmente un'oscillazione: la stessa prova con i file non accorpati ne aveva richiesti 32. Le conclusioni qui sotto si basano sulle differenze grandi.

## Perché il cluster non va più veloce
Tutti i worker sono sullo stesso processore. Il lavoro totale della prima fase del caricamento, sommando i task, passa da 56 s con 1 core a 123 s con 3 e 248 s con 6 thread: aggiungere core rallenta gli altri. Il portatile ha 4 core fisici, e a batteria anche un limite di potenza.

Non è un errore del progetto. È noto che un sistema distribuito può perdere contro una macchina sola ben usata: è la tesi dell'articolo [*Scalability! But at what COST?*](https://www.usenix.org/node/189909) (McSherry, Isard, Murray, 2015), utile da citare. Anche i requisiti del corso dicono che con Docker si mostra il beneficio tra nodi **con risorse limitate**, non l'impossibilità su una macchina potente.

## Punto per punto
| Parte | Esito | Perché |
|---|---|---|
| Dataset | Fatto | Scaricato ed estratto, CRC corretti. Il ridotto ha 6.820.540 mani: la stima della proposta (6,8 milioni) è giusta |
| HDFS, Spark, Iceberg, catalogo | Funziona | 3 DataNode, 3 worker, replica 2, commit e lettura di versioni precedenti provati |
| I tre job | Fattibili | Il prototipo li esegue tutti e dà gli stessi risultati in ogni configurazione |
| Memoria: 4 GB per worker | Sufficiente | Uso massimo osservato: circa 1,3 GB per worker, 3,4 GB nel nodo singolo |
| Disponibilità | Regge | Un worker spento durante le sessioni: pipeline conclusa, stesso numero di righe in ogni tabella, 212 s contro 138 |
| Tempo massimo di 45 minuti | Non dimostrato | In proporzione 65-75 minuti sul completo, sia per il cluster sia per il nodo singolo |
| Spazio su disco | Stretto | Vedi sotto |
| Confronto con baseline B (12 GB) | Non ancora provabile | Serve alzare la memoria di WSL |

La proporzione è una stima grezza: moltiplica per 29 tempi che contengono anche l'avvio dei job, e non conta gli effetti della memoria piena.

## Rischi e rimedi

**1. Il tempo non distingue il cluster dal nodo singolo (alto).**
- Limitare i nodi sotto la capacità della macchina. Con mezzo core per worker il totale resta a 1,5 core e i worker si disturbano meno: nella prova il cluster è stato 1,7 volte più veloce (220 s contro 371). In proporzione, sul completo sono circa 1 ora e 45 contro 3 ore: un tempo massimo in mezzo li distingue.
- Misurare sempre con il portatile alla corrente e nient'altro aperto, con tre ripetizioni.
- Fissare il tempo massimo dopo la prova e prima degli esperimenti finali, come già dice la proposta.
- Riserva: quattro macchine in affitto. Un server Hetzner CCX23 (4 vCPU, 16 GB) costa circa 0,14 euro l'ora secondo [una guida del 2026](https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/): per quattro macchine e 30-40 ore sono 17-22 euro. Il prezzo è cambiato più volte nel 2026 e va ricontrollato.

**2. I dati elaborati sono piccoli (medio).** I 6,8 milioni di posti occupano 50 MB in Parquet: `seats` completa starebbe in circa 1,5 GB. All'esame può arrivare la domanda "è davvero Big Data?". La risposta sta in ciò che i job generano: circa 194 milioni di posti e 500 milioni di righe di coppie. La frase della proposta sulla memoria vale per i dati grezzi, non per le tabelle.

**3. Il caricamento è oltre metà del tempo (medio).** Leggere testo in Python costa molto. Passare i dati per colonne (`mapInArrow`) ha già ridotto il job da 141 a 84 s. Un parser più veloce è la leva migliore.

**4. File piccoli (risolto).** Caricare su HDFS 1.276 file ha richiesto 155 s, in proporzione oltre un'ora per tutti. Accorpati in 9 file: 12 s. Lo fa `scripts/pack_raw.py`.

**5. iPoker (medio).** Niente tavolo né stack e orari poco affidabili, sul 22% delle mani. I bot si valutano lì senza il numero di tavoli, oppure iPoker si esclude da quell'analisi. Va scritto nel report.

**6. Spazio su disco (medio).** Liberi 96 GB. Servono circa 56 GB per i dati grezzi in doppia copia, più 28 GB dei file estratti e altri 28 di quelli accorpati. Rimedio: dopo l'accorpamento cancellare i file estratti, e dopo il caricamento su HDFS quelli accorpati. Si possono sempre riscaricare. Il disco virtuale di Docker cresce e non si restringe da solo.

**7. Risultati non verificabili (medio).** Senza etichette non si sa se le classifiche hanno senso. Le frodi artificiali andrebbero promosse da extra a parte del progetto, almeno in forma semplice.

## Cosa cambierei nella proposta prima di inviarla
1. **Limiti di CPU:** worker da 0,5 CPU invece di 2, coordinatore da 1, baseline A da 0,5 e baseline B da 1,5. La memoria resta com'è. Motivo da scrivere: i limiti restano sotto i 4 core fisici, così ogni nodo ha davvero la sua quota.
2. **Tempo massimo:** togliere "45 minuti" e scrivere che il valore sarà fissato dopo la prova pilota, tra il tempo del cluster e quello di un nodo singolo. Se si preferisce lasciare un numero, con mezzo core per worker quello coerente con la prova è circa 2 ore.
3. **File grezzi:** dire che vengono accorpati prima di HDFS, invece che dal job di caricamento.
4. **iPoker:** una riga sul tavolo mancante, che rafforza la parte sulla "variety".

**Costo di questa scelta.** Gli esperimenti diventano lunghi: al completo circa 1 ora e 45 per il cluster e 3 ore per il nodo singolo, per tre ripetizioni. Sono circa 15 ore solo per queste due configurazioni, da far girare di notte. Un parser più veloce le riduce.

## Prossimi passi
1. Alzare la memoria di WSL a 20 GB e ripetere la prova alla corrente.
2. Decidere le correzioni alla proposta con Leonardo e inviarla.
3. Scrivere il job di caricamento con il nuovo parser.
