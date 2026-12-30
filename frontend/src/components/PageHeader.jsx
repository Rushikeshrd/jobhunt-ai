export default function PageHeader({ title, description }) {
  return (
    <header className="mb-6">
      <h1 className="text-xl font-semibold">{title}</h1>
      {description && <p className="mt-1 text-sm text-neutral-600">{description}</p>}
    </header>
  )
}
