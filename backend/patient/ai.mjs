// Replace this adapter with the team's model endpoint. Never derives a diagnosis from an image.
export async function analyzeScreening() {
  return {
    mode: 'mock',
    model: '未接入医学模型',
    summary:
      '模拟分析流程已完成。本次未执行图像医学识别，无法给出疾病判断或风险评分。',
    advice:
      '如有持续口腔异常，请安排专业检查。可提交医生审核申请，并携带原始资料就诊。',
    regions: [],
    risk: '未评估'
  }
}
