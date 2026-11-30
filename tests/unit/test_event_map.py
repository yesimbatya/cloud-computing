"""A graph edge means co-reporting in a filing, never a price correlation."""
import pandas as pd
from core.event_map import event_map


def test_unique_filings_define_nodes_and_unordered_pairs():
    items = pd.DataFrame({'accession_no':['A','A','A','A','B','B','C',None],
                          'item_code':['2.02','5.02','5.02','9.01','5.02','1.01','2.02','1.01']})
    g = event_map(items)
    assert {n['id']:n['filings'] for n in g['nodes']} == {'1.01':1,'2.02':2,'5.02':2}
    assert {(e['source'],e['target']):e['filings'] for e in g['edges']} == {('2.02','5.02'):1,('1.01','5.02'):1}
    assert g['filings'] == 3
    assert g['multi_item_filings'] == 2


def test_windows_and_statuses_do_not_multiply_edges():
    rows = pd.DataFrame({'accession_no':['A']*6,'item_code':['2.02','5.02']*3,'window_days':[1,1,5,5,20,20]})
    g = event_map(rows)
    assert g['edges'][0]['filings'] == 1
    assert g['nodes'][0]['filings'] == 1


def test_isolated_nodes_are_retained_and_empty_input_is_supported():
    assert event_map(pd.DataFrame(columns=['accession_no','item_code']))['nodes'] == []
    g = event_map(pd.DataFrame({'accession_no':['A','B'],'item_code':['2.02','5.02']}))
    assert len(g['nodes']) == 2 and g['edges'] == []


def test_graph_is_deterministic_and_drops_supporting_or_invalid_codes():
    rows = pd.DataFrame({'accession_no':['A']*5,'item_code':['2.02','1.01','9.01','','garbage']})
    assert event_map(rows) == event_map(rows.iloc[::-1])
    assert [n['id'] for n in event_map(rows)['nodes']] == ['1.01','2.02']
