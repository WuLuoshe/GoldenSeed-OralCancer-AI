import { useEffect, useRef, useState } from 'react'
import {
  CheckCircle,
  CircleNotch,
  FileArrowUp,
  FileText,
  FolderOpen,
  Scan
} from '@phosphor-icons/react'
import '../../styles/highlight-pages.css'

type OcrFields = {
  er: string
  pr: string
  her2: string
  ki67: string
  subtype: string
}

const mockFields: OcrFields = {
  er: '90%',
  pr: '70%',
  her2: '1+',
  ki67: '25%',
  subtype: 'Luminal A（Mock）'
}

export default function Ocr() {
  const [file, setFile] = useState<File | null>(null)
  const [extracting, setExtracting] = useState(false)
  const [saving, setSaving] = useState(false)
  const [fields, setFields] = useState<OcrFields | null>(null)
  const [message, setMessage] = useState('')
  const [toast, setToast] = useState('')
  const timer = useRef<number | undefined>(undefined)

  useEffect(
    () => () => {
      if (timer.current) window.clearTimeout(timer.current)
    },
    []
  )

  function pick(next?: File) {
    if (!next) return
    if (!/image\/(png|jpe?g)|application\/pdf/.test(next.type)) {
      setMessage('请上传 PNG、JPEG 或 PDF 格式的病理报告')
      return
    }
    if (timer.current) window.clearTimeout(timer.current)
    setFile(next)
    setFields(null)
    setExtracting(false)
    setSaving(false)
    setMessage('')
    setToast('')
  }

  function extract() {
    if (!file || extracting) return
    setExtracting(true)
    setFields(null)
    setMessage('')
    setToast('')
    timer.current = window.setTimeout(() => {
      setFields(mockFields)
      setExtracting(false)
      setMessage('Mock 提取完成，请核对字段后保存')
    }, 2000)
  }

  function confirm() {
    if (!fields || saving) return
    setSaving(true)
    setToast('')
    console.info('OCR mock fields synced', fields)
    timer.current = window.setTimeout(() => {
      setSaving(false)
      setToast('已同步至患者统一档案')
    }, 600)
  }

  const resultFields = fields
    ? [
        { label: 'ER 受体', value: `阳性 ${fields.er}` },
        { label: 'PR 受体', value: `阳性 ${fields.pr}` },
        { label: 'HER2', value: fields.her2 },
        { label: 'Ki-67 增殖指数', value: fields.ki67 },
        { label: '分子分型', value: fields.subtype }
      ]
    : []

  return (
    <>
      <div className="ocr-workspace">
        <section className="ocr-panel ocr-upload-panel">
          <div className="ocr-panel-heading">
            <div>
              <span className="pt-eyebrow">PATHOLOGY REPORT OCR</span>
              <h2>上传病理报告</h2>
            </div>
            <span className="ocr-heading-icon" aria-hidden="true">
              <Scan size={23} />
            </span>
          </div>

          <label
            className="ocr-dropzone"
            onDragOver={(event) => event.preventDefault()}
            onDrop={(event) => {
              event.preventDefault()
              pick(event.dataTransfer.files[0])
            }}
          >
            <input
              aria-label="选择病理报告文件"
              type="file"
              accept="image/png,image/jpeg,application/pdf,.pdf"
              onChange={(event) => pick(event.target.files?.[0])}
            />
            <span className="ocr-upload-icon" aria-hidden="true">
              <FileArrowUp size={34} weight="duotone" />
            </span>
            <strong>点击或拖拽上传病理报告图片</strong>
            <p>支持 PNG / JPEG / PDF，当前为前端 Mock 提取</p>
            <span className="ocr-browse-label">选择本地文件</span>
          </label>

          <div className={`ocr-document-preview ${file ? 'has-file' : ''}`}>
            {file ? (
              <>
                <div className="ocr-paper-preview" aria-label="已选择报告预览">
                  <FileText size={34} weight="duotone" />
                  <strong>PATHOLOGY REPORT</strong>
                  <span />
                  <span />
                  <span />
                  <small>MOCK DOCUMENT</small>
                </div>
                <div className="ocr-file-meta">
                  <span>已选择报告</span>
                  <strong>{file.name}</strong>
                  <small>{Math.max(1, Math.round(file.size / 1024))} KB</small>
                </div>
              </>
            ) : (
              <div className="ocr-preview-empty">
                <FolderOpen size={30} weight="duotone" />
                <div>
                  <strong>报告预览区</strong>
                  <p>选择文件后，这里会显示报告预览与文件信息。</p>
                </div>
              </div>
            )}
          </div>

          <button
            className="button ocr-extract-button"
            disabled={!file || extracting || saving}
            onClick={extract}
          >
            {extracting ? (
              <>
                <CircleNotch className="spin" size={19} />
                正在提取…
              </>
            ) : (
              <>
                <Scan size={19} />
                开始提取
              </>
            )}
          </button>
          {message && (
            <p role="status" className="pt-success pt-feedback">
              {message}
            </p>
          )}
        </section>

        <section
          className={`ocr-panel ocr-results-panel ${saving ? 'is-saving' : ''}`}
          aria-busy={saving}
        >
          <div className="ocr-panel-heading">
            <div>
              <span className="pt-eyebrow">EXTRACTED FIELDS</span>
              <h2>结构化提取结果</h2>
            </div>
            <span className="ocr-ai-badge">AI OCR</span>
          </div>

          {fields ? (
            <>
              <div className="ocr-field-list" aria-live="polite">
                {resultFields.map((item) => (
                  <div className="ocr-field-card" key={item.label}>
                    <div>
                      <span>{item.label}</span>
                      <strong>{item.value}</strong>
                    </div>
                    <span className="ocr-field-tag">AI 提取</span>
                  </div>
                ))}
              </div>
              <div className="ocr-result-note">
                <CheckCircle size={17} weight="fill" />
                <span>字段仅供演示核对，保存前请确认报告来源。</span>
              </div>
              <button
                className="button ocr-save-button"
                disabled={saving}
                onClick={confirm}
              >
                {saving ? (
                  <>
                    <CircleNotch className="spin" size={19} />
                    正在保存…
                  </>
                ) : (
                  <>
                    <CheckCircle size={19} />
                    确认并保存到档案
                  </>
                )}
              </button>
            </>
          ) : (
            <div className="ocr-results-empty" aria-live="polite">
              <Scan size={42} weight="duotone" />
              <h3>等待报告提取</h3>
              <p>
                上传报告并点击“开始提取”后，这里会展示 ER、PR、HER2、Ki-67 和分子分型。
              </p>
            </div>
          )}
        </section>
      </div>

      {toast && (
        <div className="ocr-toast" role="status">
          <CheckCircle size={21} weight="fill" />
          <div>
            <strong>保存成功</strong>
            <span>{toast}</span>
          </div>
        </div>
      )}
    </>
  )
}
