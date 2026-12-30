import { Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { createOutreachEmail, deleteContact, findContactEmail, verifyContact } from '../services/api'
import { contactStatus } from '../utils/contacts'
import { firstMessage } from '../utils/errors'
import { formatDate } from '../utils/format'
import ConfirmDialog from './ConfirmDialog'
import StatusBadge from './StatusBadge'

export default function ContactItem({ job, contact, data, onChange }) {
  const [busy, setBusy] = useState(false)
  const [deleting, setDeleting] = useState(false)
  const [error, setError] = useState(null)
  const navigate = useNavigate()
  const label = contact.name || contact.email

  const write = async () => {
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
            {contact.provider === 'manual' ? 'Added by you' : `From ${data.provider ?? contact.provider}`} on{' '}
            {formatDate(contact.discovered_at)}
          </span>
        </p>
        {error && (
          <p role="alert" className="mt-2 text-red-700">
            {error}
          </p>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        {contact.can_email && (
          <button type="button" className="btn btn-primary" disabled={busy} onClick={write}>
            {contact.contact_type === 'hr' ? 'Write email' : 'Ask for referral'}
          </button>
        )}
        {data.provider && contact.email && contact.verification_status !== 'verified' && (
          <button type="button" className="btn" disabled={busy} title="Uses half a Hunter credit" onClick={() => run(verifyContact)}>
            {busy ? 'Checking…' : 'Verify email'}
          </button>
        )}
        {data.provider && data.domain && contact.name && !contact.email && (
          <button type="button" className="btn" disabled={busy} title="Uses 1 Hunter credit if an email is found" onClick={() => run(findContactEmail)}>
            {busy ? 'Searching…' : 'Find email'}
          </button>
        )}
        <button type="button" className="btn" disabled={busy} aria-label={`Delete ${label}`} title="Delete" onClick={() => setDeleting(true)}>
          <Trash2 size={15} aria-hidden="true" />
        </button>
      </div>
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
