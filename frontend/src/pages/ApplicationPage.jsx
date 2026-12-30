import { ArrowLeft, ExternalLink } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import ConfirmDialog from '../components/ConfirmDialog'
import ErrorState from '../components/ErrorState'
import Field from '../components/Field'
import Skeleton from '../components/Skeleton'
import useApi from '../hooks/useApi'
import { deleteApplication, getApplication, updateApplication } from '../services/api'
import { firstMessage } from '../utils/errors'
import { formatDateTime } from '../utils/format'
import { APPLICATION_STATUSES, statusLabel } from '../utils/jobs'

export default function ApplicationPage() {
  const { id } = useParams()
  const load = useCallback((signal) => getApplication(id, signal), [id])
  const { data, error, loading, retry } = useApi(load)
  if (error) return <ErrorState error={error} onRetry={retry} />
  if (loading || data.id !== id) return <Skeleton className="h-96" />
  return <ApplicationEditor key={id} initial={data} />
}

const resumeKey = (resume) => (resume ? `${resume.type}:${resume.id}` : '')
const toDateInput = (value) => {
  if (!value) return ''
  const day = new Date(value)
  return [day.getFullYear(), day.getMonth() + 1, day.getDate()].map((part) => String(part).padStart(2, '0')).join('-')
}
const toForm = (item) => ({
  status: item.status,
  applied_on: toDateInput(item.applied_at),
  resume: resumeKey(item.resume),
  contact: item.contact?.id ?? '',
  notes: item.notes,
})

function ApplicationEditor({ initial }) {
  const [item, setItem] = useState(initial)
  const [form, setForm] = useState(() => toForm(initial))
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState({})
  const [status, setStatus] = useState(null) // { ok, text }
  const [deleting, setDeleting] = useState(false)
  const navigate = useNavigate()
  const saved = toForm(item)
  // Only what the user changed is sent, so saving notes cannot overwrite anything else.
  const changed = Object.keys(form).filter((name) => form[name] !== saved[name])
  const dirty = changed.length > 0

  useEffect(() => {
    if (!dirty) return undefined
    const warn = (event) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const edit = (name) => (event) => {
    setForm({ ...form, [name]: event.target.value })
    setStatus(null)
  }

  const toPayload = (name) => {
    const value = form[name]
    if (name === 'resume' && value) {
      const [type, id] = value.split(':')
      return { type, id }
    }
    return ['applied_on', 'resume', 'contact'].includes(name) ? value || null : value
  }

  const save = async (event) => {
    event.preventDefault()
    setBusy(true)
    setErrors({})
    try {
      const result = await updateApplication(item.id, Object.fromEntries(changed.map((name) => [name, toPayload(name)])))
      setItem(result)
      setForm(toForm(result))
      setStatus({ ok: true, text: 'Changes saved.' })
    } catch (cause) {
      setErrors(cause.details ?? {})
      setStatus({ text: cause.message })
    } finally {
      setBusy(false)
    }
  }

  const remove = async () => {
    setBusy(true)
    try {
      await deleteApplication(item.id)
      navigate('/applications')
    } catch (cause) {
      setStatus({ text: cause.message })
      setDeleting(false)
      setBusy(false)
    }
  }

  const select = (name, label, options, empty) => (
    <Field label={label} error={firstMessage(errors[name])}>
      {(control) => (
        <select {...control} className="input" value={form[name]} onChange={edit(name)}>
          {empty && <option value="">{empty}</option>}
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      )}
    </Field>
  )

  return (
    <>
      <Link to="/applications" className="mb-4 inline-flex items-center gap-1.5 text-sm text-neutral-600 hover:text-neutral-900">
        <ArrowLeft size={15} aria-hidden="true" />
        Back to applications
      </Link>
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 basis-72">
          <h1 className="text-xl font-semibold break-words">{item.job.title}</h1>
          <p className="mt-1">{item.job.company}</p>
          <p className="mt-1 text-sm text-neutral-600">
            {item.job.location && `${item.job.location} · `}Updated {formatDateTime(item.updated_at)}
            {!item.job.is_active && ' · Job no longer listed'}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link className="btn" to={`/jobs/${item.job.id}`}>
            Job details
          </Link>
          <Link className="btn" to={`/jobs/${item.job.id}#contacts`}>
            Find contacts
          </Link>
          <a className="btn" href={item.job.application_url} target="_blank" rel="noopener noreferrer">
            Apply
            <ExternalLink size={15} aria-hidden="true" />
          </a>
        </div>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-[1fr_20rem]">
        <form onSubmit={save} className="panel p-5">
          <fieldset disabled={busy} className="space-y-5">
            <div className="grid gap-5 sm:grid-cols-2">
              {select('status', 'Status', APPLICATION_STATUSES)}
              <Field label="Application date" error={firstMessage(errors.applied_on)}>
                {(control) => <input {...control} type="date" className="input" value={form.applied_on} onChange={edit('applied_on')} />}
              </Field>
              {select('resume', 'Resume used', item.resume_options.map((option) => ({ value: resumeKey(option), label: option.label })), 'Not chosen')}
              {select('contact', 'Contact', item.contact_options.map(({ id, label }) => ({ value: id, label })), 'None')}
            </div>
            <Field label="Notes" error={firstMessage(errors.notes)}>
              {(control) => (
                <textarea
                  {...control}
                  className="input"
                  rows={7}
                  maxLength={10000}
                  placeholder="Interview dates, questions to ask, follow-ups"
                  value={form.notes}
                  onChange={edit('notes')}
                />
              )}
            </Field>
          </fieldset>
          <div className="mt-5 flex flex-wrap items-center gap-4">
            <button type="submit" className="btn btn-primary" disabled={busy || !dirty}>
              Save changes
            </button>
            <button type="button" className="btn" disabled={busy} onClick={() => setDeleting(true)}>
              Stop tracking
            </button>
            <p role="status" className={`text-sm ${status ? (status.ok ? 'text-green-800' : 'text-red-700') : 'text-neutral-600'}`}>
              {status?.text ?? (dirty ? 'You have unsaved changes.' : '')}
            </p>
          </div>
        </form>

        <section className="panel p-5">
          <h2 className="mb-3 font-medium">History</h2>
          <ol className="space-y-3 text-sm">
            {item.history.map((event) => (
              <li key={`${event.type}${event.at}`} className="border-l-2 border-neutral-200 pl-3">
                {event.type === 'status' ? (
                  <p>{statusLabel(event.status)}</p>
                ) : (
                  <p className="break-words">
                    Emailed {event.recipient}:{' '}
                    <Link to={`/outreach/${event.id}`} className="text-blue-800 underline">
                      {event.subject}
                    </Link>
                  </p>
                )}
                <p className="text-xs text-neutral-600">{formatDateTime(event.at)}</p>
              </li>
            ))}
          </ol>
        </section>
      </div>

      {deleting && (
        <ConfirmDialog
          title="Stop tracking this job?"
          confirmLabel="Stop tracking"
          danger
          busy={busy}
          onConfirm={remove}
          onCancel={() => setDeleting(false)}
        >
          Its status, notes and status history will be permanently removed. The job, your resumes and sent emails are kept.
        </ConfirmDialog>
      )}
    </>
  )
}
