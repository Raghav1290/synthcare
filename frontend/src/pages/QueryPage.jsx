import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import LoadingSpinner from '../components/LoadingSpinner'
import ErrorMessage from '../components/ErrorMessage'

const EXAMPLES = [
  'which patients have diabetes?',
  'show patients on more than 1 medication',
  'patients with HbA1c above 7.5',
  'which female patients have hypertension?',
]

export default function QueryPage() {
  const [question, setQuestion] = useState('')
  const [result, setResult] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState(null)

  async function handleSubmit(e) {
    e.preventDefault()
    if (!question.trim()) return
    setLoading(true)
    setError(null)
    setResult(null)
    try {
      const data = await api.query(question.trim())
      setResult(data)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  function applyExample(q) {
    setQuestion(q)
    setResult(null)
    setError(null)
  }

  return (
    <div className="max-w-2xl mx-auto">
      <h1 className="text-2xl font-bold text-gray-800 mb-1">Natural Language Query</h1>
      <p className="text-sm text-gray-500 mb-5">
        Ask a clinical question in plain English. The LLM translates it to a structured filter,
        which is executed deterministically over the patient dataset.
      </p>

      {/* Example chips */}
      <div className="flex flex-wrap gap-2 mb-4">
        {EXAMPLES.map((ex) => (
          <button
            key={ex}
            type="button"
            onClick={() => applyExample(ex)}
            className="text-xs bg-blue-50 text-blue-700 border border-blue-200 px-3 py-1 rounded-full hover:bg-blue-100 transition-colors"
          >
            {ex}
          </button>
        ))}
      </div>

      {/* Query input */}
      <form onSubmit={handleSubmit} className="flex gap-2 mb-6">
        <input
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. which patients have uncontrolled diabetes?"
          className="flex-1 border border-gray-300 rounded-md px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500"
        />
        <button
          type="submit"
          disabled={loading || !question.trim()}
          className="bg-blue-600 text-white px-5 py-2 rounded-md text-sm hover:bg-blue-700 disabled:opacity-50 transition-colors"
        >
          {loading ? 'Running…' : 'Ask'}
        </button>
      </form>

      {loading && <LoadingSpinner message="Translating question and querying patients (may take 1–2 min)…" />}
      {error && <ErrorMessage message={error} />}

      {result && (
        <div className="space-y-4">
          {/* Natural language answer */}
          <div className="bg-blue-50 border border-blue-200 rounded-lg p-4">
            <h2 className="text-sm font-semibold text-blue-700 mb-2">Answer</h2>
            <p className="text-sm text-gray-800 leading-relaxed">{result.answer}</p>
          </div>

          {/* Matching patients */}
          <div className="bg-white rounded-lg border border-gray-200 shadow-sm p-4">
            <h2 className="text-sm font-semibold text-gray-500 uppercase tracking-wider mb-3">
              Matched Patients ({result.matching_patients.length} / {result.total_patients_searched})
            </h2>
            {result.matching_patients.length === 0 ? (
              <p className="text-sm text-gray-400">No patients matched this query.</p>
            ) : (
              <ul className="divide-y divide-gray-100">
                {result.matching_patients.map((p) => (
                  <li key={p.id} className="py-2 flex items-center justify-between text-sm">
                    <div>
                      <span className="font-medium text-gray-800">{p.name}</span>
                      <span className="text-gray-400 ml-2 text-xs">DOB {p.dob}</span>
                    </div>
                    <Link
                      to={`/patients/${p.id}`}
                      className="text-blue-600 hover:text-blue-800 text-xs font-medium"
                    >
                      View &rarr;
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </div>

          {/* Filter spec (debug/transparency panel) */}
          <details className="text-xs text-gray-400">
            <summary className="cursor-pointer hover:text-gray-600 select-none">
              View generated filter spec (for transparency)
            </summary>
            <pre className="mt-2 bg-gray-50 rounded-md p-3 text-gray-600 overflow-auto border border-gray-100">
              {JSON.stringify(result.filter_spec, null, 2)}
            </pre>
          </details>
        </div>
      )}
    </div>
  )
}
