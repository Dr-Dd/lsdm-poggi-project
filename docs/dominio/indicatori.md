# Indicatori di frode

Le formule scelte il 1 gennaio 2027 per i job di analisi. Le prime tre sono calcolate da `jobs/collusion.py`, la 4 da `jobs/sessions.py` e `jobs/anomalous_sessions.py`, la 5 da `jobs/win_rate.py`.

Sono punteggi per ordinare i casi da guardare, non prove né probabilità. Non avendo etichette, la loro qualità si può misurare solo con le frodi artificiali.

## Il profitto
Tutti gli importi sono in big blind, per confrontare livelli diversi:

`net = (winnings - invested) / big_blind`

`winnings` è quanto il giocatore ha raccolto dal piatto, `invested` quanto ci ha messo, ante comprese. Il parser ricostruisce `invested` dalle azioni. Se i conti della mano non tornano (vincite oltre il piatto, o più del 10% mancante) `invested` è nullo: la mano resta utile per gli incontri, non per i soldi.

## Le formule

| # | Segnale | Formula | Fonte |
|---|---|---|---|
| 1 | La coppia si incontra troppo spesso | `z = (O - E) / sqrt(E)`, con `E = somma di t_A * t_B / T` | RTS 11A: "players who frequently share the same tables" |
| 2 | Passaggio di fiches (chip dumping) | `z = somma(D) / sqrt(somma(D^2))`, con `D = F(A->B) - F(B->A)` | RTS 11A; GLI-19 v3.0, A.8.1 |
| 3 | La coppia guadagna a spese degli altri | `J = media(net_A + net_B insieme) - (w_A + w_B)` | Idea di Mazrooei et al. 2013, adattata |
| 4 | Seduta simile a un bot | media di `max(0, (x - mediana) / (1,4826 * MAD))` sugli attributi | GLI-19 v3.0, A.8.1 c; GLI-19 v4.0, "Suspicious Player Activity" |
| 5 | Vincite improbabili | `z = sqrt(n) * media(net) / dev_std(net)` | Caso Ultimate Bet (Kahnawake 2009); RTS 11A: "unusual gameplay statistics" |

**1. Incontri.** Si somma su ogni combinazione di sito, livello, giorno e ora. `t` sono i tavoli usati dal giocatore, `T` quelli attivi, `O` i tavoli in comune, cioè quelli dove i due hanno giocato almeno una mano insieme. Si contano i tavoli e non le mani perché una sola seduta insieme produce centinaia di mani in comune, che non sono incontri indipendenti. iPoker è escluso: non ha il tavolo.

**2. Passaggio di fiches.** In ogni mano `F(i->j) = guadagno_j * perdita_i / somma delle perdite`: il guadagno di chi vince si divide tra chi perde, in proporzione, e il rake resta fuori. Anche un giocatore forte contro uno debole ha un punteggio alto, quindi va letto insieme al primo. Se i due non si sono mai scambiati fiches il punteggio è nullo.

**3. Guadagno comune.** `w` è il `net` medio del giocatore nelle mani senza l'altro. Il passaggio di soldi dentro la coppia si annulla nella somma: resta ciò che la coppia toglie agli altri. Non è il punteggio dell'articolo, che richiede di stimare il valore di ogni stato del gioco.

**4. Seduta anomala.** Il confronto è dentro lo stesso sito e livello. Attributi: durata, mani all'ora, tavoli contemporanei (non su iPoker) e regolarità. Per la regolarità si divide la seduta in blocchi di 100 mani e si calcola `R = var(VPIP dei blocchi) / (p(1 - p) / 100)`, dove `p` è il VPIP della seduta: un valore basso indica un gioco troppo costante, quindi nel punteggio il segno si inverte. MAD è la mediana degli scarti assoluti dalla mediana.

- **Tavoli contemporanei:** tavoli diversi in ogni finestra di 5 minuti della seduta, in media.
- **Livello:** quello con più mani; a parità, il più alto.
- **MAD uguale a 0:** al posto di `1,4826 * MAD` si usa `1,2533 * media degli scarti assoluti dalla mediana`. Se è 0 anche quella, l'attributo vale 0.
- **Campione minimo:** 100 mani per entrare nelle mediane e in classifica, 5 blocchi completi per la regolarità. Un attributo mancante resta fuori dalla media.
- **`R` è nullo** se `p` è 0 o 1. La varianza è quella campionaria (`n - 1`), come nella formula 5: con un gioco casuale `R` vale in media 1.
- **Limite:** `R` non scende sotto 0, quindi la regolarità pesa poco. Nella simulazione di un gioco casuale con VPIP 0,25 il suo punteggio non supera 1,4 con 5 blocchi e 3,1 con 20, mentre la durata non ha un massimo. Il gioco troppo costante va cercato ordinando per il punteggio della sola regolarità.
- **Fonti:** la v3.0 chiede di individuare i bot, senza dire come. La v4.0 elenca tra i segnali "irregular gameplay patterns", "unusual gameplay volumes" e "timing anomalies". Nessuna delle due parla di gioco troppo costante.

**5. Vincite improbabili.** Nel caso Ultimate Bet l'indagine partì da statistiche di vincita "alarmingly improbable". Anche un ottimo giocatore ha un punteggio alto. Il punteggio è nullo se la deviazione standard è 0.

- **Chi cambia nome spesso può sfuggire:** in quel caso 23 account usarono 117 nomi. Se i nostri codici seguono i nomi, ognuno può restare sotto il campione minimo.
- **1.000 mani sono poche.** Mazrooei et al. stimano che ne servano circa 90.000 per ogni terzetto di giocatori per distinguere i collusi più forti. Gioco e misura sono diversi, quindi non è una soglia da copiare, ma invita alla cautela.

## Da decidere con i dati
- Il campione minimo. Punto di partenza: 200 mani in comune per coppia e 1.000 per giocatore.
- Quante mani hanno `invested` nullo, per sito.

## Lasciati fuori
Soft play e best-hand play (GLI-19 v3.0, A.8.1): servono l'ordine delle azioni tra due giocatori precisi e le carte coperte, visibili solo nel 16-21% delle mani a 100NL.
