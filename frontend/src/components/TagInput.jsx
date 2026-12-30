import { X } from 'lucide-react'
import { useState } from 'react'

export default function TagInput({ value, onChange, placeholder, ...inputProps }) {
  const [draft, setDraft] = useState('')

  const add = (text) => {
    const next = [...value]
    for (const item of text.split(',').map((part) => part.trim())) {
      if (item && !next.some((tag) => tag.toLowerCase() === item.toLowerCase())) next.push(item)
    }
    if (next.length !== value.length) onChange(next)
    setDraft('')
  }

  const handleKeyDown = (event) => {
    if (event.key === 'Enter') {
      event.preventDefault() // Add the tag instead of submitting the form.
      add(draft)
    } else if (event.key === 'Backspace' && !draft && value.length) {
      onChange(value.slice(0, -1))
    }
  }

  return (
    <div>
      <input
        {...inputProps}
        className="input"
        value={draft}
        placeholder={placeholder}
        onChange={(event) => (event.target.value.includes(',') ? add(event.target.value) : setDraft(event.target.value))}
        onKeyDown={handleKeyDown}
        onBlur={() => add(draft)}
      />
      {value.length > 0 && (
        <ul className="mt-2 flex flex-wrap gap-1.5">
          {value.map((tag) => (
            <li key={tag} className="flex items-center gap-1 rounded bg-neutral-100 py-1 pr-1 pl-2 text-sm">
              {tag}
              <button
                type="button"
                aria-label={`Remove ${tag}`}
                className="rounded p-0.5 text-neutral-500 hover:bg-neutral-200 hover:text-neutral-900"
                onClick={() => onChange(value.filter((other) => other !== tag))}
              >
                <X size={13} aria-hidden="true" />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
