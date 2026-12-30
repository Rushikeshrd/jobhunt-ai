export const CATEGORIES = [
  { value: 'backend', label: 'Backend Developer' },
  { value: 'full_stack', label: 'Full Stack Developer' },
  { value: 'ai_ml', label: 'AI / ML Developer' },
  { value: 'other', label: 'Other' },
]
export const ACCEPTED_FILES = '.pdf,.docx'

export const categoryLabel = (value) => CATEGORIES.find((category) => category.value === value)?.label ?? value

export const formatSize = (bytes) =>
  bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`

export function reviewStatus(resume) {
  if (resume.reviewed_at) return { label: 'Reviewed', className: 'bg-green-50 text-green-800' }
  if (resume.parse_status === 'failed') return { label: 'Could not extract', className: 'bg-red-50 text-red-800' }
  return { label: 'Needs review', className: 'bg-amber-50 text-amber-800' }
}

// Bullet lists are edited as text, one item per line.
const LISTS = {
  root: ['certifications', 'achievements'],
  experience: ['description'],
  education: ['details'],
  projects: ['description'],
}
const convert = (item, names, change) => ({
  ...item,
  ...Object.fromEntries(names.map((name) => [name, change(item[name])])),
})
const convertAll = (data, change) => ({
  ...convert(data, LISTS.root, change),
  contact: convert(data.contact, ['links'], change),
  experience: data.experience.map((item) => convert(item, LISTS.experience, change)),
  education: data.education.map((item) => convert(item, LISTS.education, change)),
  projects: data.projects.map((item) => convert(item, LISTS.projects, change)),
})

export const toResumeForm = (data) => convertAll(data, (list) => list.join('\n'))
export const fromResumeForm = (form) =>
  convertAll(form, (text) =>
    text
      .split('\n')
      .map((line) => line.trim())
      .filter(Boolean),
  )

export const versionStatus = (version) =>
  version.status === 'final'
    ? { label: 'Final', className: 'bg-green-50 text-green-800' }
    : { label: 'Draft', className: 'bg-amber-50 text-amber-800' }
