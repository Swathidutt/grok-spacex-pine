# 09 · UI Checklist: Pine Demo Page

Source: `09-ui-ux-fast-track/templates/ui-checklist.md`. Owner: Musthaq. Target: one page, portfolio → call → verdict card.

## Design system
- **Primary:** pine green. TODO: pick hex.
- **Neutral:** TODO: pick a light and a dark neutral.
- **Red:** DANGER only (from the idea card).
- **Amber and green:** CAUTION and SAFE (recommended).
- **Rule:** 3 colours max. Inter or system font. Two heading sizes and one body size.

## Essential checklist
- [ ] **Hero:** headline "Pine: the pine stays green through crypto winter." One button: "Start replay." Nothing else.
- [ ] **Main action above the fold:** the replay button.
- [ ] **Portfolio card:** Lena, read-only, all green.
- [ ] **Incoming-call UI:** caller name, live status.
- [ ] **Verdict card:** SAFE, CAUTION or DANGER, with reasons listed underneath.
- [ ] **Loading state:** skeleton while tools run.
- [ ] **Error state:** "Showing cached data" when a live API fails.
- [ ] **Mobile:** single column. Judges may open it on a phone.
- [ ] **Screenshot-ready:** no lorem ipsum, favicon set, title "Pine".

## 3-second test
A stranger should say "AI that watches your money" and "press replay" within 3 seconds.

## Demo specifics
- DANGER card reasons, in this order: honeypot (can't sell), owner can mint, domain registered 4 days ago.
- Footer on screen: "Read-only. No keys. Not financial advice."
- No API keys in client code. Check before 17:30.

## Screenshots to keep locally
Portfolio card, incoming call, DANGER card, scam page, Langfuse trace.
