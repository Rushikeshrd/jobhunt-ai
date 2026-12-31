import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { createOutreachEmail, deleteContact, findContactEmail, markBounced, undoBounced, verifyContact } from '../services/api'
import { contactStatus } from '../utils/contacts'
import { firstMessage } from '../utils/errors'
import { formatDate } from '../utils/format'
import { statusLabel } from '../utils/jobs'
import ConfirmDialog from './ConfirmDialog'
import Field from './Field'
import FollowUpButton from './FollowUpButton'
import StatusBadge from './StatusBadge'

/** `jobs` are the jobs an email could be about. With several, the user picks one. */
export default function ContactItem({ jobs, contact, data, onChange }) {
  const [choosing, setChoosing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState(null)
  const navigate = useNavigate()
  const searchable = data.providers.length > 0
  const label = contact.name || contact.email

  const write = async (job) => {
    setBusy(true)
    setError(null)
    try {
      const email = await createOutreachEmail(job.id, contact.id)
      navigate(`/outreach/${email.id}`)
    } catch (cause) {
      setError(firstMessage(cause.details) ?? cause.message)
      setBusy(false)
    }
  }

  const run = async (action) => {
    setBusy(true)
    setError(null)
    try {
      await action(contact.id)
      onChange()
    } catch (cause) {
      setError(firstMessage(cause.details) ?? cause.message)
    } finally {
      setBusy(false)
    }
  }

  const link = (href, text) =>
    href && (
      <a className="text-blue-800 underline" href={href} target="_blank" rel="noopener noreferrer">
        {text}
      </a>
    )

  return (
    <li className="flex flex-wrap items-start justify-between gap-x-6 gap-y-3 py-3 text-sm">
      <div className="min-w-0 flex-1 basis-64">
        <p className="flex flex-wrap items-center gap-2">
          <span className="font-medium break-words">{label}</span>
          <StatusBadge {...contactStatus(contact)} />
        </p>
        {contact.designation && <p>{contact.designation}</p>}
        {contact.name && contact.email && <p className="break-all">{contact.email}</p>}
        <p className="mt-1 text-xs text-neutral-600">{contact.status_note}</p>
        <p className="mt-1 flex flex-wrap gap-x-3 text-xs text-neutral-600">
          {link(contact.profile_url, 'Profile')}
          {link(contact.source_url, 'Source page')}
          <span>
            {contact.provider === 'manual' ? 'Added by you' : `From ${contact.provider_label}`} on{' '}
            {formatDate(contact.discovered_at)}
          </span>
          {contact.last_emailed_at && <span className="font-medium">Last emailed {formatDate(contact.last_emailed_at)}</span>}
        </p>
        {error && (
          <p role="alert" className="mt-2 text-red-700">
            {error}
          </p>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        {contact.can_email && contact.last_email_id && <FollowUpButton emailId={contact.last_email_id} recipient={label} />}
        {contact.can_email && jobs.length > 0 && (
          <button
            type="button"
            className="btn btn-primary"
            disabled={busy}
            aria-expanded={jobs.length > 1 ? choosing : undefined}
            onClick={() => (jobs.length > 1 ? setChoosing(!choosing) : write(jobs[0]))}
          >
            {contact.contact_type === 'hr' ? 'Write email' : 'Ask for referral'}
          </button>
        )}
        {searchable && contact.email && !contact.bounced_at && !contact.cannot_confirm && contact.verification_status !== 'verified' && (
          <button type="button" className="btn" disabled={busy} title="May use up to 1 credit" onClick={() => run(verifyContact)}>
            {busy ? 'Checking…' : 'Verify email'}
          </button>
        )}
        {searchable && data.domain && contact.name && !contact.email && (
          <button type="button" className="btn" disabled={busy} title="Uses 1 credit if an email is found" onClick={() => run(findContactEmail)}>
            {busy ? 'Searching…' : 'Find email'}
          </button>
        )}
        {contact.last_emailed_at && !contact.bounced_at && (
          <button
            type="button"
            className="btn"
            disabled={busy}
            title="Use this when Gmail tells you the email was not delivered"
            onClick={() => run(markBounced)}
          >
            Mark as bounced
          </button>
        )}
        {contact.bounced_at && (
          <button type="button" className="btn" disabled={busy} onClick={() => run(undoBounced)}>
            Undo bounced
          </button>
        )}
        <button type="button" className="btn" disabled={busy} aria-label={`Delete ${label}`} title="Delete" onClick={() => setDeleting(true)}>
          <Trash2 size={15} aria-hidden="true" />
        </button>
      </div>
      {choosing && (
        <JobChoice jobs={jobs} busy={busy} label={label} onChoose={write} />
      )}
      {deleting && (
        <ConfirmDialog
          title={`Delete ${label}?`}
          confirmLabel="Delete contact"
          danger
          busy={busy}
          error={error}
          onConfirm={() => run(deleteContact)}
          onCancel={() => setDeleting(false)}
        >
          This contact will be removed from every job at this company.
        </ConfirmDialog>
      )}
    </li>
  )
}

function JobChoice({ jobs, busy, label, onChoose }) {
  const [chosen, setChosen] = useState(jobs[0].id)
  return (
    <form
      className="flex w-full flex-wrap items-end gap-3 rounded-md border border-neutral-200 bg-neutral-50 p-4"
      onSubmit={(event) => {
        event.preventDefault()
        onChoose(jobs.find((job) => job.id === chosen))
      }}
    >
      <div className="min-w-0 flex-1 basis-64">
        <Field label={`Which job is the email to ${label} about?`}>
          {(control) => (
            <select {...control} className="input" value={chosen} onChange={(event) => setChosen(event.target.value)}>
              {jobs.map((job) => (
                <option key={job.id} value={job.id}>
                  {[job.title, job.location, job.application_status && statusLabel(job.application_status)].filter(Boolean).join(' · ')}
                </option>
              ))}
            </select>
          )}
        </Field>
      </div>
      <button type="submit" className="btn btn-primary" disabled={busy}>
        Create draft
      </button>
    </form>
  )
}
