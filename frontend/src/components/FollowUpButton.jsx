import { Reply } from 'lucide-react'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { createFollowUp } from '../services/api'
import { firstMessage } from '../utils/errors'

/** Opens a draft that follows up a sent email. Nothing is sent until the user confirms there. */
export default function FollowUpButton({ emailId, recipient, primary = false }) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const navigate = useNavigate()

  const start = async () => {
    setBusy(true)
    setError(null)
    try {
      const draft = await createFollowUp(emailId)
      navigate(`/outreach/${draft.id}`)
    } catch (cause) {
      setError(firstMessage(cause.details) ?? cause.message)
      setBusy(false)
    }
  }

  return (
    <>
      <button type="button" className={`btn ${primary ? 'btn-primary' : ''}`} disabled={busy} aria-label={`Follow up with ${recipient}`} onClick={start}>
        <Reply size={15} aria-hidden="true" />
        Follow up
      </button>
      {error && (
        <span role="alert" className="text-sm text-red-700">
          {error}
        </span>
      )}
    </>
  )
}
