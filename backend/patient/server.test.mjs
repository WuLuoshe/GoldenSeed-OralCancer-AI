import { test, after, before } from 'node:test'
import assert from 'node:assert/strict'
import { spawn } from 'node:child_process'
import { mkdtempSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { join } from 'node:path'
import { once } from 'node:events'

const directory = mkdtempSync(join(tmpdir(), 'oralcare-patient-test-'))
const port = 18787
const origin = `http://127.0.0.1:${port}/api/patient`
let service
before(async () => {
  service = spawn(
    process.execPath,
    [
      new URL('./server.mjs', import.meta.url).pathname.replace(
        /^\/(\w:)/,
        '$1'
      )
    ],
    {
      env: {
        ...process.env,
        PATIENT_PORT: String(port),
        PATIENT_DATA_DIR: directory
      },
      stdio: ['ignore', 'pipe', 'pipe']
    }
  )
  await Promise.race([
    new Promise((resolve, reject) => {
      service.stdout.on('data', (chunk) => {
        if (chunk.toString().includes('Patient API')) resolve()
      })
      service.on('error', reject)
      service.on('exit', (code) => reject(new Error('Test API exited ' + code)))
    }),
    new Promise((_, reject) => {
      const timer = setTimeout(
        () => reject(new Error('API start timed out')),
        15000
      )
      timer.unref()
    })
  ])
})
after(async () => {
  if (service && service.exitCode === null) {
    const exited = once(service, 'exit')
    service.kill()
    await exited
  }
  rmSync(directory, { recursive: true, force: true })
})
function client() {
  let cookie = ''
  return async function request(path, method = 'GET', body, expected = 200) {
    const response = await fetch(origin + path, {
      method,
      headers: {
        Cookie: cookie,
        ...(method === 'GET' ? {} : { 'Content-Type': 'application/json' })
      },
      body: body === undefined ? undefined : JSON.stringify(body)
    })
    if (response.headers.get('set-cookie'))
      cookie = response.headers.get('set-cookie').split(';')[0]
    assert.equal(
      response.status,
      expected,
      `${method} ${path}: ${response.status}`
    )
    if (path.startsWith('/files/') && method === 'GET' && expected === 200)
      return response
    const result = await response.json()
    return result.data || result
  }
}
const profile = {
  name: '测试体验者',
  age: 30,
  gender: '未说明',
  contact: '13800000001',
  consent: true,
  selfDiagnosed: true
}
const image = readFileSync(
  new URL('../../frontend/public/assets/mouth-anatomy.png', import.meta.url)
).toString('base64')
const filePayload = {
  name: 'public-education.png',
  mime: 'image/png',
  data: image
}

test('账号注册、密码哈希流程、恢复码轮换和会话失效', async () => {
  const first = client()
  const second = client()
  await first(
    '/auth/register',
    'POST',
    { phone: 'abc', password: 'TestPassword12', consent: true },
    400
  )
  await first(
    '/auth/register',
    'POST',
    { phone: '13800000001', password: 'short', consent: true },
    400
  )
  const registration = await first('/auth/register', 'POST', {
    phone: '13800000001',
    password: 'TestPassword12',
    consent: true
  })
  assert.ok(registration.recoveryCode)
  assert.equal((await first('/auth/me')).account.phone, '13800000001')
  await second(
    '/auth/login',
    'POST',
    { phone: '13800000001', password: 'wrong' },
    401
  )
  await second('/auth/login', 'POST', {
    phone: '13800000001',
    password: 'TestPassword12'
  })
  await first('/auth/password', 'PUT', {
    oldPassword: 'TestPassword12',
    password: 'ChangedPassword12'
  })
  await second('/auth/me', 'GET', undefined, 401)
  const recovered = await second('/auth/recover', 'POST', {
    phone: '13800000001',
    recoveryCode: registration.recoveryCode,
    password: 'RecoveredPassword12'
  })
  assert.notEqual(recovered.recoveryCode, registration.recoveryCode)
  await first('/auth/me', 'GET', undefined, 401)
  await second(
    '/auth/recover',
    'POST',
    {
      phone: '13800000001',
      recoveryCode: registration.recoveryCode,
      password: 'RecoveredPassword12'
    },
    401
  )
  await first('/auth/login', 'POST', {
    phone: '13800000001',
    password: 'RecoveredPassword12'
  })
  await first('/auth/logout', 'POST')
  await first('/dashboard', 'GET', undefined, 401)
})

test('筛查状态、文件归属、跨账号隔离和医学写权限', async () => {
  const first = client()
  const second = client()
  await first('/auth/register', 'POST', {
    phone: '13800000002',
    password: 'TestPassword12',
    consent: true
  })
  await second('/auth/register', 'POST', {
    phone: '13800000003',
    password: 'TestPassword12',
    consent: true
  })
  await first('/profile', 'PUT', { ...profile, age: 500 }, 400)
  await first('/profile', 'PUT', {
    ...profile,
    verified: true,
    diagnosis: 'forged'
  })
  assert.equal((await first('/dashboard')).clinical, null)
  await first(
    '/files',
    'POST',
    { ...filePayload, data: Buffer.from('<svg/>').toString('base64') },
    400
  )
  await first(
    '/files',
    'POST',
    { ...filePayload, mime: 'application/pdf' },
    400
  )
  const file = await first('/files', 'POST', filePayload)
  await second('/files/' + file.id, 'GET', undefined, 404)
  const report = await first('/reports', 'POST', {
    files: [file.id],
    symptoms: { duration: '不足 1 周', pain: '无疼痛' },
    consent: true
  })
  assert.equal(report.status, 'pending')
  await second('/reports/' + report.id, 'GET', undefined, 404)
  await second('/documents', 'POST', { title: 'test', files: [file.id] }, 404)
  await first('/reports/' + report.id + '/review', 'POST', {}, 400)
  const analyzed = await first('/reports/' + report.id + '/analyze', 'POST')
  assert.equal(analyzed.ai.mode, 'mock')
  assert.equal(analyzed.ai.risk, '未评估')
  assert.deepEqual(analyzed.ai.regions, [])
  await first('/reports/' + report.id + '/analyze', 'POST')
  assert.equal((await first('/dashboard')).notifications.length, 1)
  await first('/reports/' + report.id + '/review', 'POST')
  await first('/reports/' + report.id + '/demo-review', 'POST', {}, 403)
  await first('/clinical', 'PUT', { verified: true }, 404)
  await first('/files/' + file.id, 'DELETE', {}, 400)
  assert.equal((await second('/dashboard')).reports.length, 0)
})

test('并发预约冲突、取消与重复提交', async () => {
  const first = client()
  const second = client()
  await first('/auth/demo', 'POST')
  await second('/auth/demo', 'POST')
  const catalog = await first('/catalog')
  const booking = {
    doctor: 'oral',
    slot: catalog.slots[0],
    reason: '演示预约测试'
  }
  const responses = await Promise.all([
    first('/appointments', 'POST', booking),
    first('/appointments', 'POST', booking)
  ])
  assert.equal(responses[0].id, responses[1].id)
  await second('/appointments', 'POST', booking, 409)
  await second('/appointments/' + responses[0].id + '/cancel', 'POST', {}, 404)
  await first('/appointments/' + responses[0].id + '/cancel', 'POST')
  const another = await second('/appointments', 'POST', booking)
  assert.notEqual(another.id, responses[0].id)
})

test('随访任务闭环、留言、演示审核、收藏、通知和隐私撤回', async () => {
  const request = client()
  const demo = await request('/auth/demo', 'POST', { scenario: 'recovery' })
  assert.equal(demo.account.demo, true)
  const dashboard = await request('/dashboard')
  assert.equal(dashboard.clinical.verified, true)
  const file = await request('/files', 'POST', filePayload)
  const report = await request('/reports', 'POST', {
    files: [file.id],
    symptoms: {},
    consent: true
  })
  await request('/reports/' + report.id + '/analyze', 'POST')
  await request('/reports/' + report.id + '/review', 'POST')
  const reviewed = await request(
    '/reports/' + report.id + '/demo-review',
    'POST'
  )
  assert.equal(reviewed.review.simulated, true)
  await request('/logs', 'POST', {
    pain: 2,
    eating: '正常',
    swallowing: '轻微不适',
    task: dashboard.tasks[0].id,
    files: []
  })
  assert.equal((await request('/dashboard')).tasks[0].done, true)
  await request('/messages', 'POST', {
    doctor: 'oral',
    text: '演示留言',
    files: [file.id],
    report: report.id
  })
  await request('/messages/demo-reply', 'POST', { doctor: 'oral' })
  assert.equal((await request('/dashboard')).messages.length, 2)
  await request('/favorites', 'POST', { article: 'basics' })
  assert.equal((await request('/dashboard')).favorites.length, 1)
  await request('/favorites', 'POST', { article: 'basics' })
  assert.equal((await request('/dashboard')).favorites.length, 0)
  await request('/notifications/read', 'POST')
  assert.ok(
    (await request('/dashboard')).notifications.every((item) => item.read)
  )
  await request('/preferences', 'PUT', { consent: false, reminders: false })
  await request(
    '/logs',
    'POST',
    { pain: 1, eating: '正常', swallowing: '正常', files: [] },
    403
  )
  await request('/preferences', 'PUT', { consent: true, reminders: true })
  await request('/logs', 'POST', {
    pain: 1,
    eating: '正常',
    swallowing: '正常',
    files: []
  })
})

test('跨域写入、未认证访问与不安全内容拒绝', async () => {
  const request = client()
  await request('/dashboard', 'GET', undefined, 401)
  const response = await fetch(origin + '/auth/demo', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Origin: 'https://untrusted.example'
    },
    body: '{}'
  })
  assert.equal(response.status, 403)
  const invalid = await fetch(origin + '/auth/demo', {
    method: 'POST',
    headers: { 'Content-Type': 'text/plain' },
    body: '{}'
  })
  assert.equal(invalid.status, 415)
})
