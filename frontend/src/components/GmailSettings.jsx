import { useEffect, useRef, useState } from 'react'
import { useLocation, useSearchParams } from 'react-router-dom'

import useApi from '../hooks/useApi'
import { connectGmail, disconnectGmail, getGmailStatus, sendTestEmail } from '../services/api'
import ConfirmDialog from './ConfirmDialog'
import ErrorState from './ErrorState'
import Skeleton from './Skeleton'

// Set by the backend when Google sends the browser back.
const RESULTS = {
  connected: { ok: true, text: 'Gmail is connected.' },
  cancelled: { text: 'Gmail was not connected.' },
  permission: { text: 'Permission to send email was not given. Connect again and tick the box to send email.' },
  failed: { text: 'Gmail could not be connected. Try again. The server log shows the reason.' },
}

export default function GmailSettings() {
  const { data, error, loading, retry, refresh } = useApi(getGmailStatus)
  const [params] = useSearchParams()
  const { hash } = useLocation()
  const section = useRef(null)
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState(false)
  const [notice, setNotice] = useState(RESULTS[params.get('gmail')] ?? null)
  const focused = hash === '#gmail' || params.has('gmail')
  const ready = Boolean(data)

  useEffect(() => {
    if (focused && ready) section.current?.scrollIntoView()
  }, [focused, ready])

  const connect = async (read) => {
    setBusy(true)
    setNotice(null)
    try {
      const { url } = await connectGmail(read)
      window.location.assign(url)
    } catch (cause) {
      setNotice({ text: cause.message })
      setBusy(false)
    }
  }

  const test = async () => {
    setBusy(true)
    setNotice(null)
    try {
      const { email } = await sendTestEmail()
      setNotice({ ok: true, text: `Test email sent to ${email}. Check your inbox.` })
    } catch (cause) {
      setNotice({ text: cause.message })
      refresh()
    } finally {
      setBusy(false)
    }
  }

  const disconnect = async () => {
    setBusy(true)
    try {
      const { revoked } = await disconnectGmail()
      setNotice(
        revoked
          ? { ok: true, text: 'Gmail is disconnected.' }
          : { text: 'Gmail is disconnected here, but Google did not confirm it. Remove the app at myaccount.google.com/connections.' },
      )
      refresh()
    } catch (cause) {
      setNotice({ text: cause.message })
    } finally {
      setConfirming(false)
      setBusy(false)
    }
  }

  return (
    <section ref={section} className="panel mt-8 scroll-mt-6 p-5">
      <h2 className="font-medium">Gmail</h2>
      <p className="mt-1 mb-4 text-sm text-neutral-600">
        Used to send the emails you approve, one at a time. Reading LinkedIn job alerts is optional.
      </p>
      {loading && <Skeleton className="h-10" />}
      {error && <ErrorState error={error} onRetry={retry} />}
      {data && !data.configured && (
        <p className="rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-900">
          Not set up. Follow docs/OUTREACH.md to add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to .env, then restart the backend.
        </p>
      )}
      {data?.configured && (
        <div className="flex flex-wrap items-center gap-4 text-sm">
          {data.connected && <p>Connected as {data.email}</p>}
          {data.needs_reconnect && <p className="text-red-700">Access to {data.email} has expired.</p>}
          {!data.connected && (
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => connect(false)}>
              {data.needs_reconnect ? 'Connect again' : 'Connect Gmail'}
            </button>
          )}
          {data.connected && (
            <button type="button" className="btn" disabled={busy} title={`Sends one email to ${data.email}`} onClick={test}>
              Send test email
            </button>
          )}
          {(data.connected || data.needs_reconnect) && (
            <button type="button" className="btn" disabled={busy} onClick={() => setConfirming(true)}>
              Disconnect
            </button>
          )}
        </div>
      )}
      {data?.configured && (
        <div className="mt-4 border-t border-neutral-200 pt-4 text-sm">
          {data.connected && data.can_read ? (
            <p>LinkedIn job alerts can be imported from All Jobs.</p>
          ) : (
            <>
              <p className="mb-3 text-neutral-600">
                To import jobs from LinkedIn&apos;s alert emails, allow the app to read your mail. Google&apos;s permission covers
                the whole mailbox, but the app opens only emails from LinkedIn Job Alerts, and looks up the ID of an email you follow up
                on, so the reply joins the same conversation. It cannot change or delete any mail. To
                withdraw it, choose Disconnect.
              </p>
              <button type="button" className="btn" disabled={busy} onClick={() => connect(true)}>
                Allow reading job alerts
              </button>
            </>
          )}
        </div>
      )}
      {notice && (
        <p role="status" className={`mt-3 text-sm ${notice.ok ? 'text-green-800' : 'text-red-700'}`}>
          {notice.text}
        </p>
      )}
      {confirming && (
        <ConfirmDialog
          title="Disconnect Gmail?"
          confirmLabel="Disconnect"
          danger
          busy={busy}
          onConfirm={disconnect}
          onCancel={() => setConfirming(false)}
        >
          You will not be able to send emails until you connect again. Your outreach history is kept.
        </ConfirmDialog>
      )}
    </section>
  )
}
