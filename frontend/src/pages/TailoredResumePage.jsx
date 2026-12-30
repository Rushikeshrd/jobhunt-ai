import { ArrowLeft, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import ChangeReview from '../components/ChangeReview'
import ConfirmDialog from '../components/ConfirmDialog'
import DownloadButtons from '../components/DownloadButtons'
import ErrorState from '../components/ErrorState'
import Field from '../components/Field'
import MatchDetails from '../components/MatchDetails'
import Skeleton from '../components/Skeleton'
import StatusBadge from '../components/StatusBadge'
import TagInput from '../components/TagInput'
import useApi from '../hooks/useApi'
import {
  copyTailoredResume,
  deleteTailoredResume,
  finalizeTailoredResume,
  getTailoredResume,
  updateTailoredResume,
} from '../services/api'
import { firstMessage } from '../utils/errors'
import { fromResumeForm, toResumeForm, versionStatus } from '../utils/resumes'

export default function TailoredResumePage() {
  const { id } = useParams()
  const load = useCallback((signal) => getTailoredResume(id, signal), [id])
  const { data, error, loading, retry } = useApi(load)
  if (error) return <ErrorState error={error} onRetry={retry} />
  // After "new version" the id changes first; wait for the matching data.
  if (loading || data.id !== id) return <Skeleton className="h-96" />
  return <TailoredResume key={id} initial={data} />
}

const dates = (item) => [item.start_date, item.end_date].filter(Boolean).join(' – ')

function TailoredResume({ initial }) {
  const [version, setVersion] = useState(initial)
  const [form, setForm] = useState(() => toResumeForm(initial.content))
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState(false)
  const [dialog, setDialog] = useState(null) // null, 'finalize' or 'delete'
  const [message, setMessage] = useState(null)
  const [error, setError] = useState(null)
  const navigate = useNavigate()
  const isDraft = version.status === 'draft'

  useEffect(() => {
    if (!dirty) return undefined
    const warn = (event) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const edit = (update) => {
    setForm(update)
    setDirty(true)
    setMessage(null)
  }
  const setRoot = (name, value) => edit((current) => ({ ...current, [name]: value }))
  const setContact = (name, value) => edit((current) => ({ ...current, contact: { ...current.contact, [name]: value } }))
  const setItem = (section, index, name, value) =>
    edit((current) => ({
      ...current,
      [section]: current[section].map((item, i) => (i === index ? { ...item, [name]: value } : item)),
    }))

  const run = async (action) => {
    setBusy(true)
    setError(null)
    setMessage(null)
    try {
      return await action()
    } catch (cause) {
      setError(firstMessage(cause.details) ?? cause.message)
      return null
    } finally {
      setBusy(false)
    }
  }

  const save = () =>
    run(async () => {
      const saved = await updateTailoredResume(version.id, fromResumeForm(form))
      setVersion(saved)
      setForm(toResumeForm(saved.content))
      setDirty(false)
      setMessage('Draft saved.')
      return saved
    })

  const finalize = async () => {
    const saved = await run(() => finalizeTailoredResume(version.id))
    if (saved) {
      setVersion(saved)
      setDialog(null)
      setMessage('Your documents are ready to download.')
      window.scrollTo(0, 0)
    }
  }

  const copy = async () => {
    const created = await run(() => copyTailoredResume(version.id))
    if (created) navigate(`/tailored/${created.id}`)
  }

  const remove = async () => {
    const done = await run(async () => {
      await deleteTailoredResume(version.id)
      return true
    })
    if (done) navigate(`/jobs/${version.job.id}`)
  }

  // Saving first makes the warnings in the dialog describe the current text.
  const openFinalize = async () => {
    if (!dirty || (await save())) setDialog('finalize')
  }

  const contains = (change, text) =>
    change.section === 'summary'
      ? form.summary === text
      : form[change.section].some((item) => item.description.split('\n').includes(text))
  const revert = (change) => {
    if (change.section === 'summary') setRoot('summary', change.before)
    else {
      edit((current) => ({
        ...current,
        [change.section]: current[change.section].map((item) => ({
          ...item,
          description: item.description
            .split('\n')
            .map((line) => (line === change.after ? change.before : line))
            .join('\n'),
        })),
      }))
    }
  }

  const text = (label, value, onChange, { rows, hint } = {}) => (
    <Field label={label} hint={hint}>
      {(control) => {
        const props = { ...control, className: 'input', value, onChange: (event) => onChange(event.target.value) }
        return rows ? <textarea {...props} rows={rows} /> : <input {...props} />
      }}
    </Field>
  )

  const entries = (section, heading, title, detail, field) =>
    form[section].length > 0 && (
      <section className="panel p-5">
        <h2 className="font-medium">{heading}</h2>
        <ol className="divide-y divide-neutral-200">
          {form[section].map((item, index) => (
            <li key={title(item) + dates(item)} className="py-4">
              <div className="mb-3 flex items-start justify-between gap-3">
                <div>
                  <h3 className="text-sm font-medium">{title(item)}</h3>
                  <p className="text-sm text-neutral-600">{detail(item)}</p>
                </div>
                {isDraft && (
                  <button
                    type="button"
                    className="btn"
                    aria-label={`Leave out ${title(item)}`}
                    title="Leave out of this version"
                    onClick={() => setRoot(section, form[section].filter((other) => other !== item))}
                  >
                    <Trash2 size={15} aria-hidden="true" />
                  </button>
                )}
              </div>
              {text('Bullet points', item[field], (value) => setItem(section, index, field, value), {
                rows: Math.min(14, Math.max(2, Math.ceil(item[field].length / 90))),
                hint: 'One per line.',
              })}
            </li>
          ))}
        </ol>
      </section>
    )

  return (
    <>
      <Link
        to={`/jobs/${version.job.id}`}
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-neutral-600 hover:text-neutral-900"
      >
        <ArrowLeft size={15} aria-hidden="true" />
        Back to job
      </Link>
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 basis-72">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold break-words">Resume for {version.job.title}</h1>
            <StatusBadge {...versionStatus(version)} />
          </div>
          <p className="mt-1 text-sm text-neutral-600">
            {version.job.company} · Version {version.version_number} · From {version.source_title}
            {version.generated_by && ` · Wording by ${version.generated_by}`}
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <DownloadButtons version={version} />
          {!isDraft && (
            <button type="button" className="btn" disabled={busy} onClick={copy}>
              Edit as new version
            </button>
          )}
          <button type="button" className="btn" disabled={busy} onClick={() => setDialog('delete')}>
            <Trash2 size={15} aria-hidden="true" />
            Delete
          </button>
        </div>
      </header>

      <section className="panel mb-6 p-5" aria-label="Match details">
        <MatchDetails match={version.match}>
          <span className="text-sm text-neutral-600">
            Original resume: {Math.round(version.match.original_score)}%{dirty && ' · Save the draft to update the score'}
          </span>
        </MatchDetails>
        <p className="text-sm text-neutral-600">Missing skills are never added for you. Add one only if you have it.</p>
      </section>

      <ChangeReview
        changes={version.change_summary}
        isReverted={(change) => !contains(change, change.after)}
        onRevert={isDraft ? revert : undefined}
      />

      <fieldset disabled={!isDraft || busy} className="min-w-0 space-y-6">
        <section className="panel p-5">
          <h2 className="mb-4 font-medium">Contact</h2>
          <div className="grid gap-5 sm:grid-cols-2">
            {text('Name', form.contact.name, (value) => setContact('name', value))}
            {text('Email', form.contact.email, (value) => setContact('email', value))}
            {text('Phone', form.contact.phone, (value) => setContact('phone', value))}
            {text('Location', form.contact.location, (value) => setContact('location', value))}
          </div>
          <div className="mt-5">
            {text('Links', form.contact.links, (value) => setContact('links', value), { rows: 2, hint: 'One per line.' })}
          </div>
        </section>
        <section className="panel space-y-5 p-5">
          <h2 className="font-medium">Summary and skills</h2>
          {text('Summary', form.summary, (value) => setRoot('summary', value), { rows: 6 })}
          <Field label="Skills" hint="Most relevant to this job first.">
            {(control) => <TagInput {...control} value={form.skills} onChange={(value) => setRoot('skills', value)} />}
          </Field>
        </section>
        {entries('experience', 'Experience', (item) => [item.title, item.company].filter(Boolean).join(', '), (item) => [item.location, dates(item)].filter(Boolean).join(' · '), 'description')}
        {entries('projects', 'Projects', (item) => item.name, (item) => item.technologies.join(', '), 'description')}
        {form.education.length > 0 && (
          <section className="panel p-5 text-sm">
            <h2 className="mb-3 text-base font-medium">Education</h2>
            {form.education.map((item) => (
              <p key={item.degree + item.institution}>
                {[item.degree, item.institution, dates(item)].filter(Boolean).join(' · ')}
              </p>
            ))}
          </section>
        )}
        <section className="panel space-y-5 p-5">
          <h2 className="font-medium">Certifications and achievements</h2>
          {text('Certifications', form.certifications, (value) => setRoot('certifications', value), {
            rows: 3,
            hint: 'You can remove or reorder lines. The wording must match your original resume.',
          })}
          {text('Achievements', form.achievements, (value) => setRoot('achievements', value), { rows: 3, hint: 'One per line.' })}
          {form.other && text('Other text', form.other, (value) => setRoot('other', value), { rows: 4 })}
        </section>
      </fieldset>
      {isDraft && (
        <p className="mt-3 text-sm text-neutral-600">
          Job titles, companies, dates and education are locked.{' '}
          {version.source_resume ? (
            <>
              Correct them in the{' '}
              <Link to={`/resumes/${version.source_resume}`} className="underline">
                original resume
              </Link>
              , then tailor again.
            </>
          ) : (
            'The original resume has been deleted.'
          )}
        </p>
      )}

      <div className="sticky bottom-0 mt-5 flex flex-wrap items-center gap-4 border-t border-neutral-200 bg-neutral-50 py-4">
        {isDraft && (
          <>
            <button type="button" className="btn btn-primary" disabled={busy} onClick={openFinalize}>
              Finish and create files
            </button>
            <button type="button" className="btn" disabled={busy || !dirty} onClick={save}>
              Save draft
            </button>
          </>
        )}
        <p role="status" className={`text-sm ${error ? 'text-red-700' : message ? 'text-green-800' : 'text-neutral-600'}`}>
          {error ?? message ?? (dirty ? 'You have unsaved changes.' : isDraft ? '' : 'This version is final and cannot be edited.')}
        </p>
      </div>

      {dialog === 'finalize' && (
        <ConfirmDialog
          title="Is everything in this resume true?"
          confirmLabel="Yes, create files"
          busy={busy}
          error={error}
          onConfirm={finalize}
          onCancel={() => setDialog(null)}
        >
          <p>This creates the DOCX and PDF and locks this version. You can still make a new version from it.</p>
          {version.warnings.length > 0 && (
            <>
              <p className="mt-3 font-medium text-amber-900">Not found in your original resume or profile:</p>
              <ul className="mt-1 max-h-48 list-disc space-y-1 overflow-auto pl-5 text-amber-900">
                {version.warnings.map((warning) => (
                  <li key={warning}>{warning}</li>
                ))}
              </ul>
            </>
          )}
        </ConfirmDialog>
      )}
      {dialog === 'delete' && (
        <ConfirmDialog
          title={`Delete version ${version.version_number}?`}
          confirmLabel="Delete version"
          danger
          busy={busy}
          error={error}
          onConfirm={remove}
          onCancel={() => setDialog(null)}
        >
          This version and its files will be permanently removed. Your original resume is not affected.
        </ConfirmDialog>
      )}
    </>
  )
}
