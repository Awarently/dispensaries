"""Shared store lookup + collection used by run.py (CLI) and web.py (front end)."""
import re

from . import muv, trulieve
from .http import PoliteSession

CHAINS = ("trulieve", "muv")
_CODE_RX = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")


def find_stores(zip_code, radius=50, sess=None):
    """All supported stores near a ZIP, nearest first. Returns (stores, errors)."""
    sess = sess or PoliteSession()
    found, errors = [], []
    try:
        found += trulieve.stores(sess, zip_code, radius)
    except Exception as e:
        errors.append(f"Trulieve store lookup failed: {type(e).__name__}: {e}")
    try:
        found += muv.stores(zip_code, radius)
    except Exception as e:
        errors.append(f"MUV store lookup failed: {type(e).__name__}: {e}")
    found.sort(key=lambda s: (s["distance_mi"] is None, s["distance_mi"] or 0))
    return found, errors


def validate(store):
    """Return a clean store dict or raise ValueError. Codes are used in a header / URL path."""
    chain = str(store.get("chain", "")).lower()
    code = str(store.get("code", ""))
    if chain not in CHAINS or not _CODE_RX.match(code):
        raise ValueError(f"Bad store: {store!r}")
    if chain == "muv" and code not in muv._BY_SLUG:
        raise ValueError(f"Unknown MUV store '{code}'")
    return {"chain": chain, "code": code,
            "name": str(store.get("name", code))[:120], "address": str(store.get("address", ""))[:200]}


def collect_stores(stores, log=print, sess=None):
    """Collect flower for each store in turn. One store failing does not stop the rest.
    Returns (rows, report) where report = [(label, n_rows, n_skipped, notes)]."""
    sess = sess or PoliteSession()
    rows, report = [], []
    for st in stores:
        label = f"{'Trulieve' if st['chain'] == 'trulieve' else 'MUV'} {st['name']}"
        log(f"Collecting {label} ...")
        try:
            if st["chain"] == "trulieve":
                r, skipped, loc = trulieve.collect(sess, store=st)
                notes = [f"store: {loc}"]
            else:
                r, skipped, notes = muv.collect(sess, st["code"])
        except Exception as e:
            log(f"  FAILED: {type(e).__name__}: {e}")
            report.append((label, 0, 0, [f"failed: {e}"]))
            continue
        rows += r
        report.append((label, len(r), skipped, notes))
        log(f"  {len(r)} products with terpene data, {skipped} skipped")
        for n in notes:
            log(f"  note: {n}")
    return rows, report
