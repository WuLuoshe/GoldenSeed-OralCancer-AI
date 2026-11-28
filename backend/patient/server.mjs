import http from 'node:http'
import { DatabaseSync } from 'node:sqlite'
import { mkdirSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import {
  randomBytes,
  randomUUID,
  scryptSync,
  timingSafeEqual,
  createHash
} from 'node:crypto'
import { doctors, slots, articles } from './catalog.mjs'
import { analyzeScreening } from './ai.mjs'
import { imageSize } from './files.mjs'

const directory =
  process.env.PATIENT_DATA_DIR ||
  fileURLToPath(new URL('../patient_data/', import.meta.url))
mkdirSync(directory, { recursive: true })
const db = new DatabaseSync(`${directory}/patient.sqlite`)
db.exec(`PRAGMA foreign_keys=ON; PRAGMA journal_mode=WAL; PRAGMA busy_timeout=5000;
CREATE TABLE IF NOT EXISTS accounts(id TEXT PRIMARY KEY, phone TEXT UNIQUE, password TEXT, recovery TEXT, demo INTEGER NOT NULL DEFAULT 0, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, kind TEXT NOT NULL, value TEXT NOT NULL, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS records_owner ON records(patient_id,kind);
CREATE UNIQUE INDEX IF NOT EXISTS profile_owner ON records(patient_id) WHERE kind='profile';
CREATE TABLE IF NOT EXISTS files(id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, name TEXT NOT NULL, mime TEXT NOT NULL, body BLOB NOT NULL, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS bookings(id TEXT PRIMARY KEY, patient_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE, doctor TEXT NOT NULL, slot TEXT NOT NULL, status TEXT NOT NULL, reason TEXT NOT NULL, created TEXT NOT NULL);
CREATE UNIQUE INDEX IF NOT EXISTS booking_slot ON bookings(doctor,slot) WHERE status='booked';
CREATE TABLE IF NOT EXISTS audit(id TEXT PRIMARY KEY, patient_id TEXT NOT NULL, action TEXT NOT NULL, created TEXT NOT NULL);`)
const now = () => new Date().toISOString()
const digest = (value) => createHash('sha256').update(value).digest('hex')
const passwordHash = (password) => {
  const salt = randomBytes(16).toString('hex')
  return `${salt}:${scryptSync(password, salt, 64).toString('hex')}`
}
const passwordMatches = (password, stored) => {
  const [salt, hash] = stored.split(':')
  return timingSafeEqual(
    Buffer.from(hash, 'hex'),
    scryptSync(password, salt, 64)
  )
}
const fail = (message, status = 400) => {
  throw Object.assign(new Error(message), { status })
}
const text = (value, max = 2000) =>
  typeof value === 'string' ? value.trim().slice(0, max) : ''
function required(value, label, max = 2000) {
  const result = text(value, max)
  if (!result) fail(`请填写${label}`)
  return result
}
function list(owner, kind) {
  return db
    .prepare(
      'SELECT * FROM records WHERE patient_id=? AND kind=? ORDER BY created DESC, rowid DESC'
    )
    .all(owner, kind)
    .map((row) => ({
      ...JSON.parse(row.value),
      id: row.id,
      created: row.created
    }))
}
function getRecord(owner, kind, id) {
  return (
    list(owner, kind).find((record) => record.id === id) ||
    fail('记录不存在或无权访问', 404)
  )
}
function save(owner, kind, value, id = randomUUID()) {
  db.prepare(
    'INSERT INTO records(id,patient_id,kind,value,created) VALUES(?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET value=excluded.value WHERE records.patient_id=excluded.patient_id AND records.kind=excluded.kind'
  ).run(id, owner, kind, JSON.stringify(value), now())
  return getRecord(owner, kind, id)
}
function audit(owner, action) {
  db.prepare('INSERT INTO audit VALUES(?,?,?,?)').run(
    randomUUID(),
    owner,
    action,
    now()
  )
}
function notify(owner, title, target) {
  return save(owner, 'notification', { title, target, read: false })
}
function ownedFile(owner, id) {
  return (
    db
      .prepare('SELECT * FROM files WHERE patient_id=? AND id=?')
      .get(owner, id) || fail('附件不存在或无权访问', 404)
  )
}
function attachments(owner, values) {
  if (!Array.isArray(values) || values.length > 5) fail('最多关联五份附件')
  return values.map((id) => {
    const file = ownedFile(owner, id)
    return { id: file.id, name: file.name, mime: file.mime }
  })
}
function createSession(response, patientId) {
  const token = randomBytes(32).toString('hex')
  db.prepare('INSERT INTO sessions VALUES(?,?,?)').run(
    digest(token),
    patientId,
    Date.now() + 86400000
  )
  response.setHeader(
    'Set-Cookie',
    `oralcare_patient=${token}; HttpOnly; SameSite=Strict; Path=/api/patient; Max-Age=86400`
  )
}
function accountFrom(request) {
  const token = /(?:^|; )oralcare_patient=([a-f0-9]{64})(?:;|$)/.exec(
    request.headers.cookie || ''
  )?.[1]
  return token
    ? db
        .prepare(
          'SELECT accounts.* FROM sessions JOIN accounts ON accounts.id=sessions.patient_id WHERE sessions.token=? AND expires>?'
        )
        .get(digest(token), Date.now())
    : undefined
}
function publicAccount(account) {
  return { id: account.id, phone: account.phone, demo: !!account.demo }
}
async function body(request) {
  const chunks = []
  let size = 0
  for await (const chunk of request) {
    size += chunk.length
    if (size > 8 * 1024 * 1024) fail('请求过大，附件最大 5 MB', 413)
    chunks.push(chunk)
  }
  try {
    return JSON.parse(Buffer.concat(chunks).toString() || '{}')
  } catch {
    fail('请求内容格式错误')
  }
}
function transaction(action) {
  db.exec('BEGIN IMMEDIATE')
  try {
    const result = action()
    db.exec('COMMIT')
    return result
  } catch (error) {
    db.exec('ROLLBACK')
    throw error
  }
}
function validatePassword(value) {
  if (
    typeof value !== 'string' ||
    value.length < 10 ||
    value.length > 128 ||
    !/[A-Za-z]/.test(value) ||
    !/\d/.test(value)
  )
    fail('密码需为 10–128 位，包含字母和数字')
}
const attempts = new Map()
function throttle(key) {
  const current = attempts.get(key)
  if (current && current.until > Date.now() && current.count >= 10)
    fail('尝试次数过多，请 10 分钟后重试', 429)
  attempts.set(key, {
    count: current?.until > Date.now() ? current.count + 1 : 1,
    until: current?.until > Date.now() ? current.until : Date.now() + 600000
  })
  if (attempts.size > 2000)
    for (const [id, value] of attempts)
      if (value.until < Date.now()) attempts.delete(id)
}

async function route(request, response) {
  if (!/^(127\.0\.0\.1|localhost)(:\d+)?$/.test(request.headers.host || ''))
    fail('请求主机不受信任', 403)
  const url = new URL(request.url, 'http://localhost')
  const path = url.pathname.replace(/^\/api\/patient/, '')
  const method = request.method
  if (!request.url.startsWith('/api/patient/')) fail('接口不存在', 404)
  if (!['GET', 'POST', 'PUT', 'DELETE'].includes(method))
    fail('不支持的请求方法', 405)
  if (method !== 'GET') {
    const origin = request.headers.origin
    if (
      origin &&
      !/^http:\/\/(127\.0\.0\.1|localhost):(5173|4173|8787)$/.test(origin)
    )
      fail('请求来源不受信任', 403)
    if (!request.headers['content-type']?.startsWith('application/json'))
      fail('需要 JSON 请求', 415)
  }
  const data = method === 'GET' ? {} : await body(request)
  if (path === '/health')
    return {
      ok: true,
      ai: 'mock',
      appointments: 'mock',
      messaging: 'local',
      database: 'sqlite'
    }
  if (path === '/auth/register' && method === 'POST') {
    throttle(`register:${request.socket.remoteAddress}`)
    const phone = required(data.phone, '手机号', 20)
    if (!/^1[3-9]\d{9}$/.test(phone)) fail('请输入有效的 11 位手机号')
    validatePassword(data.password)
    if (data.consent !== true) fail('请阅读并同意协议及隐私政策')
    if (db.prepare('SELECT id FROM accounts WHERE phone=?').get(phone))
      fail('此手机号已注册', 409)
    const id = randomUUID()
    const recoveryCode = randomBytes(18).toString('hex')
    db.prepare('INSERT INTO accounts VALUES(?,?,?,?,0,?)').run(
      id,
      phone,
      passwordHash(data.password),
      digest(recoveryCode),
      now()
    )
    createSession(response, id)
    audit(id, 'register')
    return {
      account: publicAccount(
        db.prepare('SELECT * FROM accounts WHERE id=?').get(id)
      ),
      recoveryCode
    }
  }
  if (path === '/auth/login' && method === 'POST') {
    throttle(`login:${request.socket.remoteAddress}:${text(data.phone, 20)}`)
    const account = db
      .prepare('SELECT * FROM accounts WHERE phone=? AND demo=0')
      .get(text(data.phone, 20))
    if (
      !account ||
      typeof data.password !== 'string' ||
      data.password.length > 128 ||
      !passwordMatches(data.password, account.password)
    )
      fail('手机号或密码错误', 401)
    createSession(response, account.id)
    audit(account.id, 'login')
    return { account: publicAccount(account) }
  }
  if (path === '/auth/recover' && method === 'POST') {
    throttle(`recover:${request.socket.remoteAddress}`)
    const account = db
      .prepare('SELECT * FROM accounts WHERE phone=? AND demo=0')
      .get(text(data.phone, 20))
    if (!account || digest(text(data.recoveryCode, 100)) !== account.recovery)
      fail('手机号或恢复码错误', 401)
    validatePassword(data.password)
    const recoveryCode = randomBytes(18).toString('hex')
    transaction(() => {
      db.prepare('UPDATE accounts SET password=?,recovery=? WHERE id=?').run(
        passwordHash(data.password),
        digest(recoveryCode),
        account.id
      )
      db.prepare('DELETE FROM sessions WHERE patient_id=?').run(account.id)
    })
    audit(account.id, 'password-recovery')
    return { recoveryCode }
  }
  if (path === '/auth/demo' && method === 'POST') {
    const existing = accountFrom(request)
    if (existing?.demo) return { account: publicAccount(existing) }
    throttle(`demo:${request.socket.remoteAddress}`)
    const id = randomUUID()
    db.prepare('INSERT INTO accounts VALUES(?,NULL,NULL,NULL,1,?)').run(
      id,
      now()
    )
    const diagnosed = data.scenario === 'recovery'
    save(id, 'profile', {
      name: '演示体验者',
      age: 36,
      gender: '未说明',
      contact: '',
      oralHistory: '',
      symptoms: '',
      smoking: '无',
      drinking: '无',
      betel: '无',
      history: '',
      selfDiagnosed: diagnosed,
      diagnosisDate: '',
      hospital: '',
      consent: true
    })
    if (diagnosed) {
      save(id, 'clinical', {
        verified: true,
        label: '虚构康复档案',
        doctor: '周医生（虚构）',
        diagnosis: '口腔癌治疗后随访 · 完全虚构的流程样例',
        plan: '演示计划，具体治疗安排由主管医生制定。',
        progress: 100,
        events: [
          { date: '2026-10-01', title: '虚构确诊记录' },
          { date: '2026-10-15', title: '虚构手术记录' },
          { date: '2026-11-01', title: '进入随访（演示）' }
        ]
      })
      save(id, 'task', {
        title: '康复情况问卷（演示）',
        due: slots()[0],
        doctor: '周医生（虚构）',
        done: false
      })
    }
    notify(id, '欢迎体验患者端，当前为独立的虚构演示账号', '/patient/workspace')
    createSession(response, id)
    return { account: { id, phone: null, demo: true } }
  }
  const account = accountFrom(request)
  if (!account) fail('请先登录患者账号', 401)
  const owner = account.id
  if (path === '/auth/me' && method === 'GET')
    return { account: publicAccount(account) }
  if (path === '/auth/logout' && method === 'POST') {
    const token = /oralcare_patient=([a-f0-9]{64})/.exec(
      request.headers.cookie || ''
    )?.[1]
    if (token)
      db.prepare('DELETE FROM sessions WHERE token=?').run(digest(token))
    response.setHeader(
      'Set-Cookie',
      'oralcare_patient=; HttpOnly; SameSite=Strict; Path=/api/patient; Max-Age=0'
    )
    return { ok: true }
  }
  if (path === '/auth/password' && method === 'PUT') {
    if (account.demo) fail('演示账号无需修改密码')
    throttle(`password:${owner}`)
    if (
      typeof data.oldPassword !== 'string' ||
      data.oldPassword.length > 128 ||
      !passwordMatches(data.oldPassword, account.password)
    )
      fail('原密码错误')
    validatePassword(data.password)
    transaction(() => {
      db.prepare('UPDATE accounts SET password=? WHERE id=?').run(
        passwordHash(data.password),
        owner
      )
      db.prepare('DELETE FROM sessions WHERE patient_id=?').run(owner)
    })
    createSession(response, owner)
    audit(owner, 'password-change')
    return { ok: true }
  }
  const consent = list(owner, 'preferences')[0]?.consent
  if (
    consent === false &&
    method !== 'GET' &&
    !['/preferences', '/notifications/read'].includes(path)
  )
    fail('健康资料授权已关闭，请在个人中心重新授权后继续', 403)
  if (path === '/catalog' && method === 'GET')
    return { doctors, slots: slots(), articles }
  if (path === '/dashboard' && method === 'GET')
    return {
      profile: list(owner, 'profile')[0] || null,
      clinical: list(owner, 'clinical')[0] || null,
      reports: list(owner, 'report'),
      appointments: db
        .prepare('SELECT * FROM bookings WHERE patient_id=? ORDER BY slot DESC')
        .all(owner),
      tasks: list(owner, 'task'),
      logs: list(owner, 'log'),
      messages: list(owner, 'message'),
      documents: list(owner, 'document'),
      notifications: list(owner, 'notification'),
      favorites: list(owner, 'favorite'),
      preferences: list(owner, 'preferences')[0] || { reminders: true }
    }
  if (path === '/profile' && method === 'PUT') {
    const profile = {
      name: required(data.name, '姓名', 50),
      age: Number(data.age),
      gender: text(data.gender, 20),
      contact: text(data.contact, 20),
      oralHistory: text(data.oralHistory),
      symptoms: text(data.symptoms),
      smoking: text(data.smoking, 100),
      drinking: text(data.drinking, 100),
      betel: text(data.betel, 100),
      history: text(data.history),
      selfDiagnosed: data.selfDiagnosed === true,
      diagnosisDate: text(data.diagnosisDate, 10),
      hospital: text(data.hospital, 100),
      consent: data.consent === true
    }
    if (!Number.isInteger(profile.age) || profile.age < 1 || profile.age > 120)
      fail('年龄应在 1–120 岁之间')
    if (profile.contact && !/^1[3-9]\d{9}$/.test(profile.contact))
      fail('联系方式应为有效手机号')
    if (!profile.consent) fail('保存健康资料需要隐私授权')
    if (
      profile.diagnosisDate &&
      (!/^\d{4}-\d{2}-\d{2}$/.test(profile.diagnosisDate) ||
        new Date(profile.diagnosisDate) > new Date())
    )
      fail('确诊日期格式错误或晚于今天')
    audit(owner, 'profile-update')
    return save(owner, 'profile', profile, list(owner, 'profile')[0]?.id)
  }
  if (path === '/files' && method === 'POST') {
    const encoded = required(data.data, '附件内容', 7500000)
    if (!/^[A-Za-z0-9+/]+={0,2}$/.test(encoded)) fail('文件内容无效')
    const bytes = Buffer.from(encoded, 'base64')
    if (!bytes.length || bytes.length > 5 * 1024 * 1024) fail('附件需小于 5 MB')
    const mime = bytes.subarray(0, 3).equals(Buffer.from([255, 216, 255]))
      ? 'image/jpeg'
      : bytes
            .subarray(0, 8)
            .equals(Buffer.from([137, 80, 78, 71, 13, 10, 26, 10]))
        ? 'image/png'
        : bytes.subarray(0, 4).toString() === 'RIFF' &&
            bytes.subarray(8, 12).toString() === 'WEBP'
          ? 'image/webp'
          : bytes.subarray(0, 5).toString() === '%PDF-'
            ? 'application/pdf'
            : null
    if (!mime || mime !== data.mime)
      fail('仅支持内容匹配的 JPEG、PNG、WebP 图片或 PDF 文件')
    if (mime.startsWith('image/')) {
      const dimensions = imageSize(bytes, mime)
      if (
        !dimensions ||
        Math.min(...dimensions) < 320 ||
        dimensions[0] * dimensions[1] > 40000000
      )
        fail('图片尺寸无效，短边至少 320 像素且总像素不超过 4000 万')
    }
    const used = db
      .prepare(
        'SELECT COALESCE(SUM(length(body)),0) AS size FROM files WHERE patient_id=?'
      )
      .get(owner).size
    if (used + bytes.length > 50 * 1024 * 1024)
      fail('当前账号附件总容量已达 50 MB，请删除不再需要的附件')
    const id = randomUUID()
    const name = required(data.name, '文件名', 120).replace(/[\r\n"\\/]/g, '_')
    db.prepare('INSERT INTO files VALUES(?,?,?,?,?,?)').run(
      id,
      owner,
      name,
      mime,
      bytes,
      now()
    )
    audit(owner, 'file-upload')
    return { id, name, mime }
  }
  const fileMatch = /^\/files\/([^/]+)$/.exec(path)
  if (fileMatch && method === 'GET') {
    const file = ownedFile(owner, fileMatch[1])
    response.writeHead(200, {
      'Content-Type': file.mime,
      'Content-Disposition': `inline; filename*=UTF-8''${encodeURIComponent(file.name)}`,
      'Cache-Control': 'no-store',
      'X-Content-Type-Options': 'nosniff',
      'Content-Security-Policy': "default-src 'none'; sandbox"
    })
    response.end(Buffer.from(file.body))
    return undefined
  }
  if (fileMatch && method === 'DELETE') {
    ownedFile(owner, fileMatch[1])
    const referenced = ['report', 'document', 'message', 'log'].some((kind) =>
      list(owner, kind).some((record) =>
        JSON.stringify(record).includes(fileMatch[1])
      )
    )
    if (referenced) fail('附件已关联业务记录，需保留以保证档案完整')
    db.prepare('DELETE FROM files WHERE id=? AND patient_id=?').run(
      fileMatch[1],
      owner
    )
    return { ok: true }
  }
  if (path === '/reports' && method === 'POST') {
    if (!list(owner, 'profile').length) fail('请先完成健康建档')
    const files = attachments(owner, data.files)
    if (!files.length || files.some((file) => !file.mime.startsWith('image/')))
      fail('筛查至少需要一张口腔图片')
    if (data.consent !== true) fail('请同意图片用于本次模拟筛查')
    const symptoms = {
      duration: text(data.symptoms?.duration, 50),
      pain: text(data.symptoms?.pain, 50),
      description: text(data.symptoms?.description)
    }
    audit(owner, 'screening-created')
    return save(owner, 'report', {
      files,
      symptoms,
      status: 'pending',
      ai: null,
      review: null,
      simulated: true
    })
  }
  const reportMatch =
    /^\/reports\/([^/]+)(?:\/(analyze|review|demo-review))?$/.exec(path)
  if (reportMatch) {
    const report = getRecord(owner, 'report', reportMatch[1])
    const action = reportMatch[2]
    if (method === 'GET' && !action) return report
    if (method === 'POST' && action === 'analyze') {
      if (report.status !== 'pending') return report
      const ai = await analyzeScreening()
      return transaction(() => {
        const current = getRecord(owner, 'report', report.id)
        if (current.status !== 'pending') return current
        const updated = save(
          owner,
          'report',
          { ...current, ai, status: 'ai_done' },
          report.id
        )
        notify(owner, '模拟筛查报告已生成', `/patient/reports/${report.id}`)
        return updated
      })
    }
    if (method === 'POST' && action === 'review') {
      if (report.status === 'review_pending' || report.status === 'reviewed')
        return report
      if (report.status !== 'ai_done') fail('请先完成模拟分析')
      return transaction(() => {
        const updated = save(
          owner,
          'report',
          { ...report, status: 'review_pending', reviewRequestedAt: now() },
          report.id
        )
        notify(
          owner,
          '已记录审核申请，等待接入医生服务',
          `/patient/reports/${report.id}`
        )
        return updated
      })
    }
    if (method === 'POST' && action === 'demo-review') {
      if (!account.demo) fail('仅演示账号可模拟审核', 403)
      if (report.status !== 'review_pending') fail('需先申请医生审核')
      return transaction(() => {
        const updated = save(
          owner,
          'report',
          {
            ...report,
            status: 'reviewed',
            review: {
              simulated: true,
              doctor: '林医生（虚构）',
              at: now(),
              opinion:
                '模拟审核回执，仅用于流程演示。未由真实医生阅片，不包含医学诊断。'
            }
          },
          report.id
        )
        notify(owner, '演示审核回执已生成', `/patient/reports/${report.id}`)
        return updated
      })
    }
  }
  if (path === '/appointments' && method === 'POST') {
    if (!list(owner, 'profile').length) fail('请先完成健康建档')
    if (
      !doctors.some((doctor) => doctor.id === data.doctor) ||
      !slots().includes(data.slot) ||
      new Date(data.slot) < new Date()
    )
      fail('号源无效，请刷新后重试')
    const existing = db
      .prepare(
        "SELECT * FROM bookings WHERE doctor=? AND slot=? AND status='booked'"
      )
      .get(data.doctor, data.slot)
    if (existing) {
      if (existing.patient_id === owner) return existing
      fail('该演示号源已被预约，请选择其他时间', 409)
    }
    const id = randomUUID()
    const reason = required(data.reason, '就诊说明', 500)
    try {
      return transaction(() => {
        db.prepare('INSERT INTO bookings VALUES(?,?,?,?,?,?,?)').run(
          id,
          owner,
          data.doctor,
          data.slot,
          'booked',
          reason,
          now()
        )
        notify(
          owner,
          '本地演示预约已记录，未向医院挂号',
          `/patient/appointments/${id}`
        )
        audit(owner, 'booking-created')
        return db.prepare('SELECT * FROM bookings WHERE id=?').get(id)
      })
    } catch (error) {
      if (error.code?.includes('CONSTRAINT'))
        fail('号源刚被预约，请选择其他时间', 409)
      throw error
    }
  }
  const cancelMatch = /^\/appointments\/([^/]+)\/cancel$/.exec(path)
  if (cancelMatch && method === 'POST') {
    const booking = db
      .prepare('SELECT * FROM bookings WHERE patient_id=? AND id=?')
      .get(owner, cancelMatch[1])
    if (!booking) fail('预约不存在', 404)
    db.prepare(
      "UPDATE bookings SET status='cancelled' WHERE id=? AND patient_id=?"
    ).run(booking.id, owner)
    audit(owner, 'booking-cancelled')
    return { ok: true }
  }
  if (path === '/documents' && method === 'POST') {
    const files = attachments(owner, data.files)
    if (!files.length) fail('请选择检查资料')
    const category = ['检查资料', '病理报告', '其他资料'].includes(
      data.category
    )
      ? data.category
      : '其他资料'
    return save(owner, 'document', {
      title: required(data.title, '资料名称', 100),
      category,
      files,
      source: '患者上传，未经医生核实'
    })
  }
  if (path === '/logs' && method === 'POST') {
    const pain = Number(data.pain)
    if (!Number.isInteger(pain) || pain < 0 || pain > 10)
      fail('疼痛记录应为 0–10')
    const task = data.task ? getRecord(owner, 'task', data.task) : null
    const files = attachments(owner, data.files || [])
    return transaction(() => {
      const log = save(owner, 'log', {
        pain,
        eating: required(data.eating, '进食情况', 100),
        swallowing: required(data.swallowing, '吞咽情况', 100),
        notes: text(data.notes),
        task: task?.id || null,
        files,
        source: '患者自述'
      })
      if (task)
        save(
          owner,
          'task',
          { ...task, done: true, completedAt: now() },
          task.id
        )
      return log
    })
  }
  if (path === '/messages' && method === 'POST') {
    if (!doctors.some((doctor) => doctor.id === data.doctor)) fail('请选择医生')
    const files = attachments(owner, data.files || [])
    const report = data.report
      ? getRecord(owner, 'report', data.report).id
      : null
    return save(owner, 'message', {
      doctor: data.doctor,
      text: required(data.text, '留言内容'),
      files,
      report,
      direction: 'patient',
      status: 'local_pending',
      simulated: false
    })
  }
  if (path === '/messages/demo-reply' && method === 'POST') {
    if (!account.demo) fail('仅演示账号可生成模拟回复', 403)
    if (!doctors.some((doctor) => doctor.id === data.doctor)) fail('医生不存在')
    return transaction(() => {
      const message = save(owner, 'message', {
        doctor: data.doctor,
        text: '模拟回复：已收到您在演示环境中的留言。本条为系统测试消息，未由医生发送，不提供诊疗建议。',
        files: [],
        report: null,
        direction: 'doctor',
        status: 'demo',
        simulated: true
      })
      notify(owner, '收到一条模拟回复', '/patient/messages')
      return message
    })
  }
  if (path === '/favorites' && method === 'POST') {
    if (!articles.some((article) => article.id === data.article))
      fail('文章不存在')
    const previous = list(owner, 'favorite').find(
      (record) => record.article === data.article
    )
    if (previous)
      db.prepare('DELETE FROM records WHERE id=? AND patient_id=?').run(
        previous.id,
        owner
      )
    else save(owner, 'favorite', { article: data.article })
    return { ok: true }
  }
  if (path === '/notifications/read' && method === 'POST') {
    transaction(() => {
      for (const item of list(owner, 'notification'))
        save(owner, 'notification', { ...item, read: true }, item.id)
    })
    return { ok: true }
  }
  if (path === '/preferences' && method === 'PUT')
    return save(
      owner,
      'preferences',
      { reminders: data.reminders === true, consent: data.consent === true },
      list(owner, 'preferences')[0]?.id
    )
  fail('接口不存在', 404)
}

export const server = http.createServer(async (request, response) => {
  response.setHeader('Cache-Control', 'no-store')
  response.setHeader('X-Content-Type-Options', 'nosniff')
  try {
    const result = await route(request, response)
    if (response.writableEnded) return
    response.writeHead(200, {
      'Content-Type': 'application/json; charset=utf-8'
    })
    response.end(JSON.stringify({ data: result }))
  } catch (error) {
    if (response.writableEnded) return
    const status = error.status || 500
    if (status === 500)
      console.error('Patient API failure', error.code || error.name)
    response.writeHead(status, {
      'Content-Type': 'application/json; charset=utf-8'
    })
    response.end(
      JSON.stringify({
        error: status === 500 ? '服务暂时不可用，请稍后重试' : error.message
      })
    )
  }
})
const port = Number(process.env.PATIENT_PORT || 8787)
server.listen(port, '127.0.0.1', () =>
  console.log(`Patient API http://127.0.0.1:${port}/api/patient/health`)
)
function shutdown() {
  server.close(() => {
    db.close()
    process.exit(0)
  })
}
process.on('SIGTERM', shutdown)
process.on('SIGINT', shutdown)
