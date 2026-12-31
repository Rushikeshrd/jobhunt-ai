import { ArrowLeft, Paperclip, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'

import ConfirmDialog from '../components/ConfirmDialog'
import ErrorState from '../components/ErrorState'
import Field from '../components/Field'
import FollowUpButton from '../components/FollowUpButton'
import Skeleton from '../components/Skeleton'
import StatusBadge from '../components/StatusBadge'
import useApi from '../hooks/useApi'
import {
  deleteOutreachEmail,
  getAiStatus,
  getGmailStatus,
  getOutreachEmail,
  sendOutreachEmail,
  suggestOutreachBody,
  updateOutreachEmail,
} from '../services/api'
import { firstMessage } from '../utils/errors'
import { formatDate, formatDateTime } from '../utils/format'
import { emailStatus } from '../utils/outreach'

export default function OutreachEmailPage() {
  const { id } = useParams()
  const load = useCallback((signal) => getOutreachEmail(id, signal), [id])
  const { data, error, loading, retry } = useApi(load)
  if (error) return <ErrorState error={error} onRetry={retry} />
  if (loading || data.id !== id) return <Skeleton className="h-96" />
  return <EmailEditor key={id} initial={data} />
}

const attachmentKey = (attachment) => (attachment ? `${attachment.type}:${attachment.id}` : '')
const toForm = (email) => ({ subject: email.subject, body: email.body, attachment: attachmentKey(email.attachment) })

function EmailEditor({ initial }) {
  const [email, setEmail] = useState(initial)
  const [form, setForm] = useState(() => toForm(initial))
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState('') // What is running, or empty.
  const [dialog, setDialog] = useState(null) // null, 'send' or 'delete'
  const [message, setMessage] = useState(null)
  const [error, setError] = useState(null)
  const gmail = useApi(getGmailStatus)
  const ai = useApi(getAiStatus)
  const navigate = useNavigate()
  const editable = email.status === 'draft' || email.status === 'failed'

  useEffect(() => {
    if (!dirty) return undefined
    const warn = (event) => event.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])

  const edit = (name) => (event) => {
    setForm({ ...form, [name]: event.target.value })
    setDirty(true)
    setMessage(null)
  }

  const run = async (label, action) => {
    setBusy(label)
    setError(null)
    setMessage(null)
    try {
      return await action()
    } catch (cause) {
      setError(firstMessage(cause.details) ?? cause.message)
      return null
    } finally {
      setBusy('')
    }
  }

  const show = (saved) => {
    setEmail(saved)
    setForm(toForm(saved))
    setDirty(false)
  }

  const save = () =>
    run('save', async () => {
      const [type, id] = form.attachment.split(':')
      const saved = await updateOutreachEmail(email.id, {
        subject: form.subject,
        body: form.body,
        attachment: form.attachment ? { type, id } : null,
      })
      show(saved)
      setMessage('Draft saved.')
      return saved
    })

  const suggest = () =>
    run('ai', async () => {
      const { body } = await suggestOutreachBody(email.id)
      setForm((current) => ({ ...current, body }))
      setDirty(true)
      setMessage('New text added. Check that every sentence is true, then save.')
    })

  // Saving first means the dialog shows exactly what will be sent.
  const openSend = async () => {
    if (!dirty || (await save())) setDialog('send')
  }

  const send = async () => {
    const sent = await run('send', () => sendOutreachEmail(email.id, email.updated_at))
    if (!sent) return
    setDialog(null)
    show(sent)
    if (sent.status === 'failed') gmail.refresh()
    else setMessage('Email sent.')
  }

  const remove = async () => {
    const done = await run('delete', async () => {
      await deleteOutreachEmail(email.id)
      return true
    })
    if (done) navigate(`/jobs/${email.job.id}#contacts`)
  }

  return (
    <>
      <Link
        to={`/jobs/${email.job.id}#contacts`}
        className="mb-4 inline-flex items-center gap-1.5 text-sm text-neutral-600 hover:text-neutral-900"
      >
        <ArrowLeft size={15} aria-hidden="true" />
        Back to job
      </Link>
      <header className="mb-6 flex flex-wrap items-start justify-between gap-4">
        <div className="min-w-0 flex-1 basis-72">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold">{email.is_follow_up ? 'Follow-up' : email.kind === 'hr' ? 'Email to HR' : 'Referral request'}</h1>
            <StatusBadge {...emailStatus(email)} />
          </div>
          <p className="mt-1 text-sm text-neutral-600">
            {email.job.title}, {email.job.company}
            {email.sent_at && ` · Sent ${formatDateTime(email.sent_at)}`}
          </p>
        </div>
        {editable && (
          <button type="button" className="btn" disabled={Boolean(busy)} onClick={() => setDialog('delete')}>
            <Trash2 size={15} aria-hidden="true" />
            Delete draft
          </button>
        )}
      </header>

      {email.status === 'failed' && (
        <p role="alert" className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {email.error_message}
        </p>
      )}
      {editable && gmail.data && !gmail.data.connected && (
        <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          You can write and save this email, but sending needs Gmail.{' '}
          <Link to="/settings#gmail" className="underline">
            {gmail.data.needs_reconnect ? 'Connect Gmail again' : 'Connect Gmail'} in Settings
          </Link>
          .
        </p>
      )}
      {editable && email.is_follow_up && email.warnings.length > 0 && (
        <ul className="mb-4 list-disc space-y-1 rounded-lg border border-amber-200 bg-amber-50 py-3 pr-4 pl-8 text-sm text-amber-900">
          {email.warnings.map((warning) => (
            <li key={warning}>{warning}</li>
          ))}
        </ul>
      )}
      {editable && email.previous_emails.length > 0 && (
        <p className="mb-4 rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
          You already emailed this person on {formatDate(email.previous_emails[0].sent_at)}: “{email.previous_emails[0].subject}”.
          {email.is_follow_up && ' Check Gmail first: the app cannot see whether they replied.'}
        </p>
      )}

      <fieldset disabled={!editable || Boolean(busy)} className="panel min-w-0 space-y-5 p-5">
        <div className="text-sm">
          <p className="mb-1.5 font-medium">To</p>
          <p className="break-words">
            {email.recipient_name && `${email.recipient_name}, `}
            {email.recipient_email}
          </p>
        </div>
        <Field label="Subject">
          {(control) => <input {...control} className="input" maxLength={300} value={form.subject} onChange={edit('subject')} />}
        </Field>
        <Field label="Message">
          {(control) => <textarea {...control} className="input" rows={16} maxLength={10000} value={form.body} onChange={edit('body')} />}
        </Field>
        {editable && !email.is_follow_up && ai.data?.available && (
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <button type="button" className="btn" onClick={suggest}>
              {busy === 'ai' ? 'Writing…' : 'Write with AI'}
            </button>
            <p className="min-w-0 flex-1 basis-64 text-xs text-neutral-600">
              Replaces the message above. Sends your work history and skills, and the job posting, to {ai.data.name}, without
              your contact details or the recipient&apos;s name and email.
            </p>
          </div>
        )}
        {editable ? (
          <Field label="Attachment" hint={form.attachment ? undefined : 'No resume will be attached.'}>
            {(control) => (
              <select {...control} className="input" value={form.attachment} onChange={edit('attachment')}>
                <option value="">No attachment</option>
                {email.attachment_options.map((option) => (
                  <option key={option.id} value={attachmentKey(option)}>
                    {option.label}
                  </option>
                ))}
              </select>
            )}
          </Field>
        ) : (
          <Attachment name={email.attachment_filename} />
        )}
      </fieldset>

      <div className="sticky bottom-0 mt-5 flex flex-wrap items-center gap-4 border-t border-neutral-200 bg-neutral-50 py-4">
        {editable && (
          <>
            <button
              type="button"
              className="btn btn-primary"
              disabled={Boolean(busy) || !gmail.data?.connected || !form.subject.trim() || !form.body.trim()}
              onClick={openSend}
            >
              Review and send
            </button>
            <button type="button" className="btn" disabled={Boolean(busy) || !dirty} onClick={save}>
              Save draft
            </button>
          </>
        )}
        {email.can_follow_up && (
          <FollowUpButton emailId={email.id} recipient={email.recipient_name || email.recipient_email} primary />
        )}
        <p role="status" className={`text-sm ${error ? 'text-red-700' : message ? 'text-green-800' : 'text-neutral-600'}`}>
          {error ?? message ?? (dirty ? 'You have unsaved changes.' : editable ? '' : 'Sent emails cannot be changed.')}
        </p>
      </div>

      {dialog === 'send' && (
        <ConfirmDialog
          title="Send this email now?"
          confirmLabel="Send email"
          busy={busy === 'send'}
          error={error}
          onConfirm={send}
          onCancel={() => setDialog(null)}
        >
          <dl className="space-y-1">
            <Row label="From">{gmail.data?.email}</Row>
            <Row label="To">{email.recipient_email}</Row>
            <Row label="Subject">{email.subject}</Row>
          </dl>
          <p className="mt-3 max-h-60 overflow-auto rounded-md border border-neutral-200 p-3 break-words whitespace-pre-line text-neutral-900">
            {email.body}
          </p>
          <div className="mt-3">
            <Attachment name={email.attachment_filename} />
          </div>
          {email.status === 'failed' && <p className="mt-3 text-red-800">Last attempt: {email.error_message}</p>}
          {email.warnings.length > 0 && (
            <ul className="mt-3 list-disc space-y-1 pl-5 text-amber-900">
              {email.warnings.map((warning) => (
                <li key={warning}>{warning}</li>
              ))}
            </ul>
          )}
        </ConfirmDialog>
      )}
      {dialog === 'delete' && (
        <ConfirmDialog
          title="Delete this draft?"
          confirmLabel="Delete draft"
          danger
          busy={busy === 'delete'}
          error={error}
          onConfirm={remove}
          onCancel={() => setDialog(null)}
        >
          The text will be permanently removed.
        </ConfirmDialog>
      )}
    </>
  )
}

function Row({ label, children }) {
  return (
    <div className="flex gap-2">
      <dt className="w-16 shrink-0">{label}</dt>
      <dd className="min-w-0 break-words text-neutral-900">{children}</dd>
    </div>
  )
}

function Attachment({ name }) {
  return (
    <p className="flex items-center gap-1.5 text-sm break-all">
      <Paperclip size={14} aria-hidden="true" />
      {name || 'No attachment'}
    </p>
  )
}
