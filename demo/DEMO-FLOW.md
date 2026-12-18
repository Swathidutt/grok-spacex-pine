# Pine demo — flow + expected script (~3 min)

**Roles**
- **You (Lena):** human on the LiveKit call — use the lines below
- **Pine:** female voice (`sophie`) — speaks first on depeg, then answers you
- **Driver (optional):** clicks scenarios / Share / Reset so you can stay on the call

**Stack:** dashboard `http://127.0.0.1:8200/` · FROSTY page `http://127.0.0.1:8300/` (or Scam Shield link) · agent with `PINE_VOICE=sophie`

**Hard rules:** no buy/hold/sell advice · depeg is a **replay** · never click Connect/Claim · no keys

---

## Flow (what the audience sees)

```mermaid
flowchart TD
  start[Open Pine dashboard] --> pick[Select USDC depeg]
  pick --> run[Run and call]
  run --> pine1[Pine speaks first: depeg facts]
  pine1 --> talk[You talk with Pine]
  talk --> share[Open FROSTY tab and Share screen]
  share --> pine2[Pine sees page: DANGER honeypot]
  pine2 --> close[You refuse to connect]
  close --> endNode[End call and Reset]
```

| Time | On screen | What happens |
|---|---|---|
| 0:00 | Dashboard, Lena portfolio idle | Set the scene: 3 am crash anxiety |
| 0:10 | **USDC depeg** selected — portfolio + X/news sources | Show it’s a staged replay, not a live market |
| 0:20 | **Run & call** → live transcript | Call connects; Pine (`sophie`) speaks first |
| 0:30–1:10 | Transcript + prices (USDC ~$0.88) | Short Q&A: facts vs rumour, no trade advice |
| 1:10 | FROSTY airdrop tab open | You say you’re about to claim |
| 1:20 | Screen share of FROSTY page | Pine can see Connect / contract `0x1111…` |
| 1:30–2:20 | Transcript turns risk / **DANGER** | Honeypot / don’t connect / don’t sign + reasons |
| 2:20 | Stop share | You confirm you won’t connect |
| 2:30 | End call / Reset | Clean idle dashboard for questions |

Optional close (if judges ask): “Grok proposes, rules decide; Mazed is voice and eyes.”

---

## Expected script (what should be said)

### A. Before the call (to the room, 15–20 s)

**You (or pitch lead):**  
“Crypto users lose money in two ways: scams, and panic-selling alone at 3 am. Pine calls you when the portfolio is hit, and checks your screen before you sign. This depeg is a **replay**. Watch.”

### B. Call opens — Pine speaks first (expected)

**Pine (approx.):**  
“Pine here — this is a demo alert. USDC just printed a depeg… about −12%… here’s what we know from price and sources… not financial advice…”

### C. Your lines on the call

| Cue | You say | What Pine should do |
|---|---|---|
| After her opening | “Hey Pine — yeah, I saw USDC drop. What’s going on?” | Calm recap: price, depeg label, sources; no trade advice |
| After facts | “Is this another SVB-style thing, or did something break on-chain?” | Separate verified news vs X rumour; say what is / isn’t known |
| After that | “Okay. So you’re not telling me to sell — just what’s verified?” | Confirm: facts + verdict framework, **not** buy/sell/hold |
| Bridge | “While I have you — I’m about to claim this FROSTY airdrop. Can you look at my screen?” | Agree to look; wait for share |
| Share up | “Can you see this claim page?” | Confirm vision / describe page |
| Point at CTA | “Connect wallet is right there. Is this safe?” | Run risk tools → **DANGER** (honeypot / don’t connect) + reasons |
| After DANGER | “Got it. I won’t connect. Thanks, Pine.” | Acknowledge; stay calm |

### D. Closing to the room (10–15 s)

**You:**  
“That’s Pine. The agent proposes; the rules decide. Grok is the brain; Mazed is the voice and eyes. Not financial advice.”

---

## Success checklist (demo “worked”)

- [ ] Pine speaks **first** within ~2 s of the call / incident  
- [ ] You hear **sophie** (female), not derek  
- [ ] Depeg explained without buy/sell language  
- [ ] Screen share of FROSTY is visible to Pine  
- [ ] Spoken **DANGER** / don’t connect / don’t sign with at least one concrete reason  
- [ ] You never click Connect or Claim  
- [ ] Reset leaves a clean dashboard  

---

## Failures & backups

| If this fails | Do this |
|---|---|
| Call / voice dies | Play backup video; still show FROSTY page + explain DANGER from harness |
| Share / vision fails | Paste the contract / URL in chat or read it aloud; ask “is this safe?” |
| Wrong voice (male agent) | Restart agent with `PINE_VOICE=sophie` |
| Depeg looks “live” to judges | Say clearly: “This is a replay of March 2023.” |

---

## One-page cheat sheet

1. Select **USDC depeg** → **Run & call**  
2. Let Pine talk → your 3–4 lines  
3. Open FROSTY → **Share screen** → “Is this safe?”  
4. Hear **DANGER** → “I won’t connect”  
5. End / Reset → close line about Grok + Mazed + rules  
