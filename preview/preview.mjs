import { spawn } from 'node:child_process'
import { homedir } from 'node:os'
import { fileURLToPath } from 'node:url'
import { python, workerEnv } from '../platform.mjs'
export function open(args) {
  return new Promise((resolve, reject) => {
    const p = spawn(python, ['-X', 'utf8', '-B', fileURLToPath(new URL('viewer.py', import.meta.url))], {
      detached: true,
      stdio: ['pipe', 'pipe', 'ignore'],
      cwd: homedir(),
      env: workerEnv(),
      windowsHide: true,
    })
    const timer = setTimeout(() => {
      p.kill()
      reject(Error('미리보기 시작 시간 초과'))
    }, 10000)
    p.on('error', reject)
    p.stdin.on('error', () => {})
    p.stdin.end(JSON.stringify(args))
    p.stdout.setEncoding('utf8')
    let line = ''
    p.stdout.on('data', (chunk) => {
      line += chunk
      if (!line.includes('\n')) return
      clearTimeout(timer)
      p.stdout.destroy()
      p.unref()
      try {
        const data = JSON.parse(line)
        if (data.error) reject(Error(data.error))
        else resolve(data)
      } catch (e) {
        reject(e)
      }
    })
    p.on('exit', () => {
      clearTimeout(timer)
      reject(Error('미리보기를 시작할 수 없습니다.'))
    })
  })
}
