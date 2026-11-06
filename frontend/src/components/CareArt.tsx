import { useId } from 'react'

/*
 * 三大业务的非诊断示意图。
 * 筛查、辅助诊疗复用已授权的 oral-anatomy-3d.jpg 的不同局部并叠加示意标注；
 * 康复管理使用纯矢量的计划/随访示意，不使用任何解剖图或真实病例。
 */
const labels: Record<string, string> = {
  screening: '口腔黏膜观察与区域标注示意图：教育用解剖插画上叠加虚线框，非患者影像，非 AI 检测结果',
  diagnosis: '三维空间定位示意图：教育用头颈部剖面插画上叠加坐标轴与定位线，非 CT 影像，非 AI 结果',
  rehabilitation: '康复计划与随访示意图：虚构的计划清单与随访时间线，不含真实患者数据'
}
const IMG = '/assets/oral-anatomy-3d.jpg'

export default function CareArt({ slug, caption }: { slug: string; caption: string }) {
  const uid = useId().replace(/:/g, '')
  return <div className={'care-art care-art-' + slug}>
    <svg viewBox="0 0 400 225" role="img" aria-label={labels[slug] ?? caption} preserveAspectRatio={slug === 'rehabilitation' ? 'xMidYMid meet' : 'xMidYMid slice'}>
      <defs>
        <clipPath id={uid + 'c'}><rect width="400" height="225" /></clipPath>
        <pattern id={uid + 'g'} width="20" height="20" patternUnits="userSpaceOnUse"><path d="M20 0H0V20" fill="none" stroke="#165dd8" strokeOpacity=".22" strokeWidth=".8" /></pattern>
      </defs>
      {slug === 'screening' && <g clipPath={`url(#${uid}c)`}>
        <image href={IMG} x="-1138" y="-492" width="1969" height="1108" preserveAspectRatio="none" />
        <rect width="400" height="225" fill="#fff" fillOpacity=".08" />
        <rect x="130" y="104" width="200" height="96" rx="10" fill="#165dd8" fillOpacity=".08" stroke="#165dd8" strokeWidth="2" strokeDasharray="6 4" />
        {[[130, 104, 1, 1], [330, 104, -1, 1], [130, 200, 1, -1], [330, 200, -1, -1]].map(([x, y, dx, dy]) => <path key={`${x}${y}`} d={`M${x} ${y + dy * 16}V${y}H${x + dx * 16}`} fill="none" stroke="#165dd8" strokeWidth="3.2" strokeLinecap="round" />)}
        <rect x="130" y="82" width="112" height="20" rx="5" fill="#165dd8" />
        <text x="138" y="96.5" fontSize="12" fill="#fff" fontWeight="500">观察区域 · 示意</text>
      </g>}
      {slug === 'diagnosis' && <g clipPath={`url(#${uid}c)`}>
        <image href={IMG} x="-150" y="-187" width="1200" height="675" preserveAspectRatio="none" />
        <rect width="400" height="225" fill={`url(#${uid}g)`} />
        <line x1="88" y1="0" x2="88" y2="225" stroke="#165dd8" strokeWidth="1.6" strokeDasharray="5 4" />
        <line x1="0" y1="138" x2="400" y2="138" stroke="#165dd8" strokeWidth="1.6" strokeDasharray="5 4" />
        <circle cx="88" cy="138" r="13" fill="none" stroke="#165dd8" strokeWidth="2.4" />
        <circle cx="88" cy="138" r="3.2" fill="#165dd8" />
        <rect x="286" y="14" width="102" height="86" rx="8" fill="#fff" fillOpacity=".94" stroke="#c4d6ee" />
        <g stroke="#165dd8" strokeWidth="2" strokeLinecap="round" fill="none">
          <path d="M310 78L310 38" /><path d="M310 78L352 78" /><path d="M310 78L328 62" />
        </g>
        <g fontSize="11" fill="#2c4a73" fontWeight="500"><text x="305" y="34">Z</text><text x="356" y="82">X</text><text x="331" y="60">Y</text></g>
        <text x="296" y="95" fontSize="11" fill="#47617f">三维定位示意</text>
      </g>}
      {slug === 'rehabilitation' && <g>
        <rect width="400" height="225" fill="#eef5fd" />
        <rect x="26" y="26" width="168" height="173" rx="12" fill="#fff" stroke="#cfdcee" />
        <rect x="26" y="26" width="168" height="36" rx="12" fill="#165dd8" />
        <rect x="26" y="48" width="168" height="14" fill="#165dd8" />
        <text x="42" y="50" fontSize="14" fill="#fff" fontWeight="500">康复计划</text>
        {[0, 1, 2, 3].map(i => <g key={i}>
          <rect x="42" y={78 + i * 29} width="17" height="17" rx="5" fill={i < 2 ? '#165dd8' : '#fff'} stroke="#165dd8" strokeWidth="1.8" />
          {i < 2 && <path d={`M46 ${87 + i * 29}l3.5 3.5 6-7`} fill="none" stroke="#fff" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />}
          <rect x="70" y={82 + i * 29} width={[96, 82, 90, 70][i]} height="9" rx="4.5" fill="#c9d9ee" />
        </g>)}
        <path d="M232 62V164" stroke="#a9c1e3" strokeWidth="3" />
        {[['康复记录', 62], ['居家随访', 113], ['复诊提醒', 164]].map(([t, y]) => <g key={t as string}>
          <circle cx="232" cy={y as number} r="9" fill="#fff" stroke="#165dd8" strokeWidth="3" />
          <rect x="252" y={(y as number) - 17} width="124" height="34" rx="9" fill="#fff" stroke="#cfdcee" />
          <text x="266" y={(y as number) + 5} fontSize="14" fill="#17314f" fontWeight="500">{t as string}</text>
        </g>)}
      </g>}
    </svg>
    <span className="art-caption">{caption}</span>
  </div>
}
