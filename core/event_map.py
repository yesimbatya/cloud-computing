"""Counts of official item categories co-reported in the same accession.

Counts all unique filing/items supplied, independent of prices, CAR status or
window. An edge is not a correlation, causal relationship or predictive signal.
"""
from collections import Counter
from itertools import combinations
import pandas as pd
from .items import item_name

SHORT_NAMES = {'1.01':'Agreements','1.02':'Terminations','1.03':'Bankruptcy','1.05':'Cybersecurity',
               '2.01':'Acquisitions','2.02':'Earnings','2.03':'Debt obligations','2.05':'Restructuring',
               '2.06':'Impairments','3.01':'Delisting','4.01':'Auditor changes','4.02':'Restatements',
               '3.02':'Equity sales','5.03':'Charter changes','5.04':'Plan suspension','5.02':'Leadership','5.07':'Shareholder votes','7.01':'Regulation FD','8.01':'Other events'}


def event_map(items: pd.DataFrame) -> dict:
    clean = items[['accession_no', 'item_code']].dropna().copy()
    clean['item_code'] = clean.item_code.astype(str).str.strip()
    clean = clean[clean.item_code.str.fullmatch(r'\d\.\d{2}') & (clean.item_code != '9.01')]
    clean = clean.drop_duplicates(['accession_no', 'item_code'])
    counts = clean.item_code.value_counts().to_dict()
    pairs = Counter()
    multi = 0
    for _, group in clean.groupby('accession_no', sort=False):
        codes = sorted(group.item_code)
        multi += len(codes) > 1
        pairs.update(combinations(codes, 2))
    return {
        'nodes': [{'id':code, 'name':item_name(code), 'short_name':SHORT_NAMES.get(code,item_name(code)),
                   'filings':int(counts[code])} for code in sorted(counts)],
        'edges': [{'source':a,'target':b,'filings':int(n)} for (a,b),n in sorted(pairs.items())],
        'filings':int(clean.accession_no.nunique()), 'multi_item_filings':int(multi),
    }
