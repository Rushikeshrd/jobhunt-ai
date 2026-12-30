export default function EmptyState({ title, children, action }) {
  return (
    <div className="panel px-6 py-12 text-center">
      <h2 className="font-medium">{title}</h2>
      <p className="mx-auto mt-1 max-w-md text-sm text-neutral-600">{children}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  )
}
