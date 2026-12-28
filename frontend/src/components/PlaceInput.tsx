import { useEffect, useId, useRef, useState } from 'react'

import { searchPlaces } from '../api'
import type { Place } from '../types'

interface Props {
  label: string
  placeholder: string
  value: Place | null
  onChange: (place: Place | null) => void
}

/** A search box with suggestions, following the ARIA combobox pattern. */
export function PlaceInput({ label, placeholder, value, onChange }: Props) {
  const id = useId()
  const [text, setText] = useState<string | null>(null) // null while showing the chosen place
  const [places, setPlaces] = useState<Place[]>([])
  const [message, setMessage] = useState('')
  const [active, setActive] = useState(0)
  const request = useRef<AbortController | null>(null)
  const query = text?.trim() ?? ''
  const open = query.length >= 3 && (places.length > 0 || message !== '')

  useEffect(() => {
    if (query.length < 3) return
    const timer = setTimeout(async () => {
      request.current?.abort()
      const controller = (request.current = new AbortController())
      try {
        const found = await searchPlaces(query, controller.signal)
        setPlaces(found)
        setActive(0)
        setMessage(found.length ? '' : 'No match in the US or Canada')
      } catch (error) {
        if (controller.signal.aborted) return
        setPlaces([])
        setMessage((error as Error).message)
      }
    }, 250)
    return () => clearTimeout(timer)
  }, [query])

  useEffect(() => () => request.current?.abort(), [])

  function choose(place: Place) {
    onChange(place)
    close()
  }

  function close() {
    request.current?.abort()
    setText(null)
    setPlaces([])
    setMessage('')
  }

  function onKeyDown(event: React.KeyboardEvent) {
    if (event.key === 'Escape') close()
    if (!places.length) return
    if (event.key === 'ArrowDown') setActive((active + 1) % places.length)
    else if (event.key === 'ArrowUp') setActive((active + places.length - 1) % places.length)
    else if (event.key === 'Enter') choose(places[active])
    else return
    event.preventDefault()
  }

  return (
    <div className="field place">
      <label htmlFor={id}>{label}</label>
      <input
        id={id}
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-activedescendant={open && places.length ? `${id}-${active}` : undefined}
        aria-autocomplete="list"
        autoComplete="off"
        required
        placeholder={placeholder}
        value={text ?? value?.label ?? ''}
        onChange={(event) => {
          // Old suggestions must go, or Tab and Enter could pick a match for the previous text.
          request.current?.abort()
          setPlaces([])
          setMessage('')
          setText(event.target.value)
          if (value) onChange(null)
        }}
        onKeyDown={onKeyDown}
        onBlur={() => (places.length && text ? choose(places[active]) : close())}
      />
      {open && (
        <ul id={`${id}-list`} role="listbox" aria-label={label}>
          {places.map((place, i) => (
            <li
              key={place.label}
              id={`${id}-${i}`}
              role="option"
              aria-selected={i === active}
              onMouseEnter={() => setActive(i)}
              onMouseDown={(event) => {
                event.preventDefault()
                choose(place)
              }}
            >
              {place.label}
            </li>
          ))}
          {message && <li className="muted">{message}</li>}
        </ul>
      )}
    </div>
  )
}
