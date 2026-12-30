DEFAULT_POLICY={"max_position_fraction":0.10,"min_net_edge_bps":2.0,"max_candidates_per_scan":20,"max_open_paper_positions":5,"daily_loss_stop_fraction":0.02}

def evaluate_candidate(candidate, policy=None, open_positions=0):
    rules={**DEFAULT_POLICY,**(policy or {})}; reasons=[]
    if candidate.get("expected_net_bps",0) < rules["min_net_edge_bps"]: reasons.append("NET_EDGE_BELOW_MINIMUM")
    if not 0 <= candidate.get("confidence",0) <= 1: reasons.append("INVALID_CONFIDENCE")
    if open_positions >= rules["max_open_paper_positions"]: reasons.append("OPEN_POSITION_LIMIT")
    if candidate.get("entry_price",0)<=0: reasons.append("INVALID_ENTRY_PRICE")
    return {"eligible":not reasons,"reasons":reasons,"policy":rules,"authority":"DETERMINISTIC_RISK_GOVERNOR"}

def calculate_quantity(equity, entry_price, position_fraction=0.10):
    if equity<=0 or entry_price<=0: raise ValueError("equity and entry price must be positive")
    return (equity*min(max(position_fraction,0),DEFAULT_POLICY["max_position_fraction"]))/entry_price
