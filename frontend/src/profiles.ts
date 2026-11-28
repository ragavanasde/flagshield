import type { NormalizedFlag } from './types'

export type ProfileName = 'checkout' | 'data_pipeline'

export interface ProfileDefinition {
  name: ProfileName
  label: string
  flags: readonly string[]
  assertionSummary: string
}

export const PROFILE_ORDER: readonly ProfileName[] = ['checkout', 'data_pipeline']

export const PROFILE_CONFIGS: Record<ProfileName, ProfileDefinition> = {
  checkout: {
    name: 'checkout',
    label: 'Checkout',
    flags: ['checkout_v2', 'smart_discount', 'express_delivery'],
    assertionSummary: 'Validate HTTP status and payable total independently from the checkout implementation.',
  },
  data_pipeline: {
    name: 'data_pipeline',
    label: 'Data pipeline',
    flags: ['incremental_load', 'deduplication', 'schema_validation'],
    assertionSummary: 'Validate record count, unique IDs, updated values, missing records, and duplicate records independently from the pipeline implementation.',
  },
}

export function flagsForProfile(
  profile: ProfileName,
  available: readonly NormalizedFlag[],
): NormalizedFlag[] {
  const names = new Set(PROFILE_CONFIGS[profile].flags)
  return available.filter((flag) => names.has(flag.name))
}

export function profileAssertionSummary(profile: string): string {
  if (profile === 'checkout' || profile === 'data_pipeline') {
    return PROFILE_CONFIGS[profile].assertionSummary
  }
  return 'Exercise the selected server-owned profile and evaluate its independent assertions.'
}
