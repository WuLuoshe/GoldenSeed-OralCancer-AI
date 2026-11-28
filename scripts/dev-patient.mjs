import { spawn } from 'node:child_process'
import { fileURLToPath } from 'node:url'

const root = fileURLToPath(new URL('../', import.meta.url))
const services = [
  spawn(process.execPath, ['backend/patient/server.mjs'], {
    cwd: root,
    stdio: 'inherit'
  }),
  spawn(
    process.execPath,
    [
      fileURLToPath(
        new URL('../frontend/node_modules/vite/bin/vite.js', import.meta.url)
      ),
      '--host',
      '127.0.0.1',
      '--port',
      '5173',
      '--strictPort'
    ],
    {
      cwd: fileURLToPath(new URL('../frontend/', import.meta.url)),
      stdio: 'inherit'
    }
  )
]
// Launch Vite directly so Windows shutdown owns both Node children.
let stopping = false
function stop(code = 0) {
  if (stopping) return
  stopping = true
  for (const service of services) service.kill()
  process.exitCode = code
}
for (const service of services) {
  service.on('error', (error) => {
    console.error(error.message)
    stop(1)
  })
  service.on('exit', (code) => {
    if (!stopping) stop(code || 0)
  })
}
process.on('SIGINT', () => stop())
process.on('SIGTERM', () => stop())
