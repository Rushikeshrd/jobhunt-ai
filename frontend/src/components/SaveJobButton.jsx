import { Bookmark } from 'lucide-react'
import { useState } from 'react'

import { removeSavedJob, setJobStatus } from '../services/api'
import { statusLabel } from '../utils/jobs'

/** Save or unsave a job. Jobs further along show their status instead. */
export default function SaveJobButton({ job, onChange }) {
  const [status, setStatus] = useState(job.application_status)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  if (status && status !== 'saved') {
    return <span className="rounded bg-blue-50 px-2 py-1 text-sm text-blue-800">{statusLabel(status)}</span>
  }

  const toggle = async () => {
    setBusy(true)
    setError(null)
    try {
      await (status ? removeSavedJob(job.id) : setJobStatus(job.id, 'saved'))
      setStatus(status ? null : 'saved')
      onChange?.()
    } catch (cause) {
      setError(cause.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <button
        type="button"
        className="btn"
        disabled={busy}
        aria-pressed={Boolean(status)}
        aria-label={`Save ${job.title} at ${job.company}`}
        onClick={toggle}
      >
        <Bookmark size={15} aria-hidden="true" className={status ? 'fill-current' : ''} />
        {status ? 'Saved' : 'Save'}
      </button>
      {error && (
        <span role="alert" className="text-xs text-red-700">
          {error}
        </span>
      )}
    </>
  )
}
