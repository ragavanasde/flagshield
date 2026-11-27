import assert from 'node:assert/strict'
import test from 'node:test'

import {
  flagStateLabel,
  flagStateValueIsVerified,
  LatestRequestGate,
} from './flagState.ts'

test('only the latest feature-state request may update dashboard state', () => {
  const gate = new LatestRequestGate()
  const initial = gate.begin()
  const refreshed = gate.begin()

  assert.equal(gate.isLatest(initial), false)
  assert.equal(gate.isLatest(refreshed), true)

  gate.invalidate()
  assert.equal(gate.isLatest(refreshed), false)
})

test('temporary or unverified values are never presented as current state', () => {
  assert.equal(flagStateLabel(true, 'current'), 'Current verified: ON')
  assert.equal(flagStateLabel(false, 'pre_run'), 'Pre-run verified: OFF')
  assert.equal(flagStateLabel(true, 'verifying'), 'Current: verifying')
  assert.equal(flagStateLabel(true, 'unverified'), 'Current: unverified')
  assert.equal(flagStateValueIsVerified('verifying'), false)
  assert.equal(flagStateValueIsVerified('current'), true)
})
