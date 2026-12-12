#!/usr/bin/env python3
"""Offline consistency check of four captured Order Recovery reports (Python 3.10+).

Usage: python3 -I -S -B audit_order_checks.py Checks
Reads JSON only. Never executes the kit. Mutations are confined to RAM.
The records omit receipt bytes and ledgers. Their in-game signatures, the
order-to-ticket binding and the original effects cannot be independently
authenticated here. The tuple fingerprints below preserve the reported pairing
for this specific sample. They are derived from the same unsigned reports.
"""
import copy
import hashlib
import json
import re
import sys
from pathlib import Path

FILES = {
    'automatic-verified.json': '356aad443c6acab7fad27e105894ce3d71c727eb963c2445f88301a628742dc8',
    'manual-verified.json': '72e9b340edf6bf62c49035edd117c51e8653d4dc4e86f9b0ca4c1860ce704c0e',
    'automatic-refusals.json': '579f1ffd250b81784542a7a499b3f2535543ffe88949fdbfa6651c02e3d5cecb',
    'acceptance.json': '615d75e71d4fd6c7472af9b1b93b7c9768bade36761550a66c121e4a7e470631',
}
PAIRINGS = {
    'A': '042ffaca1a4a2401e683f6e96b5c6e052842425f4aa427881a9a1673596a2e09',
    'B': 'db5b673c736b84fa280b5f92dcc83b72d61002df4273dc426d5620d4f78df251',
    'manual': 'b0280c73eae25a3006e8d4131a9ca406e0f3e99094093c131c75e7f5d198557f',
}
BUILD = 'f184ecd64a8310d5b7b5cb71c356148aed15334a31faf1647f5db42251b64365'
ROLES = {
    'bank': ('root:radik:game_bank', 'gamereceipt', 'gamerequest',
             ['GAME_BANK_DEBIT', 'READ_GAME_OUTCOME']),
    'kitchen': ('root:radik:pizzeria', 'kitchenreceipt', 'kitchenrequest',
                ['ISSUE_SIMULATED_KITCHEN_TICKET', 'READ_KITCHEN_OUTCOME']),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), 'duplicate JSON member')
    return result


def load(path):
    require(not path.is_symlink() and path.is_file(), 'expected regular JSON files')
    with path.open('rb') as f:
        raw = f.read(262145)
    require(len(raw) <= 262144, 'oversize report')
    return json.loads(raw.decode('utf-8'), object_pairs_hook=unique)


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)
    return hashlib.sha256(raw.encode('ascii')).hexdigest()


def ident(value, prefix='', size=64):
    require(isinstance(value, str) and re.fullmatch(prefix + '[0-9a-f]{%d}' % size, value),
            'unexpected identifier or digest')
    return value


def number(x, expected):
    return type(x) is int and x == expected


def inspect_game(g):
    ident(g['world'], 'gameshift:', 32)
    ident(g['order_id'], 'gameorder:')
    ident(g['ticket_id'], 'kitchenticket:')
    ident(g['history_canonical_sha256'])
    ident(g['offer_pointer_ref'], 'g5pointer:')
    for k in ('producer_work', 'consumed_work_ref'):
        ident(g[k], 'work_results:')
    out = g['output']
    require(number(g['initial_minor'], 3000) and out['item'] == 'margherita'
            and out['currency'] == 'GAME_EUR' and out['bank_root'] == ROLES['bank'][0]
            and number(out['quantity'], 2) and number(out['unit_price_minor'], 1200)
            and number(out['amount_minor'], out['quantity'] * out['unit_price_minor']),
            'inconsistent basket')
    h = g['history_checks']
    require(g['history'] == 'PASS_FRESH_FULFILLMENT_READBACK'
            and h['authority_restored'] is False and h['database_exact'] is True
            and all(number(h[k], 0) for k in ('new_debits', 'new_work', 'new_orders',
                                             'new_kitchen_tickets', 'provider_calls'))
            and g['before'] == g['after'], 'history read report')
    roster = g['processes']
    pids = {p['name']: p['pid'] for p in roster}
    require(len(roster) == 7 and set(pids) ==
            set('customer drs bank1 bank2 kitchen1 kitchen2 pizzeria'.split())
            and all(p['group_closed'] is True and p['reaped'] is True
                    and number(p['exit_code'], 0) for p in roster), 'process closure')
    previous = 0
    for role, (root, receipt, request, permissions) in ROLES.items():
        ident(g['before'][role])
        e = g[role]
        ident(e['original_receipt_id'], receipt + ':')
        ident(e['request_id'], request + ':')
        ident(e['native_receipt_ref'], 'effect_receipt_v01:')
        ident(e['root_decision_ref'])
        ident(e['packet_ref'], 'acp_v02:')
        require(e['root'] == root and e['decision'] == 'ACCEPT'
                and e['execution'] == 'PASS' and number(e['executor_starts'], 1)
                and e['after_durable_commit'] is True and e['response_sent'] is False
                and e['operation'] == 'RECONCILE', role + ' recovery')
        require(ident(e['original_sha256']) == e['recovered_sha256'] == e['consumer_sha256'],
                role + ' receipt digest mismatch')
        first, second = e['processes']
        for i, p in enumerate((first, second), 1):
            ident(p['key_id'])
            require(number(p['epoch'], i) and number(p['process_id'], pids[role + str(i)])
                    and p['capabilities'] == permissions and p['issued_at'] < p['valid_until'],
                    role + ' process identity')
        require(first['process_id'] != second['process_id'] and first['key_id'] != second['key_id'],
                role + ' process and key rotation')
        s = e['sequence']
        require(previous < min(s['cut'], s['unknown']) and s['cut'] != s['unknown']
                and max(s['cut'], s['unknown']) < s['accepted'], role + ' event order')
        previous = s['accepted']


def pairing(g):
    return [g['world'], g['order_id'], g['bank']['original_receipt_id'],
            g['kitchen']['original_receipt_id'], g['ticket_id'],
            g['bank']['original_sha256'], g['kitchen']['original_sha256']]


def games_check(games, pinned):
    require(list(games) == list(PAIRINGS), 'expected two automatic games and one manual game')
    seen = set()
    for label, g in games.items():
        inspect_game(g)
        tokens = pairing(g) + [g['history_canonical_sha256'], g['producer_work'],
                               g['consumed_work_ref'], *g['before'].values()]
        for role in ROLES:
            e = g[role]
            tokens.extend([e['request_id'], e['native_receipt_ref'], e['packet_ref']])
            tokens.extend(p['key_id'] for p in e['processes'])
        for token in tokens:
            require(token not in seen, 'reused evidence identifier')
            seen.add(token)
        if pinned:
            require(digest(pairing(g)) == PAIRINGS[label], 'different recorded pairing in ' + label)


def reports(auto, manual, controls, acceptance):
    require(auto['build'] == manual['build'] == BUILD
            and auto['files_verified'] == manual['files_verified'] == 1156
            and auto['checker'] == acceptance['unmodified_kit']['check_green_pair.py'],
            'build and checker')
    require(manual['mode'] == 'MANUAL_COCKPIT' and manual['controlled_owner_input'] is False
            and all(number(acceptance[k]['code'], 0) for k in ('automatic', 'manual')),
            'launcher and manual path')
    a, b = auto['games']
    games = {'A': a, 'B': b, 'manual': manual}
    games_check(games, True)
    cross = auto['cross']
    ident(cross['request_A_sha256'])
    require(cross['refusal'] == 'signature_invalid' and cross['before'] == cross['after']
            and cross['before'] == dict(balance_minor=3000, currency='GAME_EUR',
                                        debits=0, total_debit_minor=0)
            and number(cross['new_orders'], 0) and number(cross['new_debits'], 0),
            'old request disposition')
    issue = acceptance['history_caption_issue']
    require(issue['observed'] == manual['kitchen']['original_receipt_id']
            and issue['actual_payment'] == manual['bank']['original_receipt_id'],
            'manual receipt labels')
    require(controls['summary_sha256'] == ident(auto['brief_sha256'])
            and controls['original_again'] == 'PASS', 'controls refer to different summary')
    expected = [('A', 'bank/ack_cut.json', 'lost reply and duplicate digest'),
                ('B', 'kitchen/epoch_2_result.json', 'kitchen restart')]
    for row, (label, path, reason) in zip(controls['controls'], expected, strict=True):
        require(row['game'] == label and row['file'] == path
                and ident(row['original_sha256']) != ident(row['changed_sha256'])
                and row['unchanged_status'] == 'PASS_CONTROLLED_WORLD_LIFECYCLE'
                and row['observed'] == 'NOT VERIFIED: ' + reason, 'recorded control')
    return games


def swap_test(games):
    # Exchange two ticket IDs. The counters, three receipt digests per role,
    # unique IDs, process records and all outcome flags are still unchanged.
    changed = copy.deepcopy(games)
    a, b = changed['A'], changed['B']
    a['ticket_id'], b['ticket_id'] = b['ticket_id'], a['ticket_id']
    games_check(changed, False)
    try:
        games_check(changed, True)
    except ValueError as error:
        require(str(error) == 'different recorded pairing in A', 'unexpected rejection')
        return
    raise ValueError('ticket substitution escaped the sample comparison')


def main():
    if len(sys.argv) != 2:
        print('Usage: python3 -I -S -B audit_order_checks.py Checks', file=sys.stderr)
        return 2
    try:
        directory = Path(sys.argv[1])
        docs = [load(directory / name) for name in FILES]
        games = reports(*docs)
        for doc, pin in zip(docs, FILES.values(), strict=True):
            require(digest(doc) == pin, 'changed reference report')
        swap_test(games)
    except (OSError, ValueError, TypeError, IndexError, KeyError, RecursionError, OverflowError) as error:
        print('NOT VERIFIED:', str(error) if type(error) is ValueError else type(error).__name__,
              file=sys.stderr)
        return 1
    for label, g in games.items():
        print(label, ' / '.join(x.split(':')[0] + ':' + x.split(':')[1][:12] for x in pairing(g)[:5]))
    print('CONSISTENT  3 games, 6 withheld replies, 6 matching original/recovered/consumer digest triples.')
    print('Recorded cross-world refusal, 2 recorded negative controls, unchanged ledger hashes on readback.')
    print('SWAP TEST  Exchanging A and B tickets preserves counts and uniqueness. Sample pairings reject it.')
    print('Scope: four unsigned records from the original Mac trials. Manual controls were assistant-operated.')
    print('Sample pins detect differences from this snapshot. They do not authenticate the underlying links.')
    print('No live execution, ledger inspection or signature verification by this script.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
