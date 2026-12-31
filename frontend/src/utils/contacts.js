const STATUSES = {
  verified: { label: 'Verified', className: 'bg-green-50 text-green-800' },
  public: { label: 'Public', className: 'bg-blue-50 text-blue-800' },
  unverified: { label: 'Unverified', className: 'bg-amber-50 text-amber-800' },
  invalid: { label: 'Invalid', className: 'bg-red-50 text-red-800' },
  not_found: { label: 'No email', className: 'bg-neutral-100 text-neutral-700' },
}
const BOUNCED = { label: 'Bounced', className: 'bg-red-50 text-red-800' }
const CANNOT_CONFIRM = { label: 'Checked, cannot confirm', className: 'bg-amber-50 text-amber-800' }
export const contactStatus = (contact) => {
  if (contact.bounced_at) return BOUNCED
  return contact.cannot_confirm ? CANNOT_CONFIRM : STATUSES[contact.verification_status]
}

export const CONTACT_TYPES = [
  {
    value: 'hr',
    title: 'HR and Talent Acquisition',
    find: 'Find HR contacts',
    empty: 'No HR contacts yet.',
    linkedin: 'recruiter',
  },
  {
    value: 'employee',
    title: 'Employees for a referral',
    find: 'Find employees',
    empty: 'No employees yet.',
    linkedin: 'software engineer',
  },
]

/** A search the user opens and reads themselves. The app never reads LinkedIn. */
export const linkedinSearchUrl = (company, words) =>
  `https://www.linkedin.com/search/results/people/?keywords=${encodeURIComponent(`${company} ${words}`)}`
