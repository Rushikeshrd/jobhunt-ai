const WORK_MODES = { remote: 'Remote', hybrid: 'Hybrid', onsite: 'On-site' }

export const workModeLabel = (value) => WORK_MODES[value] ?? ''

export function experienceLabel(job) {
  if (job.experience_min_years === null) return ''
  const min = Number(job.experience_min_years)
  if (job.experience_max_years === null) return `${min}+ years`
  return `${min}–${Number(job.experience_max_years)} years`
}

export function salaryLabel(job) {
  const amounts = [job.salary_min, job.salary_max].filter((value) => value !== null)
  if (!amounts.length) return ''
  const range = [...new Set(amounts)].map((value) => value.toLocaleString()).join('–')
  const prefix = job.salary_max === null ? 'From ' : job.salary_min === null ? 'Up to ' : ''
  return `${prefix}${job.salary_currency} ${range}${job.salary_period ? ` per ${job.salary_period}` : ''}`.trim()
}

export const APPLICATION_STATUSES = [
  { value: 'saved', label: 'Saved' },
  { value: 'applied', label: 'Applied' },
  { value: 'hr_contacted', label: 'HR Contacted' },
  { value: 'referral_requested', label: 'Referral Requested' },
  { value: 'interview', label: 'Interview' },
  { value: 'rejected', label: 'Rejected' },
  { value: 'offered', label: 'Offered' },
]

export const statusLabel = (value) => APPLICATION_STATUSES.find((status) => status.value === value)?.label ?? value

export const CRITERIA = {
  skills: 'Technical skills',
  role: 'Job title and role',
  experience: 'Experience',
  projects: 'Projects',
  location: 'Location and work mode',
  education: 'Education',
}
