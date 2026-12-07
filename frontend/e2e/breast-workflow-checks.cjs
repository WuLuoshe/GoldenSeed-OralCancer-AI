const fs = require('node:fs')
const path = require('node:path')
const output =
  process.env.BREAST_QA_OUTPUT || path.join(__dirname, '../tmp/breast-qa')
fs.mkdirSync(output, { recursive: true })
const { chromium } = require(process.env.PLAYWRIGHT_MODULE_PATH || 'playwright')
const assert = require('node:assert/strict')
;(async () => {
  const b = await chromium.launch({ channel: 'msedge', headless: true })
  const c = await b.newContext({ viewport: { width: 1440, height: 1000 } })
  const p = await c.newPage()
  const errors = []
  p.on('pageerror', (e) => errors.push(e.message))
  p.on('console', (m) => {
    if (m.type() === 'error') errors.push(m.text())
  })
  await p.goto('http://127.0.0.1:5173/')
  await p.evaluate(() => document.fonts.ready)
  assert(!/口腔|牙龈|舌头/.test(await p.locator('body').innerText()))
  await p.screenshot({ path: output + '/home.png', fullPage: true })
  await p.goto('http://127.0.0.1:5173/staff/login')
  await p.getByRole('button', { name: '医生工作台演示', exact: true }).click()
  await p.waitForURL('**/doctor/workspace')
  await p
    .locator('.bw-case-bar select option')
    .first()
    .waitFor({ state: 'attached' })
  for (const tab of [
    'workspace',
    'profile',
    'screening',
    'reports',
    'treatment',
    'followup',
    'timeline',
    'appointments',
    'messages',
    'education',
    'notifications',
    'account'
  ]) {
    await p.goto('http://127.0.0.1:5173/doctor/' + tab)
    await p
      .locator('.bw-case-bar select option')
      .first()
      .waitFor({ state: 'attached' })
    await p.locator('.pt-content h2').first().waitFor()
    assert(!/口腔|牙龈|舌头/.test(await p.locator('body').innerText()), tab)
    console.log('PASS', tab)
  }
  await p.goto('http://127.0.0.1:5173/doctor/profile')
  await p
    .locator('textarea[name=clinical_summary]')
    .fill('【虚构病例】公共前端乳腺档案闭环验收')
  await p.getByRole('button', { name: '保存医生复核档案' }).click()
  await p.getByRole('status').waitFor()
  await p.goto('http://127.0.0.1:5173/doctor/followup')
  await p.getByLabel('记录名称').first().fill('闭环测试复查计划')
  await p
    .getByLabel('随访 / 复查时间', { exact: true })
    .fill('2026-12-20T09:00')
  await p
    .locator('form')
    .first()
    .getByLabel('补充说明')
    .fill('【虚构】请记录本次复查反馈')
  await p
    .locator('form')
    .first()
    .getByRole('button', { name: '保存记录' })
    .click()
  await p.getByRole('status').waitFor()
  const patient = await c.newPage()
  await patient.goto('http://127.0.0.1:5173/patient/login')
  await patient.getByRole('button', { name: '良性路径患者演示' }).click()
  await patient.waitForURL('**/patient/workspace')
  await patient.goto('http://127.0.0.1:5173/patient/followup')
  await patient.getByRole('heading', { name: '闭环测试复查计划' }).waitFor()
  await patient.getByLabel('记录名称').fill('闭环测试患者反馈')
  await patient.getByLabel('补充说明').fill('【虚构】复查记录与症状反馈')
  await patient.getByRole('button', { name: '保存记录', exact: true }).click()
  await patient.getByRole('status').waitFor()
  await p.goto('http://127.0.0.1:5173/doctor/followup')
  await p.getByRole('heading', { name: '闭环测试患者反馈' }).waitFor()
  const review = p.locator('form.bw-inline-review').last()
  await review
    .getByLabel('复评意见')
    .fill('【虚构】已核对本次反馈，复查安排已记录')
  await review.getByRole('button', { name: '保存医生复评' }).click()
  await p.getByRole('status').waitFor()
  await patient.goto('http://127.0.0.1:5173/patient/timeline')
  await patient.getByRole('heading', { name: '医生随访复评' }).waitFor()
  await patient.screenshot({ path: output + '/timeline.png', fullPage: true })
  for (const width of [390, 320]) {
    await patient.setViewportSize({ width, height: 844 })
    for (const tab of [
      'workspace',
      'profile',
      'screening',
      'reports',
      'treatment',
      'followup',
      'timeline',
      'appointments',
      'messages',
      'education',
      'notifications',
      'account'
    ]) {
      await patient.goto('http://127.0.0.1:5173/patient/' + tab)
      await patient
        .locator('.bw-case-bar select option')
        .first()
        .waitFor({ state: 'attached' })
      assert(
        !(await patient.evaluate(
          () => document.documentElement.scrollWidth > innerWidth
        )),
        width + ' ' + tab
      )
    }
  }
  await patient.setViewportSize({ width: 390, height: 844 })
  await patient.goto('http://127.0.0.1:5173/patient/workspace')
  await patient.locator('.pt-hero').waitFor()
  await patient.screenshot({ path: output + '/mobile.png', fullPage: true })
  assert.deepEqual(errors, [])
  console.log('PASS shared workflow, responsive and no browser errors')
  await b.close()
})().catch((e) => {
  console.error(e)
  process.exit(1)
})
