# Dataset: cosa c'è davvero nei file

Misure del 28 dicembre 2026, fatte sui file estratti dalla versione 24632964 di Zenodo.

## Dimensioni
| | Mani | Posti (righe di `seats`) | Righe di coppie per la collusione | Dati grezzi |
|---|---|---|---|---|
| Ridotto (100NL) | 6.820.540 | 36.730.200 | 95.216.555 | 5,2 GB |
| Completo | 36.015.442 | circa 194 milioni (stima) | circa 500 milioni (stima) | 27,8 GB |

Le stime del completo applicano le medie del livello 100NL (5,4 posti e 14 coppie per mano). Il conteggio delle mani complete viene da Zenodo.

Nel ridotto, per sito:

| Sito | Mani | Posti per mano | Giocatori | Mani del più attivo | Quota dell'1% più attivo | Sessioni (pausa 30 min) |
|---|---|---|---|---|---|---|
| Absolute Poker | 323.874 | 5,4 | 8.689 | 26.378 | 27% | 26.786 |
| Full Tilt | 824.275 | 6,0 | 29.495 | 18.707 | 25% | 76.550 |
| PokerStars | 1.178.526 | 4,9 | 33.379 | 43.544 | 31% | 87.763 |
| Ongame | 1.139.495 | 5,0 | 16.584 | 20.957 | 27% | 49.943 |
| PartyPoker | 1.306.869 | 5,8 | 16.117 | 55.000 | 32% | 51.367 |
| iPoker | 2.047.501 | 5,4 | 21.502 | 78.835 | 34% | 93.662 |

- Nessun numero di mano ripetuto dentro un sito, a questo livello.
- La quota dell'1% più attivo misura le chiavi calde: esistono, ma il giocatore più attivo ha 79 mila righe, che stanno comodamente in un solo task. Lo sbilanciamento sarà moderato.

## Il formato
File di testo `.phhs`, circa 0,8 MB ciascuno, con le mani una dopo l'altra. Ogni mano è un blocco `[n]` di righe `chiave = valore`.

| Campo | Uso |
|---|---|
| `venue`, `hand` | Sito e numero della mano. Insieme identificano la mano. Su Ongame il numero è un testo |
| `time`, `day`, `month`, `year` | Ora di inizio, al secondo |
| `table` | Tavolo |
| `players`, `seats` | Giocatori (codici anonimi) e posto occupato |
| `blinds_or_straddles`, `antes`, `min_bet` | Livello della mano |
| `starting_stacks`, `winnings` | Fiches iniziali e vincite |
| `actions` | Azioni in ordine, senza orario: `p3 cbr 20` punta o rilancia, `cc` vede o passa, `f` abbandona, `sm` mostra le carte |

## Differenze tra i siti: la "variety" della proposta
- **iPoker non ha il tavolo.** Il campo vale sempre `HandHQ`. Lì non si possono contare i tavoli contemporanei. È il 22% delle mani complete.
- **iPoker non ha gli stack** (`inf`), né il fuso orario. Zenodo avverte che spesso l'ora non è quella di inizio della mano, e che lo 0,9% delle mani ha addirittura un altro giorno.
- **Fusi orari diversi:** `ET` per Absolute, Full Tilt e PokerStars; `GMT-0910` per Ongame; `EDT`, `CEST` e `BRT` mescolati su PartyPoker. Per le sessioni basta l'ora locale, purché costante per giocatore; su PartyPoker va convertita.
- **Campi non sempre presenti:** `finishing_stacks`, `currency`, `seat_count`, `time_zone_abbreviation`.
- **Bui anomali:** possono essere negativi o mancare in prima posizione. Il livello si ricava meglio dal nome della cartella.
- **Periodi diversi:** a 100NL Ongame si ferma al 16 luglio, Full Tilt al 17, iPoker arriva al 25. I confronti vanno fatti dentro lo stesso sito.
- **Carte coperte visibili** solo allo showdown: 16-21% delle mani a 100NL.

## Come si scarica
L'archivio è di 13,9 GB e si espande a 256 GB, quasi tutti partite tra programmi (Annual Computer Poker Competition) che non ci servono. HandHQ sta negli ultimi 7 blocchi, 1,86 GB: `scripts/fetch_handhq.py` scarica solo quelli e controlla il CRC di ogni file.

## Controlli tra livelli diversi
Su un campione di 60 file per livello (200NL e 400NL), per tutti i sei siti:
- i codici dei giocatori sono gli stessi a livelli diversi: tra 198 e 360 giocatori in comune per sito. Le sessioni si possono quindi ricostruire tra livelli, come dice la proposta;
- nessuna mano compare in entrambi i livelli.

Tra siti diversi, invece, non c'è modo di collegare la stessa persona.

Fonte: [A Dataset of Poker Hand Histories](https://doi.org/10.5281/zenodo.24632964), CC BY 4.0.
