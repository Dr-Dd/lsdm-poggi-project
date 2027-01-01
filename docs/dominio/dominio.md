# Dominio: poker online e frodi

## Il gioco, quanto basta
- **No-limit hold'em:** ogni giocatore riceve due carte coperte. Sul tavolo si scoprono poi cinque carte comuni, in tre momenti: flop (3), turn (1), river (1). A ogni giro si può passare la mano, vedere, puntare o rilanciare, fino a tutto il proprio stack.
- **Mano (hand):** una partita singola, da pochi secondi a un paio di minuti.
- **Posto (seat):** un giocatore in una mano. È la riga della tabella `seats`.
- **Livello (stakes):** 100NL significa che l'ingresso massimo tipico è 100 $, con bui da 0,50/1 $. In generale il big blind è un centesimo del livello.
- **Showdown:** se restano almeno due giocatori alla fine, le carte si mostrano. Altrimenti restano ignote (`????` nei file).
- **Sessione:** le mani che un giocatore gioca nella stessa seduta. Nei dati non c'è: la ricostruiamo noi con le pause.
- **Multi-tabling:** giocare a più tavoli insieme. È normale per i giocatori assidui, quindi da solo non è indizio di bot.

## Bot
Un bot gioca al posto di una persona. Gli indizi citati nei brevetti del settore sono tempi di risposta brevi e costanti anche nelle decisioni difficili, sedute lunghe senza cali e regole seguite con troppa coerenza.

Noi vediamo solo una parte di questi segnali:

| Segnale | Disponibile? |
|---|---|
| Tempo di risposta per ogni azione | No: i file hanno solo l'ora di inizio della mano |
| Durata delle sedute, pause, ore di gioco al giorno | Sì, dagli orari delle mani |
| Mani all'ora e tavoli contemporanei | Sì, tranne i tavoli su iPoker |
| Regolarità dello stile (frequenza di rilanci, chiamate, abbandoni) | Sì, dalla sequenza delle azioni |

Conseguenza: il nostro indicatore dice "seduta anomala", non "bot". Un professionista che gioca dieci ore su otto tavoli può risultare in cima alla classifica.

## Collusione
Due o più giocatori si accordano contro gli altri: si passano informazioni sulle carte, non si attaccano tra loro (soft play) o si trasferiscono fiches perdendo apposta (chip dumping).

- **Primo segnale, quello della proposta:** la coppia si trova allo stesso tavolo molto più spesso del previsto.
- **Limite:** chi gioca molto, allo stesso livello e negli stessi orari si incontra spesso per forza. Il numero atteso deve tenere conto di sito, livello e fascia oraria, altrimenti la classifica elenca solo i giocatori più attivi.
- **Segnali aggiuntivi ricavabili dai dati:** quanto spesso i due si affrontano davvero rispetto a quanto sono seduti insieme, e in che direzione passano i soldi tra loro.
- **Come si stima l'atteso, versione semplice:** per ogni sito, livello, giorno e ora, se `t_A` e `t_B` sono i tavoli usati da A e B e `T` i tavoli attivi, l'atteso è la somma di `t_A * t_B / T`. Si confronta poi con i tavoli in comune osservati. Si contano i tavoli e non le mani, perché le mani della stessa seduta non sono incontri indipendenti. Tutte le formule sono in [indicatori.md](indicatori.md).

## Niente etichette
Non sappiamo chi abbia barato davvero, quindi non si possono calcolare precisione e richiamo. Le frodi artificiali (estensione facoltativa) sono l'unico modo per misurare la qualità: è il primo extra da fare.

## Fonti
- [Brevetto US 8,360,838](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8360838) e [US 8,708,791](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/8708791): rilevamento di bot nel gioco online
- [Mazrooei, Archibald, Bowling, *Automating Collusion Detection in Sequential Games*, AAAI 2013](https://www.cs.ualberta.ca/~games/poker/publications/AAAI13.pdf)
- [Brevetto US 7,604,541](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/7604541): collusione, analisi di tutte le coppie allo stesso tavolo

Di brevetti e articolo sono stati consultati solo i riassunti: vanno letti prima di citarli nel report.
