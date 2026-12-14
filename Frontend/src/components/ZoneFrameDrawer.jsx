import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Loader, MousePointer2, RotateCcw, Square, Trash2, Check } from 'lucide-react';

const TOOLS = {
  RECT: 'rect',
  POLY: 'poly',
};

function clamp01(n) { return Math.max(0, Math.min(1, n)); }
function toNorm(pt, w, h) { return [clamp01(pt[0] / w), clamp01(pt[1] / h)]; }
function toPx(pt, w, h) { return [pt[0] * w, pt[1] * h]; }
function dist(a, b) { const dx = a[0] - b[0]; const dy = a[1] - b[1]; return Math.sqrt(dx * dx + dy * dy); }

function rectToPolygon(start, end) {
  const x1 = clamp01(Math.min(start[0], end[0]));
  const y1 = clamp01(Math.min(start[1], end[1]));
  const x2 = clamp01(Math.max(start[0], end[0]));
  const y2 = clamp01(Math.max(start[1], end[1]));
  if (Math.abs(x2 - x1) < 0.005 || Math.abs(y2 - y1) < 0.005) return null;
  return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]];
}

export function normalizePolygon(points) {
  if (!Array.isArray(points) || points.length < 3) return null;
  const clean = points.map((p) => [clamp01(Number(p[0])), clamp01(Number(p[1]))]);
  const valid = clean.every((p) => Number.isFinite(p[0]) && Number.isFinite(p[1]));
  if (!valid) return null;
  return clean;
}

export default function ZoneFrameDrawer({ imageUrl, loading, error, value, onChange, disabled }) {
  const containerRef = useRef(null);
  const canvasRef = useRef(null);
  const imgRef = useRef(null);
  const [tool, setTool] = useState(TOOLS.RECT);
  const [size, setSize] = useState({ w: 0, h: 0 });
  const [drag, setDrag] = useState(null); // {type:'new-rect'|'move-point'|'move-poly', ...}
  const [polyDraft, setPolyDraft] = useState([]); // normalized points while drawing polygon
  const [hover, setHover] = useState(null);

  const polygon = useMemo(() => normalizePolygon(value), [value]);

  useEffect(() => {
    if (!imageUrl) return;
    const img = new Image();
    img.onload = () => { imgRef.current = img; draw(); };
    img.onerror = () => { imgRef.current = null; draw(); };
    img.src = imageUrl;
    return () => { img.onload = null; img.onerror = null; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [imageUrl]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const ro = new ResizeObserver((entries) => {
      const r = entries[0]?.contentRect;
      if (!r) return;
      const w = Math.max(200, Math.floor(r.width));
      const aspect = imgRef.current ? (imgRef.current.naturalWidth / imgRef.current.naturalHeight || 16 / 9) : 16 / 9;
      const h = Math.max(160, Math.floor(w / aspect));
      setSize({ w, h });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [imageUrl]);

  useEffect(() => { draw(); /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [polygon, polyDraft, size, hover, drag, tool]);

  const getPos = (e) => {
    const canvas = canvasRef.current;
    if (!canvas) return null;
    const rect = canvas.getBoundingClientRect();
    const x = clamp01((e.clientX - rect.left) / rect.width);
    const y = clamp01((e.clientY - rect.top) / rect.height);
    return [x, y];
  };

  const draw = () => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const { w, h } = size;
    if (!w || !h) return;
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext('2d');
    ctx.clearRect(0, 0, w, h);
    if (imgRef.current) ctx.drawImage(imgRef.current, 0, 0, w, h);
    else { ctx.fillStyle = '#111827'; ctx.fillRect(0, 0, w, h); ctx.fillStyle = '#6b7280'; ctx.font = '14px sans-serif'; ctx.fillText('Frame unavailable', 20, 30); }

    const drawPoly = (pts, opts = {}) => {
      if (!pts || pts.length < 2) return;
      const px = pts.map((p) => toPx(p, w, h));
      ctx.beginPath();
      ctx.moveTo(px[0][0], px[0][1]);
      for (let i = 1; i < px.length; i++) ctx.lineTo(px[i][0], px[i][1]);
      if (opts.close) ctx.closePath();
      if (opts.fill) { ctx.fillStyle = opts.fill; ctx.fill(); }
      ctx.strokeStyle = opts.stroke || '#f97316';
      ctx.lineWidth = opts.lineWidth || 2;
      ctx.stroke();
      if (opts.handles) {
        px.forEach((p, i) => {
          ctx.beginPath(); ctx.fillStyle = opts.activeHandle === i ? '#22d3ee' : '#fff'; ctx.strokeStyle = '#f97316'; ctx.lineWidth = 2;
          ctx.arc(p[0], p[1], 5, 0, Math.PI * 2); ctx.fill(); ctx.stroke();
        });
      }
    };

    if (polygon) drawPoly(polygon, { close: true, fill: 'rgba(249,115,22,0.20)', stroke: '#f97316', handles: !disabled });
    if (polyDraft.length) drawPoly(polyDraft, { close: false, fill: 'rgba(249,115,22,0.10)', stroke: '#22d3ee', handles: !disabled, activeHandle: polyDraft.length - 1 });
    if (hover && tool === TOOLS.POLY && polyDraft.length) {
      const last = toPx(polyDraft[polyDraft.length - 1], w, h);
      const hpx = toPx(hover, w, h);
      ctx.beginPath(); ctx.setLineDash([6, 4]); ctx.strokeStyle = '#22d3ee'; ctx.moveTo(last[0], last[1]); ctx.lineTo(hpx[0], hpx[1]); ctx.stroke(); ctx.setLineDash([]);
    }
  };

  const hitHandle = (pts, pos, radius = 0.015) => {
    if (!pts) return -1;
    for (let i = 0; i < pts.length; i++) if (dist(pts[i], pos) <= radius) return i;
    return -1;
  };

  const onPointerDown = (e) => {
    if (disabled || loading || error) return;
    const pos = getPos(e); if (!pos) return;
    canvasRef.current?.setPointerCapture?.(e.pointerId);

    if (tool === TOOLS.RECT) {
      if (polygon && polygon.length === 4) {
        const hi = hitHandle(polygon, pos);
        if (hi >= 0) { setDrag({ type: 'move-point', index: hi, origin: polygon }); return; }
      }
      setDrag({ type: 'new-rect', start: pos, end: pos });
      onChange?.(rectToPolygon(pos, pos));
      return;
    }

    // polygon tool
    if (polyDraft.length >= 3 && dist(pos, polyDraft[0]) < 0.02) {
      onChange?.(normalizePolygon(polyDraft));
      setPolyDraft([]);
      return;
    }
    if (polygon && !polyDraft.length) {
      const hi = hitHandle(polygon, pos);
      if (hi >= 0) { setDrag({ type: 'move-point', index: hi, origin: polygon }); return; }
    }
    setPolyDraft((prev) => [...prev, pos]);
  };

  const onPointerMove = (e) => {
    const pos = getPos(e); if (!pos) return;
    setHover(pos);
    if (!drag) return;
    if (drag.type === 'new-rect') {
      const next = { ...drag, end: pos };
      setDrag(next);
      onChange?.(rectToPolygon(next.start, next.end));
    } else if (drag.type === 'move-point' && polygon) {
      const pts = polygon.map((p) => [...p]);
      pts[drag.index] = pos;
      // for rectangle (4 points), keep axis-aligned
      if (pts.length === 4 && tool === TOOLS.RECT) {
        const i = drag.index;
        const opp = pts[(i + 2) % 4];
        const rect = rectToPolygon(pts[i], opp);
        if (rect) onChange?.(rect);
      } else {
        onChange?.(pts);
      }
    }
  };

  const onPointerUp = () => {
    if (drag?.type === 'new-rect') {
      const rect = rectToPolygon(drag.start, drag.end);
      if (!rect) onChange?.(null);
    }
    setDrag(null);
  };

  const clear = () => { setPolyDraft([]); onChange?.(null); };
  const undo = () => {
    if (polyDraft.length > 0) { setPolyDraft((p) => p.slice(0, -1)); return; }
    // for finalized polygon/rect, undo clears (simple, predictable)
    onChange?.(null);
  };
  const finishPolygon = () => {
    if (polyDraft.length >= 3) { onChange?.(normalizePolygon(polyDraft)); setPolyDraft([]); }
  };

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-2">
        <div className="inline-flex rounded-lg border border-border bg-secondary p-1">
          <button type="button" onClick={() => { setTool(TOOLS.RECT); setPolyDraft([]); }} className={`px-3 py-1.5 text-xs rounded flex items-center gap-1 ${tool === TOOLS.RECT ? 'bg-cyan/15 text-cyan border border-cyan/30' : 'text-text-secondary'}`}><Square className="w-3.5 h-3.5" />Rectangle</button>
          <button type="button" onClick={() => setTool(TOOLS.POLY)} className={`px-3 py-1.5 text-xs rounded flex items-center gap-1 ${tool === TOOLS.POLY ? 'bg-cyan/15 text-cyan border border-cyan/30' : 'text-text-secondary'}`}><MousePointer2 className="w-3.5 h-3.5" />Polygon</button>
        </div>
        <button type="button" onClick={undo} className="px-3 py-1.5 text-xs rounded border border-border text-text-secondary hover:text-text-primary flex items-center gap-1"><RotateCcw className="w-3.5 h-3.5" />Undo</button>
        <button type="button" onClick={clear} className="px-3 py-1.5 text-xs rounded border border-border text-text-secondary hover:text-critical flex items-center gap-1"><Trash2 className="w-3.5 h-3.5" />Clear</button>
        {tool === TOOLS.POLY && polyDraft.length >= 3 && <button type="button" onClick={finishPolygon} className="px-3 py-1.5 text-xs rounded border border-safe/40 text-safe flex items-center gap-1"><Check className="w-3.5 h-3.5" />Finish Polygon</button>}
        <span className="text-[11px] text-text-muted ml-auto">{tool === TOOLS.POLY ? 'Click to add points. Click start point or Finish to close.' : 'Click and drag to draw. Drag handles to resize.'}</span>
      </div>
      <div ref={containerRef} className="relative w-full rounded-lg overflow-hidden border border-border bg-black" style={{ minHeight: 220 }}>
        {loading && <div className="absolute inset-0 z-10 flex items-center justify-center bg-black/50 text-text-muted text-sm gap-2"><Loader className="w-4 h-4 animate-spin" />Loading video frame...</div>}
        {!loading && error && <div className="absolute inset-0 z-10 flex items-center justify-center bg-black/60 text-critical text-sm p-4 text-center">{error}</div>}
        <canvas ref={canvasRef} width={size.w || 640} height={size.h || 360} className="block w-full h-auto touch-none cursor-crosshair" onPointerDown={onPointerDown} onPointerMove={onPointerMove} onPointerUp={onPointerUp} onPointerLeave={onPointerUp} />
      </div>
      <div className="text-[11px] text-text-muted">Geometry is saved as normalized coordinates (0-1) relative to the selected video frame.</div>
    </div>
  );
}
