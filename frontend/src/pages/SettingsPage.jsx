import { useState } from 'react'

import ErrorState from '../components/ErrorState'
import Field from '../components/Field'
import GmailSettings from '../components/GmailSettings'
import JobSources from '../components/JobSources'
import PageHeader from '../components/PageHeader'
import Skeleton from '../components/Skeleton'
import TagInput from '../components/TagInput'
import useApi from '../hooks/useApi'
import { getProfile, updateProfile } from '../services/api'
import { firstMessage } from '../utils/errors'

const WORK_MODES = [
  { value: 'remote', label: 'Remote' },
  { value: 'hybrid', label: 'Hybrid' },
  { value: 'onsite', label: 'On-site' },
]
const WEIGHTS = [
  { name: 'skills', label: 'Technical skills' },
  { name: 'role', label: 'Job title and role' },
  { name: 'experience', label: 'Experience' },
  { name: 'projects', label: 'Projects' },
  { name: 'location', label: 'Location and work mode' },
  { name: 'education', label: 'Education' },
]
const NUMBER_FIELDS = ['total_experience_years', 'notice_period_days', 'min_salary', 'max_salary']

// Inputs need strings; the API uses null for an empty number.
const toForm = (section) => Object.fromEntries(Object.entries(section).map(([key, value]) => [key, value ?? '']))
const toPayload = (section) =>
  Object.fromEntries(
    Object.entries(section).map(([key, value]) => [key, NUMBER_FIELDS.includes(key) && value === '' ? null : value]),
  )

export default function SettingsPage() {
  const { data, error, loading, retry } = useApi(getProfile)
  return (
    <>
      <PageHeader title="Settings" description="Used to match jobs and personalize resumes and emails." />
      {loading && (
        <div className="panel space-y-5 p-5" aria-busy="true">
          {[1, 2, 3, 4].map((n) => (
            <Skeleton key={n} className="h-10" />
          ))}
        </div>
      )}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data && <ProfileForm initial={data} />}
      {/* After the profile, so returning from Google can scroll to the right place. */}
      {!loading && <GmailSettings />}
      <JobSources />
    </>
  )
}

function ProfileForm({ initial }) {
  const [form, setForm] = useState({ profile: toForm(initial.profile), preferences: toForm(initial.preferences) })
  const [errors, setErrors] = useState({})
  const [status, setStatus] = useState({ type: 'idle' })

  const setValue = (section, name, value) => {
    setForm((current) => ({ ...current, [section]: { ...current[section], [name]: value } }))
    setStatus({ type: 'idle' })
  }

  const field = (section, name, label, props = {}) => (
    <Field label={label} hint={props.hint} error={firstMessage(errors[section]?.[name])}>
      {(control) =>
        props.tags ? (
          <TagInput
            {...control}
            value={form[section][name]}
            placeholder={props.placeholder}
            onChange={(value) => setValue(section, name, value)}
          />
        ) : (
          <input
            {...control}
            {...props.input}
            className="input"
            value={form[section][name]}
            onChange={(event) => setValue(section, name, event.target.value)}
          />
        )
      }
    </Field>
  )

  const toggleMode = (mode) => {
    const modes = form.preferences.work_modes
    setValue('preferences', 'work_modes', modes.includes(mode) ? modes.filter((m) => m !== mode) : [...modes, mode])
  }

  const handleSubmit = async (event) => {
    event.preventDefault()
    setErrors({})
    setStatus({ type: 'saving' })
    const preferences = toPayload(form.preferences)
    preferences.matching_weights = Object.fromEntries(
      Object.entries(preferences.matching_weights).map(([name, value]) => [name, Number(value)]),
    )
    try {
      const saved = await updateProfile({ profile: toPayload(form.profile), preferences })
      setForm({ profile: toForm(saved.profile), preferences: toForm(saved.preferences) })
      setStatus({ type: 'saved' })
    } catch (error) {
      setErrors(error.details ?? {})
      setStatus({ type: 'error', message: error.message })
    }
  }

  const weights = form.preferences.matching_weights
  const weightTotal = Object.values(weights).reduce((total, value) => total + Number(value), 0)
  const weightError = firstMessage(errors.preferences?.matching_weights)
  const saving = status.type === 'saving'
  return (
    <form onSubmit={handleSubmit} noValidate>
      <fieldset disabled={saving} className="space-y-6">
        <section className="panel p-5">
          <h2 className="mb-4 font-medium">Profile</h2>
          <div className="grid gap-5 sm:grid-cols-2">
            {field('profile', 'full_name', 'Full name', { input: { autoComplete: 'name' } })}
            {field('profile', 'email', 'Email address', { input: { type: 'email', autoComplete: 'email' } })}
            {field('profile', 'current_designation', 'Current designation')}
            {field('profile', 'total_experience_years', 'Total experience (years)', {
              input: { type: 'number', min: 0, step: 0.1 },
            })}
            {field('profile', 'notice_period_days', 'Notice period (days)', { input: { type: 'number', min: 0 } })}
          </div>
          <div className="mt-5">
            {field('profile', 'skills', 'Technical skills', { tags: true, hint: 'Press Enter or comma to add.' })}
          </div>
        </section>

        <section className="panel p-5">
          <h2 className="mb-4 font-medium">Job preferences</h2>
          <div className="grid gap-5 sm:grid-cols-2">
            {field('preferences', 'preferred_roles', 'Preferred roles', { tags: true, placeholder: 'Backend Developer' })}
            {field('preferences', 'preferred_locations', 'Preferred locations', { tags: true, placeholder: 'City or country' })}
          </div>
          <div role="group" aria-labelledby="work-mode-label" className="mt-5">
            <p id="work-mode-label" className="mb-2 text-sm font-medium">
              Preferred work mode
            </p>
            <div className="flex flex-wrap gap-5">
              {WORK_MODES.map(({ value, label }) => (
                <label key={value} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    className="size-4 accent-blue-700"
                    checked={form.preferences.work_modes.includes(value)}
                    onChange={() => toggleMode(value)}
                  />
                  {label}
                </label>
              ))}
            </div>
          </div>
          <div className="mt-5 grid gap-5 sm:grid-cols-3">
            {field('preferences', 'min_salary', 'Minimum salary (per year)', { input: { type: 'number', min: 0 } })}
            {field('preferences', 'max_salary', 'Maximum salary (per year)', { input: { type: 'number', min: 0 } })}
            {field('preferences', 'salary_currency', 'Currency', {
              input: { maxLength: 3 },
              hint: 'Three-letter code, such as INR or USD.',
            })}
          </div>
        </section>

        <section className="panel p-5">
          <h2 className="font-medium">Match score</h2>
          <p className="mt-1 mb-4 text-sm text-neutral-600">How much each part counts towards a job&apos;s match percentage.</p>
          <div className="grid gap-5 sm:grid-cols-3">
            {WEIGHTS.map(({ name, label }) => (
              <Field key={name} label={`${label} (%)`}>
                {(control) => (
                  <input
                    {...control}
                    type="number"
                    min={0}
                    max={100}
                    className="input"
                    value={weights[name]}
                    onChange={(event) =>
                      setValue('preferences', 'matching_weights', { ...weights, [name]: event.target.value })
                    }
                  />
                )}
              </Field>
            ))}
          </div>
          <p className={`mt-3 text-sm ${weightTotal === 100 && !weightError ? 'text-neutral-600' : 'text-red-700'}`}>
            {weightError ?? `Total: ${weightTotal}%${weightTotal === 100 ? '' : '. It must be 100%.'}`}
          </p>
        </section>
      </fieldset>

      <div className="mt-5 flex items-center gap-4">
        <button type="submit" className="btn btn-primary" disabled={saving}>
          {saving ? 'Saving…' : 'Save changes'}
        </button>
        <p role="status" className={`text-sm ${status.type === 'error' ? 'text-red-700' : 'text-green-800'}`}>
          {status.type === 'saved' && 'Changes saved.'}
          {status.type === 'error' && status.message}
        </p>
      </div>
    </form>
  )
}
