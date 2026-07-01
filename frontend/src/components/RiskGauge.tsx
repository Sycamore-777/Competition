import { useMemo } from "react";

interface RiskGaugeProps {
  /** 碰撞概率, 0~1 之间, 例如 0.00018 */
  probability: number;
  /** 处置标签, 如 "轨道维持" */
  label?: string;
  size?: number;
}

const RISK_BANDS = [
  { max: 1e-6, color: "#5ad7b5", name: "安全" },
  { max: 1e-5, color: "#7fd6a0", name: "低危" },
  { max: 1e-4, color: "#ffd166", name: "中危" },
  { max: 1e-3, color: "#ff8a3d", name: "高危" },
  { max: 1, color: "#ff5757", name: "极危" },
];

// 对数映射: Pc 在 [1e-8, 1e-1] 之间映射到 [0, 1]
const PC_MIN = 1e-8;
const PC_MAX = 1e-1;

function pcToFraction(pc: number): number {
  if (pc <= PC_MIN) return 0;
  if (pc >= PC_MAX) return 1;
  return Math.log10(pc / PC_MIN) / Math.log10(PC_MAX / PC_MIN);
}

// 半圆上某比例处的坐标 (0=最左, 0.5=顶部, 1=最右)
function polar(cx: number, cy: number, r: number, fraction: number) {
  // fraction 0..1 映射到 180..0 度
  const angle = Math.PI * (1 - fraction);
  return { x: cx + r * Math.cos(angle), y: cy - r * Math.sin(angle) };
}

function arcPath(cx: number, cy: number, r: number, f0: number, f1: number): string {
  const p0 = polar(cx, cy, r, f0);
  const p1 = polar(cx, cy, r, f1);
  const largeArc = f1 - f0 > 0.5 ? 1 : 0;
  return `M ${p0.x} ${p0.y} A ${r} ${r} 0 ${largeArc} 1 ${p1.x} ${p1.y}`;
}

export function RiskGauge({ probability, label, size = 220 }: RiskGaugeProps) {
  const pc = Math.max(0, Math.min(1, probability || 0));
  const fraction = useMemo(() => pcToFraction(pc), [pc]);
  const activeBand = useMemo(
    () => RISK_BANDS.find((b) => pc < b.max) ?? RISK_BANDS[RISK_BANDS.length - 1],
    [pc],
  );

  const cx = size / 2;
  const cy = size * 0.72;
  const r = size * 0.4;
  const tickR = r + 12;

  // 刻度标记 (1e-7 ~ 1e-1)
  const ticks = [1e-7, 1e-6, 1e-5, 1e-4, 1e-3, 1e-2, 1e-1];
  const pointer = polar(cx, cy, r - 6, fraction);

  return (
    <svg viewBox={`0 0 ${size} ${size * 0.82}`} className="w-full" role="img" aria-label="碰撞概率仪表">
      {/* 风险分段弧 */}
      {RISK_BANDS.map((band, i) => {
        const f0 = pcToFraction(i === 0 ? PC_MIN : RISK_BANDS[i - 1].max);
        const f1 = pcToFraction(Math.min(band.max, PC_MAX));
        return (
          <path
            key={band.name}
            d={arcPath(cx, cy, r, f0, f1)}
            stroke={band.color}
            strokeWidth={10}
            fill="none"
            strokeLinecap="butt"
          />
        );
      })}

      {/* 刻度 */}
      {ticks.map((t) => {
        const f = pcToFraction(t);
        const inner = polar(cx, cy, r - 4, f);
        const outer = polar(cx, cy, r + 6, f);
        const labelPt = polar(cx, cy, tickR, f);
        const exp = Math.floor(Math.log10(t));
        return (
          <g key={t}>
            <line x1={inner.x} y1={inner.y} x2={outer.x} y2={outer.y} stroke="#2a2d33" strokeWidth={1} />
            <text x={labelPt.x} y={labelPt.y} textAnchor="middle" dominantBaseline="middle"
              className="fill-[#7a7d86]" style={{ fontSize: 9, fontFamily: "var(--font-mono)" }}>
              1e{exp}
            </text>
          </g>
        );
      })}

      {/* 指针 */}
      <line x1={cx} y1={cy} x2={pointer.x} y2={pointer.y} stroke={activeBand.color} strokeWidth={2.5} strokeLinecap="round" />
      <circle cx={cx} cy={cy} r={4} fill={activeBand.color} />
      <circle cx={cx} cy={cy} r={7} fill="none" stroke={activeBand.color} strokeWidth={1} opacity={0.4} />

      {/* 中心数值 */}
      <text x={cx} y={cy - 20} textAnchor="middle"
        className="fill-[#e7e3d8]" style={{ fontSize: 22, fontFamily: "var(--font-mono)", fontWeight: 600 }}>
        {pc < 0.01 ? pc.toExponential(2) : pc.toFixed(4)}
      </text>
      <text x={cx} y={cy - 4} textAnchor="middle"
        className="fill-[#7a7d86]" style={{ fontSize: 9, letterSpacing: "0.12em", fontFamily: "var(--font-mono)" }}>
        Pc · 碰撞概率
      </text>
      {label && (
        <text x={cx} y={cy + 16} textAnchor="middle"
          fill={activeBand.color} style={{ fontSize: 12, fontFamily: "var(--font-mono)", fontWeight: 600 }}>
          {label} · {activeBand.name}
        </text>
      )}
    </svg>
  );
}
