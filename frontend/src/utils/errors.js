/** First readable message inside an API error value, which may be nested lists or objects. */
export function firstMessage(error) {
  if (!error) return undefined
  if (typeof error === 'string') return error
  for (const value of Object.values(error)) {
    const message = firstMessage(value)
    if (message) return message
  }
  return undefined
}

/** Message for one field, such as messageAt(errors, ['experience', 0, 'title']). */
export const messageAt = (errors, path) => firstMessage(path.reduce((value, key) => value?.[key], errors))
