import { useEffect, useState } from "react"
import { createRoot } from "react-dom/client"
import "./style.css"

type Status = "loading" | "online" | "offline"

function App() {
  const [status, setStatus] = useState<Status>("loading")
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    async function checkHealth() {
      try {
        const response = await fetch("/api/health", {
          signal: AbortSignal.any([controller.signal, AbortSignal.timeout(5000)]),
          cache: "no-store",
        })
        const healthy = response.ok && (await response.json()).status === "ok"
        if (!controller.signal.aborted) setStatus(healthy ? "online" : "offline")
      } catch {
        if (!controller.signal.aborted) setStatus("offline")
      }
    }
    void checkHealth()
    return () => controller.abort()
  }, [attempt])

  const labels = { loading: "Verificando…", online: "Disponível", offline: "Indisponível" }
  return (
    <>
      <header>Pokédex <span>TCG</span></header>
      <section aria-labelledby="title">
        <h1 id="title">Estado do sistema</h1>
        <div className="service">
          <h2>API da coleção</h2>
          <output className={status}>{labels[status]}</output>
        </div>
        <button disabled={status === "loading"} onClick={() => {
          setStatus("loading")
          setAttempt(value => value + 1)
        }}>Verificar novamente</button>
      </section>
    </>
  )
}

createRoot(document.getElementById("root")!).render(<App />)
