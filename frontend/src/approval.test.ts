import assert from 'node:assert/strict'
import test from 'node:test'

import {
  approvalCanSubmit,
  approvalScopesMatch,
  buildApprovalScope,
} from './approval.ts'

const target = {
  connected: true,
  environment_id: 7,
  environment: 'Sandbox',
  project_id: 1,
}

test('approval is bound to the exact flags, profile, count, and verified target', () => {
  const approved = buildApprovalScope('checkout', ['alpha', 'beta'], 4, target)
  assert.equal(approvalScopesMatch(approved, structuredClone(approved)), true)
  assert.equal(
    approvalScopesMatch(
      approved,
      buildApprovalScope('checkout', ['beta', 'alpha'], 4, target),
    ),
    false,
  )
  assert.equal(
    approvalScopesMatch(
      approved,
      buildApprovalScope('checkout', ['alpha', 'beta'], 4, {
        ...target,
        environment_id: 8,
      }),
    ),
    false,
  )
})

test('cancelled or unchecked approval cannot submit an execution', () => {
  const current = buildApprovalScope('checkout', ['alpha'], 2, target)
  assert.equal(approvalCanSubmit(null, current, true), false)
  assert.equal(approvalCanSubmit(current, current, false), false)
  assert.equal(approvalCanSubmit(current, current, true), true)
})
