# metodo

Un metodo di lavoro per Claude Code, in forma di plugin.
È nato da un problema semplice: il lavoro viene fatto, ma non è come lo pensavi.
metodo fa venire a galla i malintesi prima di spendere il lavoro, poi controlla il risultato prima che Claude dica "fatto".

[Read me in English](README.md)

## Cosa c'è dentro

- **Una skill** (`/metodo:metodo`, Claude la usa anche da solo) con il metodo:
  1. un brief corto **GOT IT** che aspetta il tuo sì, con i dubbi chiesti uno alla volta;
  2. un **assaggio**: il primo pezzo finito bene prima di fare tutti gli altri;
  3. **tre gradini di controllo** prima di "fatto": meccanico, rilettura sul brief, un revisore indipendente per i lavori che vanno a un cliente o in produzione;
  4. **al massimo una lezione** per lavoro, solo con una prova;
  5. **lavoro in autonomia** con un cancello.
- **Un controllo dei testi** (hook dopo ogni scrittura): trattino lungo, aperture e chiusure da IA in inglese e in italiano, caratteri invisibili, la virgola prima della "e".
- **Un cancello dell'autonomia** (hook prima dei comandi e degli strumenti MCP): scrivi "in autonomia" e rifiuta deploy, invii di posta, cancellazioni e modifiche a main finché un tuo messaggio non comincia con "ci sono".
- **Una revisione di sicurezza prima di ogni deploy** (stesso hook, sempre acceso): uno script di deploy, `vercel`, `wrangler deploy`, `npm publish` o un `git push` su main o master passano solo se il commit è stato controllato. La revisione è `scripts/security_review.sh <repo>`: Claude Sonnet rilegge in sola lettura le modifiche dall'ultimo commit approvato e chiude con `VERDICT: OK` oppure `VERDICT: BLOCK`.
- **Una barra di stato** (facoltativa, si attiva a mano): modello, contesto usato, limite delle 5 ore con l'ora di azzeramento, settimana, costo, `AUTONOMY ON`.

## Installazione

Dentro Claude Code:

```
/plugin marketplace add lucalombardo19/metodo
/plugin install metodo@lucalombardo19
```

Servono `python3` e `git`.
Per la revisione di sicurezza serve anche il comando `claude`, in una versione recente.

### Barra di stato (facoltativa)

Un plugin non può impostare la barra di stato: si copia lo script e lo si indica nelle impostazioni.

```
curl -o ~/.claude/metodo-statusline.py https://raw.githubusercontent.com/lucalombardo19/metodo/v1.0.0/scripts/statusline.py
```

Poi in `~/.claude/settings.json`:

```json
{ "statusLine": { "type": "command", "command": "python3 ~/.claude/metodo-statusline.py" } }
```

## Come si usa

| Scrivi | Cosa succede |
|---|---|
| una richiesta normale per un lavoro nuovo | Claude manda il brief GOT IT e aspetta |
| "vai diretto" | niente brief |
| "brief" | brief anche per un lavoro piccolo |
| "in autonomia" | il cancello si accende: Claude lavora solo su ciò che si annulla |
| un messaggio che comincia con "ci sono" | il cancello si spegne: Claude consegna il lavoro con ciò che aspetta il tuo sì |

Valgono anche le parole inglesi: "go straight", "autonomous mode", "I'm back".

Se tieni un file della voce (`voice.md` nel progetto o in `~/.claude/`), Claude lo legge prima di scrivere testi che leggeranno delle persone.

## Dove sta lo stato

In `~/.claude/metodo/`: l'interruttore `AUTONOMY`, `approved.txt` (i commit controllati) e `security-log/` (i rapporti delle revisioni).
Con la variabile `METODO_DATA` si usa un'altra cartella.
Mai scrivere a mano in `approved.txt`: è proprio quello che la revisione deve impedire.

## Limiti, detti chiari

- Il cancello blocca i comandi **conosciuti**. Uno script nuovo che pubblica o cancella in un altro modo passa. Ferma gli errori in buona fede, non chi lo vuole aggirare.
- Un deploy lanciato solo su un server remoto, senza un push prima, non si vede.
- La prima revisione di un repo rilegge solo gli ultimi 7 giorni. Per il codice più vecchio serve un controllo completo una volta.
- Ogni revisione consuma token di Sonnet: qualche minuto per un commit normale.
- Ogni push su main o master aspetta una revisione. Se fai molti push su main al giorno, fai una revisione e poi il push del commit approvato.
- La regola della virgola prima della "e" vale per l'italiano. In inglese la virgola prima di "and" è normale e non viene segnalata.

## Prova

```
python3 <cartella del plugin>/scripts/selftest.py
```

Usa una cartella temporanea: non tocca mai il tuo interruttore né il tuo elenco dei commit approvati.

## Licenza

MIT. Fatto da [lucalombardo19](https://github.com/lucalombardo19).
