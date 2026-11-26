import assert from 'node:assert/strict'
import test from 'node:test'

import {
  formatValue,
  isTerminalRunStatus,
  plannedCombinationCount,
  progressPercentage,
} from './formatters.ts'

test('combination counts are exhaustive only for one to six flags', () => {
  assert.equal(plannedCombinationCount(1), 2)
  assert.equal(plannedCombinationCount(3), 8)
  assert.equal(plannedCombinationCount(6), 64)
  assert.equal(plannedCombinationCount(0), 0)
  assert.equal(plannedCombinationCount(7), 0)
})

test('terminal status detection keeps pending and running active', () => {
  assert.equal(isTerminalRunStatus('pending'), false)
  assert.equal(isTerminalRunStatus('running'), false)
  assert.equal(isTerminalRunStatus('completed_with_failures'), true)
  assert.equal(isTerminalRunStatus('restoration_failed'), true)
})

test('progress is real, rounded and bounded', () => {
  assert.equal(progressPercentage(3, 8), 38)
  assert.equal(progressPercentage(8, 8), 100)
  assert.equal(progressPercentage(9, 8), 100)
})

test('currency-like assertion values remain explicitly in minor units', () => {
  assert.equal(formatValue(100, 'shipping_charge'), '100 minor units')
  assert.equal(formatValue(900, 'payable_total'), '900 minor units')
  assert.equal(formatValue(100, 'http_status'), '100')
})
