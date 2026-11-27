# IPL Mega Auction 2027 Simulator

A mobile-friendly Streamlit prototype where you control one IPL franchise and nine other franchises are managed by an AI bidding engine.

## Features in this prototype
- Franchise selection
- User retention room (up to six players)
- Retention costs: ₹4, ₹8, ₹12, ₹16, ₹20, ₹24 Cr
- Unused retention slots converted to RTM counters
- AI franchise retention baseline
- User-supplied auction pool CSV with duplicate and retained-player validation
- Auction screen with player photo URL, country, role, last IPL team and 2026 stats fields
- AI rival bidding and purse tracking
- Squad summary and SQLite event log

## Important data note
This project intentionally does **not** invent official 2026 squads, player photographs or statistics. Upload a verified roster CSV and your own auction-pool CSV. The app expects actual data in the supplied template format.

## Run locally / in Codespaces
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy
1. Push this repository to GitHub.
2. Open https://share.streamlit.io/
3. Connect the repository.
4. Set the main file path to `app.py`.
5. Deploy.

## CSV schemas

### 2026 roster CSV
Required columns:
- `player_name`
- `team` (CSK, MI, RCB, KKR, SRH, RR, DC, PBKS, GT, LSG)
- `country`
- `role`
- `is_overseas` (TRUE/FALSE)
- `retention_priority` (optional numeric AI preference)

### Auction pool CSV
Required columns:
- `player_name`
- `country`
- `role`
- `is_overseas`
- `last_ipl_team`
- `base_price_cr`
- `matches_2026`
- `runs_2026`
- `average_2026`
- `strike_rate_2026`
- `wickets_2026`
- `economy_2026`
- `image_url`

Use a blank value for unavailable statistics. Do not make up stats.

## Known prototype limitations
- AI bidding is a baseline heuristic, not a trained model. It uses role needs, purse, base price and supplied stats.
- RTM counters are tracked but the full real-time RTM challenge/response sequence still needs implementation before treating the simulator as a final rules-complete game.
- The current SQLite state is local to the deployed instance and may reset on redeploy or sleep; persistent cloud storage should be added for a production multiplayer product.
- The app is designed for one human player per session, not live multiplayer.
