import { useState } from 'react'
import { Link } from 'react-router-dom'

import { removeSavedJob, setJobStatus } from '../services/api'
import { APPLICATION_STATUSES } from '../utils/jobs'
import Field from './Field'

export default function JobStatusSelect({ job, label, onChange }) {
  const [status, setStatus] = useState(job.application_status ?? '')
  const [applicationId, setApplicationId] = useState(job.application_id)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const change = async (event) => {
    const next = event.target.value
    setBusy(true)
    setError(null)
    try {
      const result = await (next ? setJobStatus(job.id, next) : removeSavedJob(job.id))
      setStatus(next)
      setApplicationId(next ? result.application_id : null)
      onChange?.()
    } catch (cause) {
      setError(cause.message)
    } finally {
      setBusy(false)
    }
  }

  // In a list the row already names the job, so the label is only read out.
  const field = (
    <Field label={label ? <span className="sr-only">{label}</span> : 'Application status'} error={error}>
      {(control) => (
        <select {...control} className="input" value={status} disabled={busy} onChange={change}>
          {(!status || status === 'saved') && <option value="">Not tracked</option>}
          {APPLICATION_STATUSES.map(({ value, label }) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      )}
    </Field>
  )
  if (label || !applicationId) return field
  return (
    <div>
      {field}
      <Link to={`/applications/${applicationId}`} className="mt-1 inline-block text-xs text-blue-800 underline">
        Notes and history
      </Link>
    </div>
  )
}
