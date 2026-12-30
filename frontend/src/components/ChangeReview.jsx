/** AI suggestions beside the original text. `onRevert` is omitted for final versions. */
export default function ChangeReview({ changes, isReverted, onRevert }) {
  const applied = changes.filter((change) => change.applied)
  const rejected = changes.filter((change) => !change.applied)
  if (!changes.length) return null

  return (
    <section className="panel mb-6 p-5">
      <h2 className="font-medium">AI suggestions</h2>
      <p className="mt-1 text-sm text-neutral-600">
        {applied.length} applied, {rejected.length} rejected by the fact check. Check that each one still says what you
        actually did.
      </p>
      {applied.length > 0 && (
        <ol className="mt-4 divide-y divide-neutral-200 border-t border-neutral-200">
          {applied.map((change) => (
            <li key={change.before + change.after} className="py-4 text-sm">
              <p className="mb-2 text-neutral-600">{change.label}</p>
              <div className="grid gap-3 md:grid-cols-2">
                <p className="rounded bg-neutral-100 p-3">
                  <span className="mb-1 block text-xs text-neutral-600">Original</span>
                  {change.before || 'Empty'}
                </p>
                <p className="rounded bg-green-50 p-3">
                  <span className="mb-1 block text-xs text-neutral-600">Suggested</span>
                  {change.after}
                </p>
              </div>
              {onRevert &&
                (isReverted(change) ? (
                  <p className="mt-2 text-neutral-600">Not in use: you changed or reverted this text.</p>
                ) : (
                  <button type="button" className="btn mt-3" onClick={() => onRevert(change)}>
                    Use original
                  </button>
                ))}
            </li>
          ))}
        </ol>
      )}
      {rejected.length > 0 && (
        <details className="mt-3 text-sm">
          <summary className="cursor-pointer">Rejected suggestions ({rejected.length})</summary>
          <ul className="mt-3 space-y-3">
            {rejected.map((change) => (
              <li key={change.before + change.after} className="rounded bg-neutral-100 p-3">
                {change.after}
                <span className="mt-1 block text-red-700">{change.reason}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}
