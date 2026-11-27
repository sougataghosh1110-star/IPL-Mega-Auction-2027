import pandas as pd
import random

TEAMS = [
    "CSK","MI","RCB","KKR","SRH","RR","DC","PBKS","GT","LSG"
]
PLAYER_COLUMNS = [
    "player_name","country","role","is_overseas","last_ipl_team","base_price_cr",
    "matches_2026","runs_2026","average_2026","strike_rate_2026",
    "wickets_2026","economy_2026","image_url"
]

def retention_cost(order):
    costs = [4,8,12,16,20,24]
    return costs[order-1] if 1 <= order <= 6 else 0

def format_cr(value):
    return f"₹{float(value):.2f} Cr"

def make_ai_retentions(roster, user_team):
    result = {}
    for team in TEAMS:
        if team == user_team:
            continue
        squad = roster[roster["team"].astype(str).str.upper() == team].copy()
        if squad.empty:
            result[team] = []
            continue
        # Transparent heuristic: keep high-priority core players; not claimed to be actual decisions.
        squad["_priority"] = squad.apply(
            lambda r: float(r.get("retention_priority", 50) or 50), axis=1
        )
        squad = squad.sort_values("_priority", ascending=False)
        result[team] = squad["player_name"].astype(str).head(4).tolist()
    return result

def validate_player_pool(raw, retained_players):
    missing = [c for c in PLAYER_COLUMNS if c not in raw.columns]
    if missing:
        raise ValueError("Missing required columns: " + ", ".join(missing))
    df = raw[PLAYER_COLUMNS].copy()
    df["player_name"] = df["player_name"].astype(str).str.strip()
    if df["player_name"].eq("").any():
        raise ValueError("Player names cannot be blank.")
    duplicates = df[df["player_name"].duplicated(keep=False)]["player_name"].tolist()
    if duplicates:
        raise ValueError("Duplicate player names found: " + ", ".join(sorted(set(duplicates))))
    blocked = set(str(x).strip().casefold() for x in retained_players)
    conflict = df[df["player_name"].str.casefold().isin(blocked)]["player_name"].tolist()
    if conflict:
        raise ValueError("These players are retained and cannot enter the pool: " + ", ".join(conflict))
    df["base_price_cr"] = pd.to_numeric(df["base_price_cr"], errors="coerce")
    if df["base_price_cr"].isna().any() or (df["base_price_cr"] <= 0).any():
        raise ValueError("Every player must have a positive numeric base_price_cr.")
    return df.reset_index(drop=True)

# Franchise profiles: relative priorities and spending temperaments.
PROFILES = {
    "CSK": {"roles":["Batter","All-rounder","Spinner"],"aggression":0.92},
    "MI": {"roles":["Fast bowler","All-rounder","Batter"],"aggression":1.02},
    "RCB": {"roles":["Fast bowler","Spinner","Batter"],"aggression":1.08},
    "KKR": {"roles":["All-rounder","Spinner","Batter"],"aggression":1.00},
    "SRH": {"roles":["Batter","Fast bowler","All-rounder"],"aggression":1.04},
    "RR": {"roles":["Batter","Fast bowler","All-rounder"],"aggression":0.98},
    "DC": {"roles":["Batter","Wicketkeeper","Fast bowler"],"aggression":1.01},
    "PBKS": {"roles":["Fast bowler","All-rounder","Batter"],"aggression":1.10},
    "GT": {"roles":["Batter","Fast bowler","Spinner"],"aggression":0.97},
    "LSG": {"roles":["Wicketkeeper","Fast bowler","All-rounder"],"aggression":1.03},
}

def next_ai_bid(team, player, purses, purchases, current_bid, high_bidder, retained, user_passed=False):
    purse = float(purses.get(team, 0))
    if team == high_bidder or purse <= current_bid:
        return None
    role = str(player.get("role","")).lower()
    profile = PROFILES.get(team, {"roles":[],"aggression":1})
    needs = [x.lower() for x in profile["roles"]]
    need_multiplier = 1.22 if any(x in role for x in needs) else 0.88
    name = str(player.get("player_name",""))
    # Ratings supplied in CSV can calibrate valuations; missing data deliberately gets a conservative estimate.
    stats = 0.0
    for key, weight in [("runs_2026",0.006),("wickets_2026",0.11),("matches_2026",0.04)]:
        try: stats += max(0,float(player.get(key,0) or 0))*weight
        except Exception: pass
    base = float(player.get("base_price_cr",0.2))
    ceiling = max(base*1.35, (base + stats + 0.75) * need_multiplier * profile["aggression"])
    # Don't bid beyond a sensible share of remaining purse.
    ceiling = min(ceiling, purse*0.28)
    if current_bid >= ceiling:
        return None
    step = 0.20 if current_bid < 5 else 0.25
    # A team may occasionally make a small tactical overreach, but not every time.
    if random.random() < 0.08:
        ceiling *= 1.08
    bid = round(current_bid + step, 2) if current_bid else base
    return bid if bid <= ceiling and bid <= purse else None
