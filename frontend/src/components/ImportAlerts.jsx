import { Mail } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import useApi from '../hooks/useApi'
import { getGmailStatus, importJobAlerts } from '../services/api'

/** Adds jobs from LinkedIn's alert emails, or leads to the setting that allows it. */
export default function ImportAlerts({ onDone }) {
  const { data: gmail } = useApi(getGmailStatus)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState(null)

  if (!gmail?.configured) return null
  if (!gmail.connected || !gmail.can_read) {
    return (
      <Link to="/settings#gmail" className="btn">
        <Mail size={16} aria-hidden="true" />
        Set up LinkedIn alerts
      </Link>
    )
  }

  const run = async () => {
    setBusy(true)
    setNotice(null)
    try {
      const result = await importJobAlerts()
      setNotice({ text: summary(result) })
      if (result.created) onDone()
    } catch (cause) {
      setNotice({ error: true, text: cause.message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="flex max-w-64 flex-col items-start gap-2">
      <button type="button" className="btn" disabled={busy} onClick={run}>
        <Mail size={16} aria-hidden="true" />
        {busy ? 'Reading alerts…' : 'Import LinkedIn alerts'}
      </button>
      <p role="status" className={`text-sm ${notice?.error ? 'text-red-700' : 'text-neutral-600'}`}>
        {notice?.text}
      </p>
    </div>
  )
}

function summary({ emails, created, unreadable }) {
  if (!emails) return 'No LinkedIn job alerts in the last 14 days.'
  const count = `${created} new ${created === 1 ? 'job' : 'jobs'} from ${emails} alert ${emails === 1 ? 'email' : 'emails'}.`
  return unreadable ? `${count} ${unreadable} could not be read.` : count
}
