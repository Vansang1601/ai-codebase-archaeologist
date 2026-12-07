'use client';

import { useEffect, useRef, useState } from 'react';
import { mountPyramidScene, type PyramidPhase, type PyramidTierSpec } from './pyramidScene';
import Icon, { type IconName } from './Icon';

export type { PyramidPhase };

const layers: PyramidTierSpec[] = [
  { num: '01', en: 'UI / Frontend', vi: 'Giao diện người dùng', short: 'UI', color: '#ECFDF5', text: '#064E3B', darkColor: '#134E3A', darkEdge: '#6EE7B7', darkText: '#ECFDF5' },
  { num: '02', en: 'API Gateway', vi: 'Cổng API', short: 'API', color: '#A7F3D0', text: '#064E3B', darkColor: '#0F4432', darkEdge: '#34D399', darkText: '#D1FAE5' },
  { num: '03', en: 'Backend Logic', vi: 'Logic Backend', short: 'BACKEND', color: '#10B981', text: '#FFFFFF', darkColor: '#0B3B2B', darkEdge: '#34D399', darkText: '#ECFDF5' },
  { num: '04', en: 'Database & ORM', vi: 'Cơ sở dữ liệu & ORM', short: 'DATABASE / ORM', color: '#059669', text: '#FFFFFF', darkColor: '#083124', darkEdge: '#10B981', darkText: '#D1FAE5' },
  { num: '05', en: 'Configuration', vi: 'Cấu hình & môi trường', short: 'CONFIG', color: '#047857', text: '#ECFDF5', darkColor: '#06261C', darkEdge: '#34D399', darkText: '#A7F3D0' },
  { num: '06', en: 'Testing & CI', vi: 'Kiểm thử & CI', short: 'TESTING / CI', color: '#064E3B', text: '#D1FAE5', darkColor: '#041A13', darkEdge: '#FBBF24', darkText: '#FDE68A' },
];

type LayerModule = { vi: string; en: string; path: string; roleVi: string; roleEn: string };
type LayerInfo = { purposeVi: string; purposeEn: string; modules: LayerModule[] };

const layerIcons: IconName[] = ['globe', 'branch', 'cpu', 'repository', 'key', 'audit'];

// Nội dung mô hình chi tiết cho từng tầng. Đây là kiến trúc minh họa, không phải kết quả phân tích một kho cụ thể.
const layerInfo: LayerInfo[] = [
  {
    purposeVi: 'Nơi người dùng nhập kho mã, xem kết quả và đặt câu hỏi.',
    purposeEn: 'Where people submit repositories, read results and ask questions.',
    modules: [
      { vi: 'Trang và bố cục', en: 'Pages and layout', path: 'app/', roleVi: 'Định tuyến trang, khung chung và điều hướng.', roleEn: 'Page routing, shared shell and navigation.' },
      { vi: 'Thành phần giao diện', en: 'UI components', path: 'components/', roleVi: 'Thẻ, bảng, khung chat và biểu đồ dùng lại.', roleEn: 'Reusable cards, tables, chat panel and charts.' },
      { vi: 'Lớp gọi API', en: 'API client', path: 'lib/api.ts', roleVi: 'Gói mọi lệnh HTTP và gắn token phiên đăng nhập.', roleEn: 'Wraps every HTTP call and attaches the session token.' },
      { vi: 'Ngôn ngữ và giao diện', en: 'Locale and theme', path: 'lib/i18n.tsx', roleVi: 'Chuỗi song ngữ VI/EN và chế độ sáng/tối.', roleEn: 'VI/EN strings and light/dark mode.' },
    ],
  },
  {
    purposeVi: 'Tiếp nhận yêu cầu, kiểm tra quyền và chuyển đến nghiệp vụ.',
    purposeEn: 'Receives requests, checks access and hands them to business logic.',
    modules: [
      { vi: 'Định tuyến endpoint', en: 'Endpoint routing', path: 'routes/ · main.py', roleVi: 'Khai báo đường dẫn REST và phương thức.', roleEn: 'Declares REST paths and methods.' },
      { vi: 'Xác thực', en: 'Authentication', path: 'auth.py', roleVi: 'Kiểm tra phiên đăng nhập và token.', roleEn: 'Validates sessions and tokens.' },
      { vi: 'Kiểm tra đầu vào', en: 'Input validation', path: 'schemas.py', roleVi: 'Chuẩn hóa URL, tham số và nội dung gửi lên.', roleEn: 'Normalizes URLs, parameters and payloads.' },
      { vi: 'Giới hạn và an toàn', en: 'Limits and safety', path: 'security.py', roleVi: 'Chặn đường dẫn nguy hiểm và giới hạn tần suất.', roleEn: 'Blocks unsafe URLs and applies rate limits.' },
    ],
  },
  {
    purposeVi: 'Thực thi nghiệp vụ: đồng bộ kho, phân tích và truy xuất bằng chứng.',
    purposeEn: 'Runs the core work: syncing repositories, analysis and evidence retrieval.',
    modules: [
      { vi: 'Đồng bộ kho mã', en: 'Repository sync', path: 'services/sync.py', roleVi: 'Tải kho, chọn nhánh và ghi nhận commit.', roleEn: 'Fetches the repo, picks a branch and records commits.' },
      { vi: 'Điều phối phân tích', en: 'Analysis pipeline', path: 'pipeline.py', roleVi: 'Quét tệp, phân tích cú pháp và tạo phát hiện.', roleEn: 'Scans files, parses code and produces findings.' },
      { vi: 'Truy xuất bằng chứng', en: 'Evidence retrieval', path: 'retrieval.py', roleVi: 'Chấm điểm đoạn mã theo từng câu hỏi.', roleEn: 'Scores code chunks against each question.' },
      { vi: 'Tích hợp mô hình ngôn ngữ', en: 'Language model integration', path: 'llm.py', roleVi: 'Tổng hợp câu trả lời kèm trích dẫn tệp và dòng.', roleEn: 'Writes answers that cite files and line ranges.' },
    ],
  },
  {
    purposeVi: 'Lưu kho, tệp, ký hiệu, phụ thuộc và lịch sử phân tích.',
    purposeEn: 'Stores repositories, files, symbols, dependencies and analysis history.',
    modules: [
      { vi: 'Mô hình dữ liệu', en: 'Data models', path: 'models.py', roleVi: 'Khai báo bảng kho, snapshot, tệp và ký hiệu.', roleEn: 'Declares repository, snapshot, file and symbol tables.' },
      { vi: 'Đồ thị phụ thuộc', en: 'Dependency graph', path: 'dependencies', roleVi: 'Lưu cạnh import giữa các tệp.', roleEn: 'Stores import edges between files.' },
      { vi: 'Migration', en: 'Schema migrations', path: 'migrations/', roleVi: 'Thay đổi cấu trúc bảng có kiểm soát theo phiên bản.', roleEn: 'Versioned, reviewable schema changes.' },
      { vi: 'Chỉ mục đoạn mã', en: 'Chunk index', path: 'chunks', roleVi: 'Đoạn mã và vectơ phục vụ tìm kiếm.', roleEn: 'Code chunks and vectors used for search.' },
    ],
  },
  {
    purposeVi: 'Biến môi trường, khóa dịch vụ và cấu hình triển khai.',
    purposeEn: 'Environment variables, service keys and deployment settings.',
    modules: [
      { vi: 'Biến môi trường', en: 'Environment variables', path: '.env.example', roleVi: 'Liệt kê khóa, URL và giới hạn cần đặt.', roleEn: 'Lists the keys, URLs and limits to set.' },
      { vi: 'Cấu hình ứng dụng', en: 'Application settings', path: 'config.py', roleVi: 'Đọc và kiểm tra cấu hình khi khởi động.', roleEn: 'Reads and validates settings at startup.' },
      { vi: 'Hạ tầng cục bộ', en: 'Local infrastructure', path: 'docker-compose.yml', roleVi: 'Dựng cơ sở dữ liệu, API và worker.', roleEn: 'Starts the database, API and worker.' },
      { vi: 'Tệp bí mật', en: 'Secret files', path: '.gitignore', roleVi: 'Loại khóa và tệp nhạy cảm khỏi kho mã.', roleEn: 'Keeps keys and sensitive files out of version control.' },
    ],
  },
  {
    purposeVi: 'Kiểm thử tự động và kiểm tra trước khi gộp mã.',
    purposeEn: 'Automated tests and checks before code is merged.',
    modules: [
      { vi: 'Kiểm thử đơn vị', en: 'Unit tests', path: 'tests/', roleVi: 'Kiểm tra logic, bảo mật và hàm tiện ích.', roleEn: 'Checks logic, security and helper functions.' },
      { vi: 'Kiểm thử tích hợp', en: 'Integration tests', path: 'tests/integration', roleVi: 'Chạy API với cơ sở dữ liệu thật.', roleEn: 'Runs the API against a real database.' },
      { vi: 'Quy trình CI', en: 'CI pipeline', path: '.github/workflows', roleVi: 'Biên dịch, kiểm thử và build mỗi lần thay đổi.', roleEn: 'Builds and tests on every change.' },
      { vi: 'Đo chất lượng', en: 'Quality benchmarks', path: 'benchmarks/', roleVi: 'Bộ câu hỏi và chỉ số đánh giá truy xuất.', roleEn: 'Question sets and retrieval metrics.' },
    ],
  },
];

// Sơ đồ sáu lớp xếp chồng; lớp đang xem được kéo ra một bên.
function StackDiagram({ active }: { active: number }) {
  const H = 26;
  const GAP = 6;
  const TOP = 6;
  const CX = 104;
  const W_TOP = 26;
  const W_BASE = 168;
  const half = (step: number) => (W_TOP + ((W_BASE - W_TOP) * step) / 6) / 2;
  return (
    <svg className="arc-stack" viewBox="0 0 230 214" role="img" aria-hidden="true" focusable="false">
      {layers.map((layer, i) => {
        const y = TOP + i * (H + GAP);
        const on = i === active;
        const dx = on ? 14 : 0;
        const tw = half(i);
        const bw = half(i + 1);
        const pts = [
          [CX - tw + dx, y],
          [CX + tw + dx, y],
          [CX + bw + dx, y + H],
          [CX - bw + dx, y + H],
        ].map(([x, yy]) => `${x},${yy}`).join(' ');
        return (
          <g key={layer.en}>
            <polygon className={`arc-stack-slab${on ? ' is-active' : ''}`} points={pts} />
            <text className={`arc-stack-label${on ? ' is-active' : ''}`} x={CX + dx} y={y + H / 2}>{layer.num}</text>
          </g>
        );
      })}
    </svg>
  );
}

function LayerDetail({ index, vi, onBack, onStep }: {
  index: number;
  vi: boolean;
  onBack: () => void;
  onStep: (i: number) => void;
}) {
  const layer = layers[index];
  const info = layerInfo[index];
  const name = layer[vi ? 'vi' : 'en'];
  const prev = index > 0 ? index - 1 : null;
  const next = index < layers.length - 1 ? index + 1 : null;
  return (
    <div className="arc-layer-detail" role="region" aria-label={vi ? `Chi tiết tầng ${name}` : `${name} layer details`}>
      <div className="arc-detail-top">
        <button type="button" className="arc-back" onClick={onBack}>
          <Icon name="back" size={14} />
          <span>{vi ? 'Tổng quan' : 'Overview'}</span>
        </button>
        <div className="arc-detail-meta">
          <span className="arc-detail-count">{layer.num} / 06</span>
          <span className="arc-progress" aria-hidden="true">
            {layers.map((_, i) => (
              <span
                key={i}
                className={`arc-progress-tick${i <= index ? ' is-on' : ''}${i === index ? ' is-current' : ''}`}
              />
            ))}
          </span>
        </div>
      </div>

      <header className="arc-detail-head">
        <span className="arc-detail-icon">
          <Icon name={layerIcons[index]} size={18} />
        </span>
        <div>
          <span className="arc-detail-eyebrow">{`${layer.num} · ${layer.en}`}</span>
          <h3>{name}</h3>
          <p>{vi ? info.purposeVi : info.purposeEn}</p>
        </div>
      </header>

      <div className="arc-detail-body">
        <div className="arc-stack-panel">
          <StackDiagram active={index} />
        </div>
        <ol className="arc-module-list">
          {info.modules.map((m, i) => (
            <li key={m.path + i} className="arc-module" style={{ animationDelay: `${i * 60}ms` }}>
              <span className="arc-module-idx">{`${layer.num}.${i + 1}`}</span>
              <div className="arc-module-main">
                <span className="arc-module-name">{vi ? m.vi : m.en}</span>
                <code className="arc-module-path">{m.path}</code>
              </div>
              <span className="arc-module-role">{vi ? m.roleVi : m.roleEn}</span>
            </li>
          ))}
        </ol>
      </div>

      <nav className="arc-detail-nav" aria-label={vi ? 'Chuyển tầng' : 'Switch layer'}>
        {prev !== null ? (
          <button type="button" className="arc-detail-step" onClick={() => onStep(prev)}>
            <Icon name="back" size={14} />
            <span>{layers[prev][vi ? 'vi' : 'en']}</span>
          </button>
        ) : <span />}
        {next !== null ? (
          <button type="button" className="arc-detail-step" onClick={() => onStep(next)}>
            <span>{layers[next][vi ? 'vi' : 'en']}</span>
            <Icon name="arrow" size={14} />
          </button>
        ) : <span />}
      </nav>
    </div>
  );
}


export default function PyramidArchitecture({
  phase = 'idle',
  locale = 'en',
  activeLayer,
  variant = 'hero',
  progress,
  elapsedText,
  etaText,
  stageText,
  currentFile,
}: {
  phase?: PyramidPhase;
  locale?: 'en' | 'vi';
  activeLayer?: number;
  variant?: 'hero' | 'login' | 'analysis';
  progress?: number;
  elapsedText?: string;
  etaText?: string;
  stageText?: string;
  currentFile?: string | null;
}) {
  const host = useRef<HTMLDivElement>(null);
  const [manual, setManual] = useState<boolean | null>(null);
  const [selected, setSelected] = useState(0);
  const [hovered, setHovered] = useState<number | null>(null);
  const [paused, setPaused] = useState(false);
  const [failed, setFailed] = useState(false);
  const [detail, setDetail] = useState<number | null>(null);
  const live = useRef({
    phase,
    locale,
    manual,
    selected,
    hovered,
    paused,
    activeLayer,
    variant,
    detailOpen: false,
  });

  useEffect(() => {
    live.current = {
      phase,
      locale,
      manual,
      selected,
      hovered,
      paused,
      activeLayer,
      variant,
      detailOpen: detail !== null,
    };
  }, [phase, locale, manual, selected, hovered, paused, activeLayer, variant, detail]);

  useEffect(() => {
    setManual(null);
  }, [phase]);

  useEffect(() => {
    const el = host.current;
    if (!el) return;

    const motionQuery = window.matchMedia('(prefers-reduced-motion: reduce)');
    return mountPyramidScene(
      el,
      layers,
      () => {
        const s = live.current;
        const active =
          s.activeLayer !== undefined && s.activeLayer >= 0 && s.activeLayer < 6
            ? s.activeLayer
            : s.variant === 'analysis'
              ? s.selected
              : s.detailOpen
                ? s.selected
                : null;
        const exploded = s.phase === 'analyzing' || (s.manual !== null ? s.manual : s.phase === 'complete');
        const separationFactor =
          s.phase === 'analyzing'
            ? 1
            : s.manual !== null
              ? s.manual
                ? 1
                : 0
              : s.phase === 'complete'
                ? 1
                : s.phase === 'ready'
                  ? 0.34
                  : 0;
        return {
          phase: s.phase,
          locale: s.locale,
          activeIndex: active,
          hoveredIndex: s.hovered,
          exploded,
          separationFactor,
          paused: s.paused,
          detailOpen: s.detailOpen,
          reducedMotion: motionQuery.matches,
          variant: s.variant,
        };
      },
      {
        onHover: (idx) => setHovered(idx),
        onSelect: (hit) => {
          setSelected(hit);
          if (live.current.variant === 'hero') setDetail(hit);
        },
        onWebGLError: () => setFailed(true),
      }
    );
  }, []);

  const vi = locale === 'vi';
  const isHero = variant === 'hero';
  const shown = activeLayer !== undefined && activeLayer >= 0 && activeLayer < 6 ? activeLayer : selected;
  const expanded = phase === 'analyzing' || (manual !== null ? manual : phase === 'complete');
  const detailOpen = isHero && detail !== null;
  const detailIndex = detail ?? 0;

  return (
    <section
      className={`arc-pyramid${variant === 'login' ? ' arc-pyramid--login' : variant === 'analysis' ? ' arc-pyramid--analysis' : ''}`}
      aria-label={vi ? 'Mô hình kiến trúc minh họa' : 'Illustrative architecture model'}
    >
      <div className={`arc-pyramid-stage${detailOpen ? ' is-detail' : ''}`}>
        <div ref={host} className="arc-pyramid-viewport" aria-hidden={detailOpen || undefined}>
          {failed && (
            <div className="arc-pyramid-fallback">
              {vi ? 'Thiết bị không hỗ trợ WebGL. Xem sáu tầng bên dưới.' : 'WebGL unavailable. Explore the six layers below.'}
            </div>
          )}
          {variant === 'analysis' && (
            <div className="arc-analysis-hud">
              <div className="arc-hud-pill">
                <span className="arc-hud-dot" aria-hidden="true" />
                <span>
                  {vi ? `Tầng ${String(shown + 1).padStart(2, '0')}/06` : `Layer ${String(shown + 1).padStart(2, '0')}/06`}
                  {stageText ? ` · ${stageText}` : ''}
                </span>
              </div>
              {(elapsedText || etaText || typeof progress === 'number') && (
                <div className="arc-hud-timers">
                  {elapsedText && (
                    <span>{vi ? 'Đã chạy' : 'Elapsed'}: <strong>{elapsedText}</strong></span>
                  )}
                  {etaText && (
                    <span>{vi ? 'Ước tính' : 'Est.'}: <strong>{etaText}</strong></span>
                  )}
                  {typeof progress === 'number' && (
                    <span><strong>{progress}%</strong></span>
                  )}
                </div>
              )}
              {currentFile && (
                <div className="arc-hud-file" title={currentFile}>
                  {currentFile}
                </div>
              )}
            </div>
          )}
        </div>

        {detailOpen && (
          <LayerDetail
            index={detailIndex}
            vi={vi}
            onBack={() => setDetail(null)}
            onStep={(i) => { setSelected(i); setDetail(i); }}
          />
        )}
      </div>

      {isHero && (
        <nav className="arc-layer-nav" aria-label={vi ? 'Chọn tầng để xem chi tiết' : 'Choose a layer to inspect'}>
          {layers.map((l, i) => (
            <button
              key={l.en}
              type="button"
              className="arc-layer-item"
              aria-pressed={detailOpen && detailIndex === i}
              onClick={() => { setSelected(i); setDetail(i); }}
            >
              <span className="arc-layer-num">{l.num}</span>
              <span className="arc-layer-name">{l[vi ? 'vi' : 'en']}</span>
            </button>
          ))}
        </nav>
      )}

      {!detailOpen && (
        <div className="arc-pyramid-controls">
          {!isHero && (
            <div className="arc-pyramid-current">
              <span className="arc-current-num">{layers[shown].num}</span>
              <span>{layers[shown][vi ? 'vi' : 'en']}</span>
            </div>
          )}
          <div className="arc-tools">
            <button
              type="button"
              className="arc-tool"
              onClick={() => setPaused((p) => !p)}
              aria-pressed={paused}
              disabled={failed}
            >
              <Icon name={paused ? 'play' : 'pause'} size={14} />
              <span>{paused ? (vi ? 'Tiếp tục xoay' : 'Resume rotation') : (vi ? 'Tạm dừng xoay' : 'Pause rotation')}</span>
            </button>
            <button
              type="button"
              className="arc-tool"
              onClick={() => setManual(!expanded)}
              disabled={phase === 'analyzing' || failed}
              aria-pressed={expanded}
            >
              <Icon name="layers" size={14} />
              <span>{expanded ? (vi ? 'Ghép tầng' : 'Assemble') : (vi ? 'Tách tầng' : 'Explode')}</span>
            </button>
          </div>
        </div>
      )}

      <small className="muted" style={{ display: 'block', marginTop: 10 }}>
        {variant === 'login'
          ? (vi
            ? 'Kéo để xoay hoặc nhấn trực tiếp vào từng tầng kính để xem kiến trúc.'
            : 'Drag to orbit or click any glass tier to inspect the architecture.')
          : variant === 'analysis'
            ? (vi
              ? 'Tầng sáng nhấp nháy biểu thị bước hệ thống đang bóc tách theo thời gian thực.'
              : 'Illuminated layer tracks the active backend extraction stage in real time.')
            : (vi
              ? 'Kiến trúc minh họa — không phải kết quả phân tích repository.'
              : 'Illustrative architecture — not repository analysis results.')}
      </small>
    </section>
  );
}
