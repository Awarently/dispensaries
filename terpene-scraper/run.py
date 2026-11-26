"""Collect FLOWER products from Trulieve and MUV (Florida) and write terpenes.csv / terpenes.xlsx
sorted by total terpene % (highest first).

Usage:
  python run.py [--zip 32162] [--out .]          # nearest Trulieve to ZIP + MUV Lady Lake (daily default)
  python run.py --list-stores [--zip Z] [--radius 50]
  python run.py --stores trulieve:CODE,muv:ocala [--out .]
Web front end: python web.py
"""
import argparse
import sys
from pathlib import Path

from terpene_scraper import muv, trulieve
from terpene_scraper.http import PoliteSession
from terpene_scraper.output import write_all
from terpene_scraper.runner import collect_stores, find_stores, validate


def parse_store_ids(text):
    out = []
    for item in filter(None, (x.strip() for x in text.split(","))):
        chain, _, code = item.partition(":")
        name, addr = muv._BY_SLUG.get(code, (code, "")) if chain.lower() == "muv" else (code, "")
        out.append(validate({"chain": chain, "code": code, "name": name, "address": addr}))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--zip", default="32162", help="ZIP used to pick the nearest Trulieve store / list stores")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent), help="output directory")
    ap.add_argument("--stores", help="comma list of chain:code, e.g. trulieve:FL-SUM,muv:lady-lake")
    ap.add_argument("--list-stores", action="store_true", help="print stores near --zip and exit")
    ap.add_argument("--radius", type=float, default=50, help="miles, for --list-stores")
    args = ap.parse_args()

    sess = PoliteSession()
    if args.list_stores:
        stores, errors = find_stores(args.zip, args.radius, sess)
        for e in errors:
            print(e, file=sys.stderr)
        for s in stores:
            print(f"{s['distance_mi']:>6} mi  {s['id']:<32} {s['chain']} {s['name']} - {s['address']}")
        return

    if args.stores:
        stores = parse_store_ids(args.stores)
    else:
        try:
            near = trulieve.nearest_store(sess, args.zip)
            stores = [{"chain": "trulieve", "code": near["storecode"] or near["code"], "name": near["name"],
                       "address": f"{near['address']}, {near['city']}, FL {near['zipCode']}"}]
        except Exception as e:
            print(f"Trulieve store lookup FAILED: {type(e).__name__}: {e}", file=sys.stderr)
            stores = []
        name, addr = muv._BY_SLUG[muv.STORE_SLUG]
        stores.append({"chain": "muv", "code": muv.STORE_SLUG, "name": name, "address": addr})

    all_rows, report = collect_stores(stores, log=lambda m: print(m, flush=True), sess=sess)
    if not all_rows:
        sys.exit("No products collected; nothing written.")
    rows = write_all(all_rows, Path(args.out))

    print("\n=== Summary ===")
    for name, n, skipped, notes in report:
        print(f"{name}: {n} products with terpene data, {skipped} skipped (no terpene %)")
        for note in notes:
            print(f"   note: {note}")
    print(f"Total: {len(rows)} rows -> {Path(args.out) / 'terpenes.csv'} and terpenes.xlsx\n")
    print("Top 10 by total terpene %:")
    for i, r in enumerate(rows[:10], 1):
        thc = f"{r['thc_pct']:g}%" if r["thc_pct"] is not None else "n/a"
        price = r["sale_price"] or r["price"]
        print(f"{i:>2}. {r['terpene_pct']:.2f}% terps | THC {thc} | {r['dispensary']} | "
              f"{r['brand']} - {r['product_name']} ({r['weight']}) | ${price}")


if __name__ == "__main__":
    main()
