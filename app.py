import streamlit as st
import pandas as pd
from pathlib import Path
from database import init_db, save_state, load_state, log_event
from auction_engine import (
    TEAMS, retention_cost, make_ai_retentions, validate_player_pool,
    next_ai_bid, format_cr, PLAYER_COLUMNS
)

st.set_page_config(page_title="IPL Mega Auction 2027", page_icon="🏏", layout="wide")
init_db()

if "page" not in st.session_state:
    saved = load_state()
    st.session_state.update(saved)
    st.session_state.setdefault("page", "franchise")
    st.session_state.setdefault("user_team", None)
    st.session_state.setdefault("retained", [])
    st.session_state.setdefault("ai_retained", {})
    st.session_state.setdefault("pool", pd.DataFrame(columns=PLAYER_COLUMNS))
    st.session_state.setdefault("auction_index", 0)
    st.session_state.setdefault("purses", {t: 130.0 for t in TEAMS})
    st.session_state.setdefault("purchases", {t: [] for t in TEAMS})
    st.session_state.setdefault("rtm", {t: 0 for t in TEAMS})
    st.session_state.setdefault("current_bid", 0.0)
    st.session_state.setdefault("high_bidder", None)
    st.session_state.setdefault("bid_log", [])
    st.session_state.setdefault("auction_started", False)

def persist():
    save_state({k: st.session_state[k] for k in [
        "page","user_team","retained","ai_retained","pool","auction_index",
        "purses","purchases","rtm","current_bid","high_bidder","bid_log","auction_started"
    ]})

def go(page):
    st.session_state.page = page
    persist()
    st.rerun()

def money(x):
    return f"₹{x:.2f} Cr"

st.markdown("""
<style>
.block-container {padding-top: 1.4rem; max-width: 1200px;}
.player-card {border:1px solid #344054; border-radius:14px; padding:12px; margin-bottom:8px;}
.small-muted {color:#98A2B3;font-size:0.85rem;}
div[data-testid="stMetric"] {background:rgba(128,128,128,.08);padding:12px;border-radius:12px;}
</style>
""", unsafe_allow_html=True)

st.title("🏏 IPL MEGA AUCTION 2027")
st.caption("A franchise-management and AI auction simulator. Fictional auction universe; player facts should come from verified source data.")

# Sidebar navigation and purse overview
with st.sidebar:
    st.header("Auction control")
    if st.session_state.user_team:
        st.success(f"You control {st.session_state.user_team}")
        st.metric("Your remaining purse", money(st.session_state.purses.get(st.session_state.user_team,130)))
    st.markdown("---")
    if st.button("1 · Select franchise", use_container_width=True): go("franchise")
    if st.button("2 · Your retentions", use_container_width=True): go("retention")
    if st.button("3 · AI retentions", use_container_width=True): go("ai_retention")
    if st.button("4 · Auction pool", use_container_width=True): go("pool")
    if st.button("5 · Main auction", use_container_width=True): go("auction")
    if st.button("6 · Squad summary", use_container_width=True): go("summary")
    st.markdown("---")
    st.caption("Save state is stored in the app's local SQLite database. For a public multi-user deployment, each user will need isolated storage.")

page = st.session_state.page

if page == "franchise":
    st.header("Page 1 — Choose your franchise")
    st.write("Choose the IPL franchise you want to control. The other nine franchises will be managed by the AI.")
    cols = st.columns(2)
    for i, team in enumerate(TEAMS):
        with cols[i % 2]:
            if st.button(team, key=f"team_{team}", use_container_width=True):
                st.session_state.user_team = team
                st.session_state.retained = []
                st.session_state.ai_retained = {}
                st.session_state.purses = {t: 130.0 for t in TEAMS}
                st.session_state.purchases = {t: [] for t in TEAMS}
                st.session_state.rtm = {t: 0 for t in TEAMS}
                st.session_state.page = "retention"
                persist()
                st.rerun()
    st.info("Next: your selected team's full previous-season squad will be loaded from the roster CSV you provide on the Retention page.")

elif page == "retention":
    st.header(f"Page 2 — {st.session_state.user_team or 'Your'} retention room")
    if not st.session_state.user_team:
        st.warning("Select your franchise first.")
        if st.button("Go to franchise selection"): go("franchise")
    else:
        st.write("Your selected franchise's 2026 squad appears as player cards. Tap a player's card checkbox to retain them; open the profile below to verify details and add scouting notes.")
        roster_template_cols = [
            "player_name", "team", "country", "role", "is_overseas", "retention_priority",
            "photo_url", "date_of_birth", "batting_style", "bowling_style", "profile_url",
            "verified_source", "source_checked_date"
        ]
        st.download_button(
            "Download 2026 roster CSV template",
            data=pd.DataFrame(columns=roster_template_cols).to_csv(index=False),
            file_name="2026_roster_template.csv", mime="text/csv"
        )
        roster_file = st.file_uploader("Upload verified 2026 squads (one CSV for all 10 teams)", type=["csv"], key="roster_upload")
        if roster_file:
            try:
                roster = pd.read_csv(roster_file).fillna("")
                needed = {"player_name", "team", "country", "role", "is_overseas"}
                if not needed.issubset(roster.columns):
                    st.error("Roster CSV needs these columns: " + ", ".join(sorted(needed)))
                else:
                    for col in roster_template_cols:
                        if col not in roster.columns:
                            roster[col] = ""
                    st.session_state.roster_df = roster
                    st.success(f"Loaded {len(roster)} roster records across the uploaded file.")
            except Exception as e:
                st.error(f"Could not read roster CSV: {e}")

        roster = st.session_state.get("roster_df", pd.DataFrame())
        if not roster.empty:
            squad = roster[roster["team"].astype(str).str.upper().str.strip() == st.session_state.user_team].copy()
            squad = squad.drop_duplicates(subset=["player_name"]).reset_index(drop=True)
            if squad.empty:
                st.warning("No players found for this franchise in the roster file. Check the team code.")
            else:
                st.subheader(f"{st.session_state.user_team} — 2026 squad · {len(squad)} players")
                st.caption("✈️ marks an overseas player. Player cards show a photo when photo_url is supplied.")
                selected_now = set(st.session_state.get("retained", []))
                grid_cols = st.columns(2)
                for idx, player in squad.iterrows():
                    pname = str(player["player_name"]).strip()
                    overseas = str(player.get("is_overseas", "")).strip().lower() in ("true", "1", "yes", "y")
                    with grid_cols[idx % 2]:
                        with st.container(border=True):
                            photo = str(player.get("photo_url", "")).strip()
                            if photo.startswith("http"):
                                st.image(photo, use_container_width=True)
                            else:
                                st.markdown("<div style='height:110px;display:flex;align-items:center;justify-content:center;font-size:48px;background:#172554;border-radius:10px'>🏏</div>", unsafe_allow_html=True)
                            st.markdown(f"**{'✈️ ' if overseas else ''}{pname}**")
                            st.caption(f"{player.get('country','')} · {player.get('role','Player')}")
                            checked = st.checkbox("Retain player", value=pname in selected_now, key=f"retain_card_{st.session_state.user_team}_{pname}")
                            if checked:
                                selected_now.add(pname)
                            else:
                                selected_now.discard(pname)
                # Keep at most six and reflect selections from cards.
                selected_list = [str(n) for n in squad["player_name"].tolist() if str(n) in selected_now]
                if len(selected_list) > 6:
                    st.error("You can retain a maximum of 6 players. Untick one player to continue.")
                else:
                    st.session_state.retained = selected_list

                st.markdown("---")
                st.subheader("Player profile & verification notes")
                profile_names = squad["player_name"].astype(str).tolist()
                profile_choice = st.selectbox("Choose a player to inspect", profile_names, key="retention_profile_choice")
                profile = squad[squad["player_name"].astype(str) == profile_choice].iloc[0]
                pleft, pright = st.columns([1, 2])
                with pleft:
                    photo = str(profile.get("photo_url", "")).strip()
                    if photo.startswith("http"):
                        st.image(photo, use_container_width=True)
                    else:
                        st.markdown("### 🏏")
                with pright:
                    st.markdown(f"### {'✈️ ' if str(profile.get('is_overseas','')).lower() in ('true','1','yes','y') else ''}{profile_choice}")
                    st.write(f"**Country:** {profile.get('country','Not supplied')}")
                    st.write(f"**Role:** {profile.get('role','Not supplied')}")
                    st.write(f"**Date of birth:** {profile.get('date_of_birth') or 'Not supplied'}")
                    st.write(f"**Batting style:** {profile.get('batting_style') or 'Not supplied'}")
                    st.write(f"**Bowling style:** {profile.get('bowling_style') or 'Not supplied'}")
                    profile_url = str(profile.get("profile_url", "")).strip()
                    source_url = str(profile.get("verified_source", "")).strip()
                    if profile_url.startswith("http"):
                        st.link_button("Open player profile", profile_url)
                    if source_url.startswith("http"):
                        st.link_button("Open verification source", source_url)
                    st.caption(f"Source checked: {profile.get('source_checked_date') or 'Date not supplied'}")
                note_key = f"player_note_{st.session_state.user_team}_{profile_choice}"
                prior_note = st.session_state.get(note_key, "")
                note = st.text_area("Your scouting / verification notes", value=prior_note, key=f"note_input_{st.session_state.user_team}_{profile_choice}", placeholder="Record form, role fit, injury/news checks, or questions to verify…")
                st.session_state[note_key] = note

                selected_order = st.session_state.retained
                cost = sum(retention_cost(i + 1) for i in range(len(selected_order)))
                remaining = 130.0 - cost
                c1, c2, c3 = st.columns(3)
                c1.metric("Retained", f"{len(selected_order)} / 6")
                c2.metric("Retention cost", money(cost))
                c3.metric("Remaining purse", money(remaining))
                st.metric("RTM cards", 6 - len(selected_order))
                if st.button("Confirm retentions and proceed", type="primary", use_container_width=True, disabled=len(selected_order) > 6):
                    st.session_state.purses[st.session_state.user_team] = remaining
                    st.session_state.rtm[st.session_state.user_team] = 6 - len(selected_order)
                    log_event("retentions", f"{st.session_state.user_team}: {selected_order}")
                    go("ai_retention")
        else:
            st.info("The player-card grid appears after you upload a verified 2026 roster CSV. The current ZIP contains a blank template, not the actual 2026 squad database; it cannot display real squads or player photos until that data is added.")
        st.caption("Retention order is based on the order selected. Costs: ₹4, ₹8, ₹12, ₹16, ₹20, ₹24 Cr.")
elif page == "ai_retention":
    st.header("Page 3 — AI franchise retentions")
    st.write("Upload the same 2026 roster CSV used for your franchise. The AI will independently choose up to six players for each other franchise.")
    roster_file = st.file_uploader("2026 franchise squad CSV", type=["csv"], key="ai_roster_upload")
    if roster_file:
        roster = pd.read_csv(roster_file)
        st.session_state.roster_df = roster
    roster = st.session_state.get("roster_df", pd.DataFrame())
    if not roster.empty and {"player_name","team","country","role","is_overseas"}.issubset(roster.columns):
        if st.button("Generate AI retentions", type="primary"):
            st.session_state.ai_retained = make_ai_retentions(roster, st.session_state.user_team)
            for team, players in st.session_state.ai_retained.items():
                cost = sum(retention_cost(i+1) for i in range(len(players)))
                st.session_state.purses[team] = 130.0-cost
                st.session_state.rtm[team] = 6-len(players)
            log_event("ai_retentions", str(st.session_state.ai_retained))
            persist()
        if st.session_state.ai_retained:
            for team, players in st.session_state.ai_retained.items():
                cost = sum(retention_cost(i+1) for i in range(len(players)))
                with st.expander(f"{team} · {len(players)} retained · {money(cost)} · {6-len(players)} RTMs"):
                    st.write(", ".join(players) if players else "No players retained")
    else:
        st.warning("Upload a valid 2026 squad CSV to generate AI retentions.")
    if st.button("Proceed to auction pool", type="primary", use_container_width=True): go("pool")

elif page == "pool":
    st.header("Page 4 — Submit your auction player pool")
    st.write("Only players in the uploaded auction-pool CSV can be called. Retained players are automatically excluded.")
    st.download_button("Download auction-pool CSV template",
        data=pd.DataFrame(columns=PLAYER_COLUMNS).to_csv(index=False),
        file_name="auction_pool_template.csv", mime="text/csv")
    pool_file = st.file_uploader("Upload your auction pool CSV", type=["csv"])
    if pool_file:
        raw = pd.read_csv(pool_file)
        roster = st.session_state.get("roster_df", pd.DataFrame())
        retained_all = list(st.session_state.retained)
        for vals in st.session_state.ai_retained.values():
            retained_all.extend(vals)
        try:
            checked = validate_player_pool(raw, retained_all)
            st.session_state.pool = checked
            st.success(f"Validated {len(checked)} auctionable players.")
            st.dataframe(checked[["player_name","country","role","base_price_cr","last_ipl_team"]], use_container_width=True)
        except ValueError as e:
            st.error(str(e))
    if st.button("Proceed to main auction", type="primary", use_container_width=True):
        if st.session_state.pool.empty:
            st.error("Upload and validate a non-empty auction pool first.")
        else:
            st.session_state.auction_index = 0
            st.session_state.auction_started = True
            go("auction")

elif page == "auction":
    st.header("Page 5 — Main auction")
    pool = st.session_state.pool
    if pool.empty:
        st.warning("No auction pool loaded. Upload your player list first.")
        if st.button("Go to auction pool"): go("pool")
    elif st.session_state.auction_index >= len(pool):
        st.success("The auction pool is complete!")
        if st.button("View final squads"): go("summary")
    else:
        p = pool.iloc[st.session_state.auction_index]
        st.caption(f"LOT {st.session_state.auction_index+1} OF {len(pool)}")
        overseas = str(p.get("is_overseas","")).lower() in ("true","1","yes","y")
        image_url = str(p.get("image_url","")).strip()
        left,right = st.columns([1,2])
        with left:
            if image_url.startswith("http"):
                st.image(image_url, use_container_width=True)
            else:
                st.markdown("### 🏏")
                st.caption("Player photo not supplied")
        with right:
            st.subheader(("✈️ " if overseas else "🇮🇳 ") + str(p["player_name"]))
            st.write(f"**Country:** {p.get('country','Unknown')} · **Role:** {p.get('role','Player')}")
            st.write(f"**Last IPL team:** {p.get('last_ipl_team','Not supplied')}")
            st.write(f"**Base price:** {money(float(p.get('base_price_cr',0)))}")
            stat_cols = st.columns(4)
            for col, key, label in zip(stat_cols, ["matches_2026","runs_2026","average_2026","strike_rate_2026"], ["Matches","Runs","Average","Strike rate"]):
                col.metric(label, p.get(key, "—"))
        st.markdown("---")
        if st.session_state.high_bidder is None:
            st.info("No opening bid yet.")
        else:
            st.metric("Current highest bid", money(st.session_state.current_bid), st.session_state.high_bidder)
        user_team = st.session_state.user_team
        max_bid = st.session_state.purses.get(user_team,0)
        step = 0.20 if st.session_state.current_bid < 5 else 0.25
        next_bid = max(float(p.get("base_price_cr",0)), st.session_state.current_bid + step)
        c1,c2 = st.columns(2)
        with c1:
            if st.button(f"Bid {money(next_bid)}", type="primary", disabled=max_bid < next_bid, use_container_width=True):
                st.session_state.current_bid = next_bid
                st.session_state.high_bidder = user_team
                st.session_state.bid_log.append((user_team, next_bid))
                log_event("bid", f"{p['player_name']} {user_team} {next_bid}")
                st.session_state.ai_turn_pending = True
                st.rerun()
        with c2:
            if st.button("Pass / Withdraw", use_container_width=True):
                st.session_state.user_passed = True
                st.rerun()
        if st.session_state.get("ai_turn_pending", False) or st.session_state.get("user_passed", False):
            teams = [t for t in TEAMS if t != user_team]
            # Multiple rounds of independent AI bidding. The AI engine applies team-specific need, purse and valuation.
            actions = []
            for team in teams:
                candidate = next_ai_bid(team, p, st.session_state.purses, st.session_state.purchases,
                                        st.session_state.current_bid, st.session_state.high_bidder,
                                        st.session_state.ai_retained, st.session_state.user_passed)
                if candidate and candidate > st.session_state.current_bid:
                    actions.append((candidate, team))
            if actions:
                candidate, team = max(actions, key=lambda x:x[0])
                st.session_state.current_bid = candidate
                st.session_state.high_bidder = team
                st.session_state.bid_log.append((team,candidate))
                st.info(f"{team} bids {money(candidate)}.")
                st.session_state.ai_turn_pending = False
                st.session_state.user_passed = False
                st.rerun()
            else:
                winner = st.session_state.high_bidder
                if winner:
                    st.session_state.purses[winner] -= st.session_state.current_bid
                    st.session_state.purchases.setdefault(winner,[]).append(str(p["player_name"]))
                    st.success(f"SOLD: {p['player_name']} to {winner} for {money(st.session_state.current_bid)}")
                else:
                    st.warning(f"UNSOLD: {p['player_name']}")
                log_event("sale", f"{p['player_name']}|{winner}|{st.session_state.current_bid}")
                st.session_state.auction_index += 1
                st.session_state.current_bid = 0.0
                st.session_state.high_bidder = None
                st.session_state.user_passed = False
                st.session_state.ai_turn_pending = False
                if st.button("Call next player", type="primary"):
                    persist()
                    st.rerun()
        st.markdown("---")
        st.subheader("Team purse tracker")
        st.dataframe(pd.DataFrame([{"Team":t,"Purse left":money(st.session_state.purses[t]),"Players bought":len(st.session_state.purchases.get(t,[]))} for t in TEAMS]), use_container_width=True, hide_index=True)

elif page == "summary":
    st.header("Page 6 — Final squad summary")
    rows = []
    for team in TEAMS:
        retained = st.session_state.retained if team == st.session_state.user_team else st.session_state.ai_retained.get(team,[])
        bought = st.session_state.purchases.get(team,[])
        rows.append({"Franchise":team,"Retained":", ".join(retained),"Bought at auction":", ".join(bought),
                     "Purse remaining":money(st.session_state.purses.get(team,130)),
                     "RTM cards":st.session_state.rtm.get(team,0)})
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    if st.button("Return to auction"): go("auction")

st.markdown("---")
st.caption("Prototype note: This version provides the game workflow and AI bidding baseline. Verify and import official 2026 roster/stat data before treating any player information as factual.")
