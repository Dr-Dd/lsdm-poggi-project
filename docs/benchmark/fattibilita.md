# La proposta è fattibile?

Valutazione del 28 dicembre 2026, aggiornata il 29 con le prove alla corrente e quella sul dataset ridotto.

## Risposta breve
**Sì, con una correzione ai limiti di CPU.** Dati, architettura, catalogo e i tre job funzionano. Alla corrente il cluster è sempre più veloce di un nodo con le risorse di un worker, ma il margine dipende dai limiti: solo 1,2 volte con le 2 CPU della proposta, 1,9 volte con 0,5 CPU, che salgono a 2,2 sul dataset ridotto.

Con 0,5 CPU la prova da 5,2 GB stima per il dataset completo 33-36 minuti sul cluster e 76-78 sul nodo singolo A. Un tempo massimo di 70 minuti li distingue ancora, ma è vicino al nodo A: **55 minuti** sta a metà e lascia margine a entrambi.

## Cosa è stato misurato
Un prototipo minimo dei tre job (`prova-pilota.py`) su tutte le mani di Absolute Poker: 1.276 file, 0,97 GB, 6,8 milioni di posti. È un ventinovesimo del dataset completo. I file sono già accorpati in 9.

- **Nodo singolo A:** le risorse di un worker.
- **Nodo singolo B:** le risorse dei tre worker insieme.

Secondi, media di due ripetizioni del 29 dicembre:

| CPU per worker | Configurazione | CPU totali | Caricamento | Sessioni | Collusione | Totale | A batteria | Stima sul completo |
|---|---|---|---|---|---|---|---|---|
| 2 | Nodo singolo A | 2 | 33 | 13 | 16 | 62 | 139 | 30 min |
| 2 | **Cluster, 3 worker** | 6 | 27 | 12 | 12 | 51 | 204 | 24 min |
| 2 | Nodo singolo B | 6 | 22 | 8 | 9 | 39 | - | 19 min |
| 1 | Nodo singolo A | 1 | 53 | 20 | 22 | 94 | 156 | 45 min |
| 1 | **Cluster, 3 worker** | 3 | 34 | 16 | 14 | 64 | 138 | 31 min |
| 1 | Nodo singolo B | 3 | 24 | 10 | 12 | 46 | - | 22 min |
| 0,5 | Nodo singolo A | 0,5 | 107 | 41 | 46 | 193 | 371 | 93 min |
| 0,5 | **Cluster, 3 worker** | 1,5 | 57 | 23 | 23 | 104 | 220 | 50 min |
| 0,5 | Nodo singolo B | 1,5 | 45 | 19 | 21 | 85 | - | 41 min |

I tempi di ogni ripetizione sono in `prove-2026-12-29.csv`.

### Prova sul dataset ridotto (5,2 GB, 0,5 CPU per worker)
Tutte le mani 100NL dei sei siti. I conteggi sono esatti: 6.820.540 mani, 36.730.200 posti, 95.216.555 righe di coppie.

| Configurazione | Ripetizioni | Caricamento | Sessioni | Collusione | Totale | Stima sul completo |
|---|---|---|---|---|---|---|
| Nodo singolo A | 2 | 477 | 144 | 262 | 883 s | 76-78 min |
| **Cluster, 3 worker** | 2 | 223 | 75 | 107 | 406 s | 33-36 min |
| Nodo singolo B | 1 | 203 | 62 | 111 | 376 s | 32-33 min |

- Con 5,4 volte i dati il cluster impiega 3,9 volte il tempo: i costi fissi pesano meno. Per questo le stime scendono rispetto alla tabella sopra, che parte da 1 GB.
- Il vantaggio sul nodo A cresce da 1,9 a 2,2 volte, e la distanza dal nodo B scende all'8%.
- Il valore più alto della stima è proporzionale ai dati, il più basso toglie i costi fissi. Resta una stima: il completo è 5,3 volte più grande.

**Condizioni.** Portatile alla corrente in modalità "prestazioni migliori", CPU in media tra il 123% e il 140% della frequenza nominale, WSL con 20 GB, memorie della proposta, configurazioni alternate. Le due ripetizioni differiscono al massimo del 10%, e di meno dell'1% con 0,5 CPU. Il numero di righe è uguale in tutte le prove.

**La colonna "A batteria"** riporta la prova singola del 28 dicembre, con CPU tra il 46% e l'81% e memorie ridotte. Il suo risultato peggiore, il cluster a 204 secondi, veniva da quelle condizioni e non si è ripetuto.

**La stima sul completo** moltiplica per 29 il totale dei job. È grezza: non considera che con più dati la memoria può riempirsi e i job rallentare.

**Modalità energia.** In "massima efficienza energetica" la CPU resta al 40% anche alla corrente. Prima di ogni misura va impostata "prestazioni migliori".

## Perché il vantaggio dipende dai limiti
Tutti i worker sono sullo stesso processore, che ha 4 core fisici. Tre worker da 2 CPU ne chiedono 6: si contendono i core e rendono poco più di un nodo da 2. Sotto la capacità della macchina, invece, ogni worker ha davvero la sua quota.

**Il nodo singolo B resta più veloce del cluster**, di 1,2-1,4 volte, in tutte e tre le prove. A parità di risorse, distribuire costa: rete, repliche, coordinamento. Il vantaggio su A viene quindi dalle risorse che si aggiungono con altri nodi. Ciò che B non può dare è la disponibilità se la macchina si ferma.

Non è un errore del progetto. È noto che un sistema distribuito può perdere contro una macchina sola ben usata: è la tesi dell'articolo [*Scalability! But at what COST?*](https://www.usenix.org/node/189909) (McSherry, Isard, Murray, 2015), utile da citare. Anche i requisiti del corso dicono che con Docker si mostra il beneficio tra nodi **con risorse limitate**, non l'impossibilità su una macchina potente.

## Punto per punto
| Parte | Esito | Perché |
|---|---|---|
| Dataset | Fatto | Scaricato ed estratto, CRC corretti. Il ridotto ha 6.820.540 mani: la stima della proposta (6,8 milioni) è giusta |
| HDFS, Spark, Iceberg, catalogo | Funziona | 3 DataNode, 3 worker, replica 2, commit e lettura di versioni precedenti provati |
| I tre job | Fattibili | Il prototipo li esegue tutti e dà gli stessi risultati in ogni configurazione |
| Memoria: 4 GB per worker | Sufficiente | Nessun errore di memoria con i limiti della proposta; sul completo è da verificare |
| Disponibilità | Regge | Un worker spento durante le sessioni: pipeline conclusa, stesso numero di righe in ogni tabella, 212 s contro 138 |
| Tempo massimo di 45 minuti | Da cambiare | Con 2 CPU lo rispetterebbe anche il nodo singolo A (stima 30 minuti). Con 0,5 CPU distinguerebbe i due, ma 55 lascia più margine |
| Spazio su disco | Stretto | Vedi sotto |
| Confronto con baseline B (12 GB) | Funziona | Provato con WSL a 20 GB |

La prova di disponibilità è del 28 dicembre, a batteria e con 1 CPU per worker.

## Rischi e rimedi

**1. Con i limiti attuali il tempo distingue poco il cluster dal nodo singolo (medio).**
- Limitare i nodi sotto la capacità della macchina: con 0,5 CPU per worker il cluster è 1,9 volte più veloce del nodo singolo A (104 s contro 193).
- Misurare sempre alla corrente, in modalità "prestazioni migliori" e con poco altro aperto, con tre ripetizioni.
- Fissare il tempo massimo prima degli esperimenti finali, come già dice la proposta.
- Riserva: quattro macchine in affitto. Un server Hetzner CCX23 (4 vCPU, 16 GB) costa circa 0,14 euro l'ora secondo [una guida del 2026](https://www.bitdoze.com/hetzner-cloud-cost-optimized-plans/): per quattro macchine e 30-40 ore sono 17-22 euro. Il prezzo è cambiato più volte nel 2026 e va ricontrollato.

**2. I dati elaborati sono piccoli (medio).** I 6,8 milioni di posti occupano 50 MB in Parquet: `seats` completa starebbe in circa 1,5 GB. All'esame può arrivare la domanda "è davvero Big Data?". La risposta sta in ciò che i job generano: circa 194 milioni di posti e 500 milioni di righe di coppie. La frase della proposta sulla memoria vale per i dati grezzi, non per le tabelle.

**3. Il caricamento è oltre metà del tempo (medio).** Leggere testo in Python costa molto. Passare i dati per colonne (`mapInArrow`) ha già ridotto il job da 141 a 84 s. Un parser più veloce è la leva migliore.

**4. File piccoli (risolto).** Caricare su HDFS 1.276 file ha richiesto 155 s, in proporzione oltre un'ora per tutti. Accorpati in 9 file: 12 s. Lo fa `scripts/pack_raw.py`.

**5. iPoker (medio).** Niente tavolo né stack e orari poco affidabili, sul 22% delle mani. I bot si valutano lì senza il numero di tavoli, oppure iPoker si esclude da quell'analisi. Va scritto nel report.

**6. Spazio su disco (alto).** Sul disco interno il dataset completo non entra. Misure e alternative in [archiviazione.md](archiviazione.md).

**7. Risultati non verificabili (medio).** Senza etichette non si sa se le classifiche hanno senso. Le frodi artificiali andrebbero promosse da extra a parte del progetto, almeno in forma semplice.

## Cosa cambierei nella proposta prima di inviarla
1. **Limiti di CPU:** worker da 0,5 CPU invece di 2, coordinatore da 1, baseline A da 0,5 e baseline B da 1,5. La memoria resta com'è. Motivo da scrivere: i limiti restano sotto i 4 core fisici, così ogni nodo ha davvero la sua quota.
2. **Tempo massimo:** togliere "45 minuti" e scrivere che il valore sarà fissato dopo la prova pilota, tra il tempo del cluster e quello di un nodo singolo. Se si preferisce lasciare un numero, con mezzo core per worker quello coerente con le prove è 55 minuti.
3. **File grezzi:** dire che vengono accorpati prima di HDFS, invece che dal job di caricamento.
4. **iPoker:** una riga sul tavolo mancante, che rafforza la parte sulla "variety".

**Costo di questa scelta.** Gli esperimenti durano di più: al completo circa 35 minuti per il cluster e un'ora e un quarto per il nodo singolo A. Con tre ripetizioni sono circa 6 ore, da far girare di notte.

## Prossimi passi
1. Decidere le correzioni alla proposta con Leonardo e inviarla.
2. Scrivere il job di caricamento con il nuovo parser.
3. Trovare spazio per il dataset completo (vedi `archiviazione.md`).
