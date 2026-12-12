// Supplemental, offline control. Both replies carry the same original receipt.
// Swap whole signed envelopes on copies, keeping the observed request IDs fixed.
import assert from 'node:assert/strict'
import { execFileSync, spawnSync } from 'node:child_process'
import { copyFileSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { read, hash, signed, eq } from './lab/kit/proof.mjs'

const lab = fileURLToPath(new URL('./lab/', import.meta.url))
const source = join(lab, 'evidence')
const green = read(join(source, 'green.json'))
const [order] = green.result.orders
const baseline = () => execFileSync(process.execPath, ['kit/check.mjs', 'evidence'], { cwd: lab })
const before = baseline()
const tmp = mkdtempSync(join(tmpdir(), 'attempt-check-'))
const results = []

try {
  for (const name of ['preflight.json', 'service.json']) {
    copyFileSync(join(source, name), join(tmp, name))
  }
  for (const [role, scope, owner, repeat] of [
    ['bank', 'GAME', order.bank, 'POST'],
    ['kitchen', 'KITCHEN', order.payee, 'ACCEPT']
  ]) {
    const copy = structuredClone(green)
    const [initial, lookup, duplicate] = copy[role].messages
    eq([initial.response, lookup.op, duplicate.op], [null, 'RECONCILE', repeat])
    assert.notEqual(lookup.request_id, duplicate.request_id)
    const policy = lookup.request.value.policy_sha256
    const receipt = green[role].receipt
    signed(receipt, green.keys[role + '1'], scope + '_RECEIPT', hash(order), owner)
    eq(hash(receipt), green[role].cut.receipt_sha256)
    // Each request ID below is held fixed in its original message slot.
    // Only the RECONCILE request has its full signed body in the public recording.
    const pair = [lookup, duplicate]
    function verifyAndMatch(m) {
      const reply = signed(m.response, green.keys[role + '2'], scope + '_RESPONSE', policy, owner)
      eq(reply.order_id, order.order_id)
      eq(reply.receipt, receipt)
      eq(reply.duplicate, true)
      return reply.request_ref === m.request_id
    }
    const original = pair.map(verifyAndMatch)
    eq(original, [true, true])
    const saved = lookup.response
    lookup.response = duplicate.response
    duplicate.response = saved
    const crossed = pair.map(verifyAndMatch)
    eq(crossed, [false, false])
    // Also run the unmodified verifier on the crossed record, testing the
    // actual reason for refusal. A missing input or crash cannot pass this check.
    writeFileSync(join(tmp, 'green.json'), JSON.stringify(copy))
    const check = spawnSync(process.execPath, ['kit/verify.mjs', tmp], {
      cwd: lab, encoding: 'utf8', env: { ...process.env, NO_COLOR: '1' }
    })
    eq(check.status, 1)
    assert.match(check.stderr, /^REFUSED AssertionError/)
    for (const m of pair) assert(check.stderr.includes(m.request_id))
    results.push({
      role, calls: pair.map(m => m.op), receipt_sha256: hash(receipt),
      signed_replies_still_valid: 2, original_matches: original,
      crossed_matches: crossed, kit_verifier_on_swapped_copy: 'REFUSED'
    })
  }
  eq(baseline(), before)
  console.log(JSON.stringify({ results, original_rechecked: true }, null, 2))
} finally {
  rmSync(tmp, { recursive: true, force: true })
}
