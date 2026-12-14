import { existsSync } from 'node:fs'
import { homedir } from 'node:os'
import { join, resolve, win32 } from 'node:path'
import { fileURLToPath } from 'node:url'
export const windows = process.platform === 'win32'
export const root = fileURLToPath(new URL('.', import.meta.url))
export const python = join(
  root,
  'runtime',
  'python',
  windows
    ? existsSync(join(root, 'runtime', 'python', 'python.exe'))
      ? 'python.exe'
      : 'Scripts/python.exe'
    : 'bin/python3',
)
export const isLocalPath = (p, win = windows) =>
  typeof p === 'string' &&
  !p.includes('\0') &&
  (win ? /^[a-z]:[\\/]/i.test(p) && !/[<>:"|?*]/.test(p.slice(2)) : p.startsWith('/'))
export const pathKey = (p, win = windows) => (win ? win32.normalize(p).toLowerCase() : resolve(p))
export function workerEnv() {
  const env = {
    HOME: homedir(),
    PYTHONUTF8: '1',
    PYTHONNOUSERSITE: '1',
    PYTHONDONTWRITEBYTECODE: '1',
    LANG: 'en_US.UTF-8',
    PATH: '/usr/bin:/bin',
  }
  if (windows) {
    for (const key of [
      'SYSTEMROOT',
      'WINDIR',
      'SYSTEMDRIVE',
      'USERPROFILE',
      'HOMEDRIVE',
      'HOMEPATH',
      'TEMP',
      'TMP',
      'APPDATA',
      'LOCALAPPDATA',
      'PROGRAMDATA',
      'COMSPEC',
      'PROGRAMFILES',
      'PROGRAMFILES(X86)',
      'COMMONPROGRAMFILES',
      'USERNAME',
      'NUMBER_OF_PROCESSORS',
      'PROCESSOR_ARCHITECTURE',
    ]) {
      if (process.env[key]) env[key] = process.env[key]
    }
    const system = env.SYSTEMROOT || 'C:\\Windows'
    env.PATH = [
      join(root, 'runtime', 'bin'),
      join(root, 'runtime', 'python'),
      join(system, 'System32'),
      system,
    ].join(';')
  }
  return env
}
