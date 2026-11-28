import assert from 'node:assert/strict'
import test from 'node:test'

import { flagsForProfile, PROFILE_CONFIGS } from './profiles.ts'
import type { NormalizedFlag } from './types.ts'

const available = [
  'checkout_v2',
  'smart_discount',
  'express_delivery',
  'incremental_load',
  'deduplication',
  'schema_validation',
].map((name, index) => ({
  feature_id: index + 1,
  feature_uuid: null,
  feature_state_id: index + 101,
  name,
  enabled: false,
})) satisfies NormalizedFlag[]

test('profiles expose distinct application-specific flags', () => {
  assert.deepEqual(
    flagsForProfile('checkout', available).map((flag) => flag.name),
    ['checkout_v2', 'smart_discount', 'express_delivery'],
  )
  assert.deepEqual(
    flagsForProfile('data_pipeline', available).map((flag) => flag.name),
    ['incremental_load', 'deduplication', 'schema_validation'],
  )
  assert.equal(
    new Set([
      ...PROFILE_CONFIGS.checkout.flags,
      ...PROFILE_CONFIGS.data_pipeline.flags,
    ]).size,
    6,
  )
})

test('profile selection returns only flags that actually exist', () => {
  assert.deepEqual(
    flagsForProfile('data_pipeline', available.slice(0, 4)).map((flag) => flag.name),
    ['incremental_load'],
  )
})
