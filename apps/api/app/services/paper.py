from uuid import uuid4
from .event_store import utc_now, record_event
from ..core.database import db_session
from .market_data import get_bars
from ..domain.instruments import get_instrument
import json

def create_paper_order(candidate_id, quantity):
    with db_session() as conn:
        row=conn.execute("SELECT * FROM opportunities WHERE candidate_id=?",(candidate_id,)).fetchone()
        if not row: raise ValueError("Candidate not found")
        if not get_instrument(row["symbol"]): raise ValueError("Only configured Forex pairs can be paper-traded")
        if row["status"]!="ELIGIBLE": raise ValueError("Only eligible candidates can be paper-traded")
        count=conn.execute("SELECT COUNT(*) n FROM paper_positions WHERE status='OPEN'").fetchone()["n"]
        if count>=5: raise ValueError("Paper open-position limit reached")
        # One simplified position per candidate; no aggregation/netting yet.
        existing=conn.execute("SELECT 1 FROM paper_orders WHERE candidate_id=? AND status='FILLED'",(candidate_id,)).fetchone()
        if existing: raise ValueError("Candidate has already been paper-filled")
        order_id=str(uuid4()); position_id=str(uuid4()); price=float(row["entry_price"])
        conn.execute("INSERT INTO paper_orders(order_id,created_at,candidate_id,symbol,side,quantity,order_type,status,fill_price,fill_time,estimated_cost,notes) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(order_id,utc_now(),candidate_id,row["symbol"],row["direction"],quantity,"MARKET_SIM","FILLED",price,utc_now(),float(row["estimated_cost_bps"])/10000*quantity*price,"Simplified immediate simulated fill; not broker execution"))
        conn.execute("INSERT INTO paper_positions(position_id,opened_at,symbol,side,quantity,entry_price,status,source_order_id,notes) VALUES(?,?,?,?,?,?,?,?,?)",(position_id,utc_now(),row["symbol"],row["direction"],quantity,price,"OPEN",order_id,"Research-only simulated position"))
    record_event("OBSERVATION",utc_now(),"paper_broker",{"event":"PAPER_ORDER_FILLED","order_id":order_id,"position_id":position_id,"symbol":row["symbol"]},row["symbol"])
    return {"order_id":order_id,"position_id":position_id,"status":"FILLED","simulated":True,"fill_price":price,"quantity":quantity}

def close_paper_position(position_id):
    with db_session() as conn:
        row=conn.execute("SELECT * FROM paper_positions WHERE position_id=? AND status='OPEN'",(position_id,)).fetchone()
        if not row: raise ValueError("Open paper position not found")
        bars=get_bars(row["symbol"],"1h",limit=2)
        if not bars: raise ValueError("No latest 1h bar available to simulate closing")
        exit_price=bars[-1]["close"]; side=1 if row["side"]=="LONG" else -1
        pnl=(exit_price/row["entry_price"]-1)*side*row["quantity"]*row["entry_price"]
        conn.execute("UPDATE paper_positions SET closed_at=?,exit_price=?,realised_pnl=?,status='CLOSED' WHERE position_id=?",(utc_now(),exit_price,pnl,position_id))
    record_event("OBSERVATION",utc_now(),"paper_broker",{"event":"PAPER_POSITION_CLOSED","position_id":position_id,"pnl_before_full_cost_accounting":pnl},row["symbol"])
    return {"position_id":position_id,"status":"CLOSED","exit_price":exit_price,"realised_pnl":pnl,"note":"Simplified mark/close; contract multiplier and full costs are not applied."}

def list_paper_state():
    with db_session() as conn:
        positions=conn.execute("SELECT * FROM paper_positions ORDER BY opened_at DESC LIMIT 100").fetchall()
        orders=conn.execute("SELECT * FROM paper_orders ORDER BY created_at DESC LIMIT 100").fetchall()
    return {"positions":[dict(x) for x in positions],"orders":[dict(x) for x in orders]}
