import { useId } from 'react'

/** Label, control and error text. `children` receives the props that link them together. */
export default function Field({ label, hint, error, children }) {
  const id = useId()
  const message = error ?? hint
  return (
    <div>
      <label htmlFor={id} className="mb-1.5 block text-sm font-medium">
        {label}
      </label>
      {children({ id, 'aria-invalid': Boolean(error), 'aria-describedby': message ? `${id}-note` : undefined })}
      {message && (
        <p id={`${id}-note`} className={`mt-1 text-xs ${error ? 'text-red-700' : 'text-neutral-600'}`}>
          {message}
        </p>
      )}
    </div>
  )
}
