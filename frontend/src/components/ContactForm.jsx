import { useId, useState } from 'react'

import { addContact, addDirectoryContact } from '../services/api'
import { CONTACT_TYPES } from '../utils/contacts'
import { firstMessage } from '../utils/errors'
import Field from './Field'

const FIELDS = [
  { name: 'name', label: 'Name' },
  { name: 'designation', label: 'Job title' },
  { name: 'email', label: 'Email', type: 'email', hint: 'Only an address you have seen. Do not guess one.' },
  { name: 'profile_url', label: 'Profile link', type: 'url', hint: 'Such as their LinkedIn page.' },
  { name: 'source_url', label: 'Page that shows the email', type: 'url', hint: 'With this link, the email counts as public.' },
]

/** Adds a contact to a job's company, or to any company when no `job` is given. */
export default function ContactForm({ job, type, companyNames, onSaved, onCancel }) {
  const listId = useId()
  const [values, setValues] = useState({
    ...Object.fromEntries(FIELDS.map(({ name }) => [name, ''])),
    ...(job ? { contact_type: type } : { contact_type: 'hr', company: '' }),
  })
  const change = (name) => (event) => setValues({ ...values, [name]: event.target.value })
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await (job ? addContact(job.id, values) : addDirectoryContact(values))
      onSaved()
    } catch (cause) {
      setError(cause)
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="mt-4 rounded-md border border-neutral-200 bg-neutral-50 p-4">
      <fieldset disabled={busy} className="grid gap-4 sm:grid-cols-2">
        {!job && (
          <>
            <Field label="Company" hint="Pick an existing name when it is suggested." error={firstMessage(error?.details?.company)}>
              {(control) => (
                <>
                  <input {...control} className="input" list={listId} required value={values.company} onChange={change('company')} />
                  <datalist id={listId}>
                    {companyNames.map((name) => (
                      <option key={name} value={name} />
                    ))}
                  </datalist>
                </>
              )}
            </Field>
            <Field label="Type">
              {(control) => (
                <select {...control} className="input" value={values.contact_type} onChange={change('contact_type')}>
                  {CONTACT_TYPES.map(({ value, title }) => (
                    <option key={value} value={value}>
                      {title}
                    </option>
                  ))}
                </select>
              )}
            </Field>
          </>
        )}
        {FIELDS.map(({ name, label, type: inputType = 'text', hint }) => (
          <Field key={name} label={label} hint={hint} error={firstMessage(error?.details?.[name])}>
            {(control) => (
              <input
                {...control}
                type={inputType}
                className="input"
                value={values[name]}
                onChange={change(name)}
              />
            )}
          </Field>
        ))}
      </fieldset>
      {error && !error.details && (
        <p role="alert" className="mt-3 text-sm text-red-700">
          {error.message}
        </p>
      )}
      <div className="mt-4 flex gap-2">
        <button type="submit" className="btn btn-primary" disabled={busy}>
          Save contact
        </button>
        <button type="button" className="btn" disabled={busy} onClick={onCancel}>
          Cancel
        </button>
      </div>
    </form>
  )
}
