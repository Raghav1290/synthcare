import { useState, useEffect } from 'react'
import { useParams, Link } from 'react-router-dom'
import { api } from '../api'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorMessage from '../components/ErrorMessage'

function Section({ title, children, count }) {
  return (
    <div className="bg-white rounded-lg border border-gray-200 shadow-sm p-4 mb-4">
      <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3 flex items-center gap-2">
        {title}
        {count !== undefined && (
          <span className="bg-gray-100 text-gray-600 text-xs px-1.5 py-0.5 rounded-full">{count}</span>
        )}
      </h2>
      {children}
    </div>
  )
}

function Tag({ children, color = 'gray' }) {
  const colors = {
    green: 'bg-green-100 text-green-700',
    gray: 'bg-gray-100 text-gray-600',
    blue: 'bg-blue-100 text-blue-700',
    amber: 'bg-amber-100 text-amber-700',
  }
  return (
    <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${colors[color]}`}>
      {children}
    </span>
  )
}

export default function PatientDetail() {
  const { id } = useParams()
  const [patient, setPatient] = useState(null)
  const [summary, setSummary] = useState(null)
  const [summaryLoading, setSummaryLoading] = useState(false)
  const [summaryError, setSummaryError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)

  useEffect(() => {
    api.getPatient(id)
      .then(setPatient)
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false))
  }, [id])

  function loadSummary() {
    setSummaryLoading(true)
    setSummaryError(null)
    api.getSummary(id)
      .then((d) => setSummary(d.summary))
      .catch((e) => setSummaryError(e.message))
      .finally(() => setSummaryLoading(false))
  }

  if (loading) return <LoadingSpinner message="Loading patient record…" />
  if (error) return <ErrorMessage message={error} />
  if (!patient) return null

  return (
    <div>
      <div className="flex items-center gap-3 mb-6">
        <Link to="/" className="text-blue-600 hover:text-blue-800 text-sm">
          &larr; All Patients
        </Link>
      </div>

      {/* Demographics */}
      <Section title="Demographics">
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 text-sm">
          <div>
            <p className="text-gray-400 text-xs">Full name</p>
            <p className="font-semibold text-gray-800">{patient.name}</p>
          </div>
          <div>
            <p className="text-gray-400 text-xs">Date of birth</p>
            <p className="text-gray-800">{patient.dob}</p>
          </div>
          <div>
            <p className="text-gray-400 text-xs">Gender</p>
            <p className="text-gray-800 capitalize">{patient.gender}</p>
          </div>
          <div>
            <p className="text-gray-400 text-xs">Phone</p>
            <p className="text-gray-800">{patient.phone || '—'}</p>
          </div>
          <div className="col-span-2">
            <p className="text-gray-400 text-xs">Address</p>
            <p className="text-gray-800">{patient.address || '—'}</p>
          </div>
        </div>
      </Section>

      {/* LLM Summary */}
      <Section title="Clinical Summary (LLM-generated)">
        {!summary && !summaryLoading && !summaryError && (
          <div className="text-center py-4">
            <p className="text-sm text-gray-500 mb-3">
              Click to generate a plain-language summary using the local LLM.
            </p>
            <button
              onClick={loadSummary}
              className="bg-blue-600 text-white px-5 py-2 rounded-md text-sm hover:bg-blue-700 transition-colors"
            >
              Generate Summary
            </button>
          </div>
        )}
        {summaryLoading && <LoadingSpinner message="Generating summary with LLM (may take up to 2 minutes)…" />}
        {summaryError && <ErrorMessage message={summaryError} />}
        {summary && (
          <div className="text-sm text-gray-700 whitespace-pre-wrap leading-relaxed bg-gray-50 rounded-md p-4 border border-gray-200">
            {summary}
          </div>
        )}
      </Section>

      {/* Conditions */}
      <Section title="Conditions" count={patient.conditions.length}>
        {patient.conditions.length === 0 ? (
          <p className="text-sm text-gray-400">None recorded</p>
        ) : (
          <div className="space-y-2">
            {patient.conditions.map((c) => (
              <div key={c.id} className="flex items-start justify-between text-sm">
                <span className="text-gray-800">{c.display || c.code}</span>
                <div className="flex gap-2 items-center ml-4 flex-shrink-0">
                  {c.onset && <span className="text-gray-400 text-xs">{c.onset.slice(0, 10)}</span>}
                  <Tag color={c.status === 'active' ? 'green' : 'gray'}>{c.status}</Tag>
                </div>
              </div>
            ))}
          </div>
        )}
      </Section>

      {/* Medications */}
      <Section title="Medications" count={patient.medications.length}>
        {patient.medications.length === 0 ? (
          <p className="text-sm text-gray-400">None recorded</p>
        ) : (
          <div className="space-y-2">
            {patient.medications.map((m) => (
              <div key={m.id} className="text-sm">
                <div className="flex items-center justify-between">
                  <span className="text-gray-800 font-medium">{m.display || m.code}</span>
                  <Tag color={m.status === 'active' ? 'blue' : 'gray'}>{m.status}</Tag>
                </div>
                {m.dosage && <p className="text-gray-400 text-xs mt-0.5">{m.dosage}</p>}
              </div>
            ))}
          </div>
        )}
      </Section>

      {/* Observations */}
      <Section title="Observations" count={patient.observations.length}>
        {patient.observations.length === 0 ? (
          <p className="text-sm text-gray-400">None recorded</p>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            {patient.observations.map((o) => (
              <div key={o.id} className="bg-gray-50 rounded-md p-3 border border-gray-100 text-sm">
                <p className="text-gray-500 text-xs">{o.display}</p>
                <p className="font-semibold text-gray-800 mt-0.5">
                  {Array.isArray(o.value)
                    ? o.value.map((c) => `${c.display}: ${c.value} ${c.unit || ''}`).join(' / ')
                    : `${o.value ?? '—'} ${o.unit || ''}`}
                </p>
                {o.effective && (
                  <p className="text-gray-400 text-xs mt-1">{o.effective.slice(0, 10)}</p>
                )}
              </div>
            ))}
          </div>
        )}
      </Section>

      {/* Encounters */}
      <Section title="Encounters" count={patient.encounters.length}>
        {patient.encounters.length === 0 ? (
          <p className="text-sm text-gray-400">None recorded</p>
        ) : (
          <div className="space-y-2">
            {patient.encounters.map((e) => (
              <div key={e.id} className="flex items-start justify-between text-sm">
                <div>
                  <span className="text-gray-800">{e.type || e.class || 'Encounter'}</span>
                  {e.reason && <p className="text-gray-400 text-xs">{e.reason}</p>}
                </div>
                <div className="flex gap-2 items-center ml-4 flex-shrink-0">
                  {e.start && <span className="text-gray-400 text-xs">{e.start.slice(0, 10)}</span>}
                  <Tag color="amber">{e.status}</Tag>
                </div>
              </div>
            ))}
          </div>
        )}
      </Section>
    </div>
  )
}
