import { Plus, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'

import { updateResume } from '../services/api'
import { firstMessage, messageAt } from '../utils/errors'
import { CATEGORIES, fromResumeForm, toResumeForm } from '../utils/resumes'
import Field from './Field'
import TagInput from './TagInput'

const LINES_HINT = 'One item per line.'
const DATES = [
  { name: 'start_date', label: 'Start date' },
  { name: 'end_date', label: 'End date' },
]
const REPEATED_SECTIONS = [
  {
    name: 'experience',
    title: 'Experience',
    addLabel: 'Add experience',
    fields: [
      { name: 'title', label: 'Job title' },
      { name: 'company', label: 'Company' },
      ...DATES,
      { name: 'location', label: 'Location' },
      { name: 'description', label: 'Responsibilities and results', lines: true },
    ],
  },
  {
    name: 'projects',
    title: 'Projects',
    addLabel: 'Add project',
    fields: [
      { name: 'name', label: 'Project name' },
      { name: 'link', label: 'Link' },
      { name: 'technologies', label: 'Technologies', tags: true },
      { name: 'description', label: 'Description', lines: true },
    ],
  },
  {
    name: 'education',
    title: 'Education',
    addLabel: 'Add education',
    fields: [
      { name: 'degree', label: 'Degree' },
      { name: 'institution', label: 'Institution' },
      ...DATES,
      { name: 'details', label: 'Details', lines: true },
    ],
  },
]

// Entries have no id of their own, so give each one a stable key for React.
let nextKey = 0
const withKeys = (form) => {
  const keyed = { ...form }
  for (const { name } of REPEATED_SECTIONS) keyed[name] = form[name].map((item) => ({ ...item, _key: nextKey++ }))
  return keyed
}
const withoutKeys = (form) => {
  const plain = { ...form }
  for (const { name } of REPEATED_SECTIONS) {
    plain[name] = form[name].map((item) => Object.fromEntries(Object.entries(item).filter(([key]) => key !== '_key')))
  }
  return plain
}
const blankItem = (fields) => ({
  ...Object.fromEntries(fields.map((field) => [field.name, field.tags ? [] : ''])),
  _key: nextKey++,
})

export default function ResumeEditor({ resume, onSaved }) {
  const [title, setTitle] = useState(resume.title)
  const [category, setCategory] = useState(resume.category)
  const [form, setForm] = useState(() => withKeys(toResumeForm(resume.parsed_data)))
  const [dirty, setDirty] = useState(false)
  const [saving, setSaving] = useState(false)
  const [saved, setSaved] = useState(false)
  const [error, setError] = useState(null)

  useEffect(() => {
    if (!dirty) return undefined
    const warn = (event) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const edited = (setter) => (value) => {
    setter(value)
    setDirty(true)
    setSaved(false)
  }
  const updateForm = edited(setForm)
  const setRoot = (name, value) => updateForm((current) => ({ ...current, [name]: value }))
  const setContact = (name, value) =>
    updateForm((current) => ({ ...current, contact: { ...current.contact, [name]: value } }))
  const setItem = (section, index, name, value) =>
    updateForm((current) => ({
      ...current,
      [section]: current[section].map((item, i) => (i === index ? { ...item, [name]: value } : item)),
    }))

  const handleSubmit = async (event) => {
    event.preventDefault()
    setSaving(true)
    setError(null)
    try {
      const result = await updateResume(resume.id, { title, category, parsed_data: fromResumeForm(withoutKeys(form)) })
      setDirty(false)
      setSaved(true)
      onSaved(result)
    } catch (cause) {
      setError(cause)
    } finally {
      setSaving(false)
    }
  }

  const dataErrors = error?.details?.parsed_data
  const control = (path, value, onChange, { label, lines, tags, rows = 4, hint }) => (
    <Field key={path.join('.')} label={label} hint={hint ?? (lines ? LINES_HINT : undefined)} error={messageAt(dataErrors, path)}>
      {(props) => {
        if (tags) return <TagInput {...props} value={value} onChange={onChange} placeholder="Press Enter or comma to add" />
        const common = { ...props, className: 'input', value, onChange: (event) => onChange(event.target.value) }
        return lines || rows > 4 ? <textarea {...common} rows={rows} /> : <input {...common} />
      }}
    </Field>
  )

  return (
    <form onSubmit={handleSubmit} noValidate>
      <fieldset disabled={saving} className="min-w-0 space-y-6">
        <section className="panel grid gap-5 p-5 sm:grid-cols-2">
          <Field label="Resume name" error={firstMessage(error?.details?.title)}>
            {(props) => (
              <input
                {...props}
                className="input"
                maxLength={150}
                value={title}
                onChange={(event) => edited(setTitle)(event.target.value)}
              />
            )}
          </Field>
          <Field label="Category">
            {(props) => (
              <select {...props} className="input" value={category} onChange={(event) => edited(setCategory)(event.target.value)}>
                {CATEGORIES.map(({ value, label }) => (
                  <option key={value} value={value}>
                    {label}
                  </option>
                ))}
              </select>
            )}
          </Field>
        </section>

        <section className="panel p-5">
          <h2 className="mb-4 font-medium">Contact</h2>
          <div className="grid gap-5 sm:grid-cols-2">
            {[
              ['name', 'Name'],
              ['email', 'Email'],
              ['phone', 'Phone'],
              ['location', 'Location'],
            ].map(([name, label]) =>
              control(['contact', name], form.contact[name], (value) => setContact(name, value), { label }),
            )}
          </div>
          <div className="mt-5">
            {control(['contact', 'links'], form.contact.links, (value) => setContact('links', value), {
              label: 'Links',
              lines: true,
              rows: 2,
            })}
          </div>
        </section>

        <section className="panel space-y-5 p-5">
          <h2 className="font-medium">Summary and skills</h2>
          {control(['summary'], form.summary, (value) => setRoot('summary', value), { label: 'Summary', rows: 5 })}
          {control(['skills'], form.skills, (value) => setRoot('skills', value), { label: 'Skills', tags: true })}
        </section>

        {REPEATED_SECTIONS.map(({ name: section, title: heading, addLabel, fields }) => (
          <section key={section} className="panel p-5">
            <h2 className="font-medium">{heading}</h2>
            {form[section].length === 0 && <p className="mt-2 text-sm text-neutral-600">Nothing was found for this section.</p>}
            <ol className="divide-y divide-neutral-200">
              {form[section].map((item, index) => (
                <li key={item._key} className="py-5">
                  <div className="mb-3 flex items-center justify-between">
                    <h3 className="text-sm text-neutral-600">
                      {heading} {index + 1}
                    </h3>
                    <button
                      type="button"
                      className="btn"
                      aria-label={`Remove ${heading.toLowerCase()} ${index + 1}`}
                      title="Remove"
                      onClick={() => setRoot(section, form[section].filter((other) => other !== item))}
                    >
                      <Trash2 size={15} aria-hidden="true" />
                    </button>
                  </div>
                  <div className="grid gap-4 sm:grid-cols-2">
                    {fields.map((field) => (
                      <div key={field.name} className={field.lines || field.tags ? 'sm:col-span-2' : ''}>
                        {control([section, index, field.name], item[field.name], (value) => setItem(section, index, field.name, value), field)}
                      </div>
                    ))}
                  </div>
                </li>
              ))}
            </ol>
            <button type="button" className="btn mt-3" onClick={() => setRoot(section, [...form[section], blankItem(fields)])}>
              <Plus size={16} aria-hidden="true" />
              {addLabel}
            </button>
          </section>
        ))}

        <section className="panel space-y-5 p-5">
          <h2 className="font-medium">Certifications and other details</h2>
          {control(['certifications'], form.certifications, (value) => setRoot('certifications', value), {
            label: 'Certifications',
            lines: true,
          })}
          {control(['achievements'], form.achievements, (value) => setRoot('achievements', value), {
            label: 'Achievements',
            lines: true,
          })}
          {control(['other'], form.other, (value) => setRoot('other', value), {
            label: 'Other text',
            rows: 5,
            hint: 'Sections that do not fit above, such as languages or interests.',
          })}
        </section>
      </fieldset>

      <div className="sticky bottom-0 mt-5 flex flex-wrap items-center gap-4 border-t border-neutral-200 bg-neutral-50 py-4">
        <button type="submit" className="btn btn-primary" disabled={saving}>
          {saving ? 'Saving…' : resume.reviewed_at ? 'Save changes' : 'Save as reviewed'}
        </button>
        <p role="status" className={`text-sm ${error ? 'text-red-700' : saved ? 'text-green-800' : 'text-neutral-600'}`}>
          {error ? error.message : saved ? 'Resume saved.' : dirty ? 'You have unsaved changes.' : ''}
        </p>
      </div>
    </form>
  )
}
