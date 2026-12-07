import CodebaseVisual from "./CodebaseVisual";

/** Static, accessible architecture preview. No WebGL or new dependencies. */
type Props = {
  locale?: string;
  phase?: string;
  variant?: 'login' | 'analysis' | 'hero' | string;
  activeLayer?: number;
  progress?: number;
  elapsedText?: string | null;
  etaText?: string | null;
  stageText?: string | null;
  currentFile?: string | null;
};

const layers = [
  ['Repository', 'Kho mã', 'Git / ZIP'],
  ['Source files', 'Tệp mã nguồn', 'File tree'],
  ['Code symbols', 'Hàm và lớp', 'AST'],
  ['Dependencies', 'Phụ thuộc', 'Graph'],
  ['Development history', 'Lịch sử phát triển', 'Commit / PR'],
  ['Evidence & insights', 'Dẫn chứng và kết quả', 'Retrieval'],
] as const;

export default function ArchitecturePreview({locale, phase = 'idle', variant = 'hero', activeLayer, progress, elapsedText, etaText, stageText, currentFile}: Props) {
  const vi = locale === 'vi';
  const analysis = variant === 'analysis';
  const percent = typeof progress === 'number' && Number.isFinite(progress) ? Math.min(100, Math.max(0, progress)) : undefined;
  const status = phase === 'error' ? (vi ? 'Cần kiểm tra' : 'Needs attention') : phase === 'complete' ? (vi ? 'Đã hoàn tất' : 'Complete') : phase === 'analyzing' ? (vi ? 'Đang phân tích' : 'Analyzing') : phase === 'ready' ? (vi ? 'Sẵn sàng' : 'Ready') : (vi ? 'Quy trình minh họa' : 'Pipeline preview');
  if (!analysis) return <figure className={`arc-illustration arc-static-${variant}`}>
    {/* Static editable vector illustration, not an analyzed repository. */}
    <CodebaseVisual locale={locale}/>
    <figcaption>{vi ? "Minh họa kỹ thuật · Không phải kết quả phân tích" : "Technical illustration · Not an analysis result"}</figcaption>
  </figure>;
  return (
    <figure className={`arc-static-preview arc-static-${variant}`} aria-label={vi ? 'Quy trình phân tích mã nguồn' : 'Codebase analysis pipeline'}>
      <div className="arc-static-header">
        <span className="arc-static-mark" aria-hidden="true">⌘</span>
        <div><div className="arc-static-overline">CODEBASE / INTELLIGENCE</div><strong>{vi ? 'Từ mã nguồn đến tri thức' : 'From source to insight'}</strong></div>
        <span className="arc-static-status" data-phase={phase}>{status}</span>
      </div>
      <div className="arc-static-grid">
        <div className="arc-static-filetree" aria-hidden="true"><span>REPOSITORY</span><b>project/</b><span>├─ src/</span><span>│ ├─ app/</span><span>│ └─ modules/</span><span>├─ tests/</span><span>├─ README.md</span><span>└─ config</span></div>
        <ol className="arc-static-layers">
          {layers.map(([en, vn, tech], i) => {
            const active = analysis && phase === 'analyzing' && activeLayer === i;
            const complete = analysis && (phase === 'complete' || (phase === 'analyzing' && typeof activeLayer === 'number' && i < activeLayer));
            return <li key={tech} data-active={active || undefined} data-complete={complete || undefined} aria-current={active ? 'step' : undefined}><span className="arc-static-index">{complete ? '✓' : String(i+1).padStart(2,'0')}</span><b>{vi ? vn : en}</b><small>{tech}</small></li>;
          })}
        </ol>
      </div>
      {analysis && percent !== undefined && <div className="arc-static-progress"><div className="arc-static-progress-head"><span>{stageText || status}</span><strong>{Math.round(percent)}%</strong></div><progress max={100} value={percent} aria-label={vi ? 'Tiến độ' : 'Progress'} />{currentFile && <code title={currentFile}>{currentFile}</code>}<div className="arc-static-times">{elapsedText && <span>{vi ? 'Đã chạy' : 'Elapsed'}: {elapsedText}</span>}{etaText && <span>ETA: {etaText}</span>}</div></div>}
      <figcaption>{analysis ? (vi ? 'Tiến độ lấy từ tác vụ phân tích.' : 'Progress from the analysis job.') : (vi ? 'Sơ đồ minh họa quy trình, không phải kết quả của một kho mã cụ thể.' : 'Illustrative pipeline, not a repository analysis result.')}</figcaption>
    </figure>
  );
}
