"use client";
import { useEffect, useMemo, useRef, useState } from "react";
import { ASPECT_RATIO, groupWords, clipWords } from "@/lib/editSpec";
import { patch, useEditor, usePlayer, videoRef } from "@/lib/editorStore";
import { api, mediaUrl, sourceUrl } from "@/lib/api";
import { rectAt, videoStyleFor, type CropPath } from "@/lib/crop";
import type { Asset, EditSpec, TranscriptWord } from "@/lib/types";
import { CaptionText, currentGroup } from "./CaptionLayer";
import { Draggable, FrameContext } from "./Draggable";
import { HandleLayer, HookLayer, StickerView, TextLayerView } from "./Layers";

const SRC_ASPECT = 16 / 9;

function useFit(aspect: number) {
  const ref = useRef<HTMLDivElement>(null);
  const [box, setBox] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current; if (!el) return;
    const ro = new ResizeObserver(() => {
      const W = el.clientWidth, H = el.clientHeight;
      let w = H * aspect, h = H;
      if (w > W) { w = W; h = W / aspect; }
      setBox({ w: Math.floor(w), h: Math.floor(h) });
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [aspect]);
  return { ref, box };
}

/** Slave video mirrors the master (blur background, split bottom half). */
function SlaveVideo({ src, style }: { src: string; style: React.CSSProperties }) {
  const ref = useRef<HTMLVideoElement>(null);
  useEffect(() => {
    let raf = 0;
    const loop = () => {
      const m = videoRef.current, v = ref.current;
      if (m && v && usePlayer.getState().videoOk) {
        if (Math.abs(v.currentTime - m.currentTime) > 0.3) v.currentTime = m.currentTime;
        if (m.paused !== v.paused) { if (m.paused) v.pause(); else v.play().catch(() => {}); }
      }
      raf = requestAnimationFrame(loop);
    };
    raf = requestAnimationFrame(loop);
    return () => cancelAnimationFrame(raf);
  }, []);
  // eslint-disable-next-line jsx-a11y/media-has-caption
  return <video ref={ref} src={src} muted playsInline style={style} />;
}

export function Preview({ pid, clipId, allWords, assets }: { pid: string; clipId: string; allWords: TranscriptWord[]; assets: Asset[] }) {
  const spec = useEditor((s) => s.spec) as EditSpec;
  const abs = usePlayer((s) => s.abs);
  const muted = usePlayer((s) => s.muted);
  const videoOk = usePlayer((s) => s.videoOk);
  const A = ASPECT_RATIO[spec.aspect] || 9 / 16;
  const { ref, box } = useFit(A);
  const frameRef = useRef<HTMLDivElement>(null);
  const t = abs - spec.start;
  const src = sourceUrl(pid);

  const words = useMemo(() => clipWords(allWords, spec.start, spec.end), [allWords, spec.start, spec.end]);
  const groups = useMemo(() => groupWords(words, spec.captions.words_per_line, spec.captions.word_edits, spec.start), [words, spec.captions.words_per_line, spec.captions.word_edits, spec.start]);
  const cur = currentGroup(groups, t);
  const assetUrl = (id: string | null) => mediaUrl(assets.find((a) => a.id === id)?.url);

  const mode = spec.layout.mode;
  const [crop, setCrop] = useState<{ key: string; data: CropPath | null } | null>(null);
  const wantsCrop = mode === "auto_face" || mode === "split";
  const cropKey = `${clipId}|${mode}|${spec.aspect}`;
  useEffect(() => {
    if (!wantsCrop) return;
    let live = true;
    api.cropPath(clipId, spec.aspect).then((d) => { if (live) setCrop({ key: cropKey, data: d }); });
    return () => { live = false; };
  }, [clipId, spec.aspect, wantsCrop, cropKey]);
  const tracking = wantsCrop && crop?.key !== cropKey;
  const cp = wantsCrop && crop?.key === cropKey ? crop.data : null;
  const mainRect = mode === "auto_face" && cp ? rectAt(cp.path, t, cp.source_w) : null;
  const topRect = mode === "split" && cp?.split ? rectAt(cp.split.top, t, cp.source_w) : null;
  const botRect = mode === "split" && cp?.split ? rectAt(cp.split.bottom, t, cp.source_w) : null;
  const zoom = spec.layout.zoom * (spec.effects.auto_zoom ? 1 + 0.07 * (0.5 - 0.5 * Math.cos((t / 4) * Math.PI * 2)) : 1);
  const coverW = SRC_ASPECT > A ? (SRC_ASPECT / A) * 100 : 100;
  const coverH = SRC_ASPECT > A ? 100 : (A / SRC_ASPECT) * 100;
  const containH = (A / SRC_ASPECT) * 100;

  const vidProps = { playsInline: true, preload: "auto" as const, muted, onError: () => usePlayer.getState().set({ videoOk: false }),
    onLoadedMetadata: (e: React.SyntheticEvent<HTMLVideoElement>) => { e.currentTarget.currentTime = useEditor.getState().spec!.start; } };

  const masterVideo = (style: React.CSSProperties) => (
    // eslint-disable-next-line jsx-a11y/media-has-caption
    <video key="master" ref={(el) => { videoRef.current = el; }} src={src} {...vidProps} style={style} data-testid="source-video" />
  );

  let base: React.ReactNode;
  if (!videoOk) {
    base = <div className="absolute inset-0 grid place-items-center bg-gradient-to-br from-[#2b2b40] via-[#15151f] to-[#33481a] text-center text-xs text-white/60"><span className="px-6">Source video unavailable.<br />Preview shows overlays only.</span></div>;
  } else if (mode === "fit_blur") {
    base = (<>
      <SlaveVideo src={src} style={{ position: "absolute", left: "50%", top: "50%", width: `${coverW}%`, height: `${coverH}%`, transform: "translate(-50%,-50%) scale(1.15)", filter: "blur(24px) brightness(.6)", objectFit: "cover" }} />
      {masterVideo({ position: "absolute", left: 0, top: `${(100 - containH) / 2}%`, width: "100%", height: `${containH}%`, objectFit: "cover", transform: `scale(${zoom})` })}
    </>);
  } else if (mode === "split" && topRect && botRect && cp) {
    const z = { transformOrigin: "50% 50%", transform: `scale(${zoom})` };
    base = (<>
      <div className="absolute inset-x-0 top-0 h-1/2 overflow-hidden" style={z}>{masterVideo(videoStyleFor(topRect, cp.source_w, cp.source_h))}</div>
      <div className="absolute inset-x-0 bottom-0 h-1/2 overflow-hidden border-t-2 border-black">
        {cp.split?.bottom_mode === "fit" ? (() => {
          const ha = A * 2, wide = SRC_ASPECT > ha;
          return (<>
            <SlaveVideo src={src} style={{ position: "absolute", left: "50%", top: "50%", width: `${wide ? (SRC_ASPECT / ha) * 100 : 100}%`, height: `${wide ? 100 : (ha / SRC_ASPECT) * 100}%`, transform: "translate(-50%,-50%) scale(1.2)", filter: "blur(20px) brightness(.6)", objectFit: "cover" }} />
            <SlaveVideo src={src} style={{ position: "absolute", left: "50%", top: "50%", width: wide ? "100%" : `${(SRC_ASPECT / ha) * 100}%`, height: wide ? `${(ha / SRC_ASPECT) * 100}%` : "100%", transform: "translate(-50%,-50%)", objectFit: "fill" }} />
          </>);
        })() : <div className="absolute inset-0" style={z}><SlaveVideo src={src} style={videoStyleFor(botRect, cp.source_w, cp.source_h)} /></div>}
      </div>
    </>);
  } else if (mode === "split") {
    base = (<>
      <div className="absolute inset-x-0 top-0 h-1/2 overflow-hidden">{masterVideo({ position: "absolute", left: "-10%", top: 0, width: `${coverW * 1.15}%`, height: "100%", objectFit: "cover", objectPosition: "25% 50%", transform: `scale(${zoom})` })}</div>
      <div className="absolute inset-x-0 bottom-0 h-1/2 overflow-hidden border-t-2 border-black"><SlaveVideo src={src} style={{ position: "absolute", left: "-60%", top: 0, width: `${coverW * 1.15}%`, height: "100%", objectFit: "cover", objectPosition: "75% 50%", transform: `scale(${zoom})` }} /></div>
    </>);
  } else if (mainRect && cp) {
    base = <div className="absolute inset-0 overflow-hidden" style={{ transform: `scale(${zoom})` }}>{masterVideo(videoStyleFor(mainRect, cp.source_w, cp.source_h))}</div>;
  } else {
    base = masterVideo({ position: "absolute", left: "50%", top: "50%", width: `${coverW}%`, height: `${coverH}%`, objectFit: "cover", transform: `translate(-50%,-50%) scale(${zoom})` });
  }

  return (
    <div ref={ref} className="relative flex h-full w-full items-center justify-center">
      {tracking && <span className="absolute left-2 top-2 z-10 flex items-center gap-1.5 rounded-full border border-line bg-surface px-2.5 py-1 text-xs text-muted" data-testid="tracking-chip"><span className="spin inline-block h-3 w-3 rounded-full border-2 border-accent border-t-transparent" /> Tracking faces…</span>}
      <FrameContext.Provider value={frameRef}>
        <div ref={frameRef} data-testid="preview-frame" data-aspect={spec.aspect}
          className="relative overflow-hidden rounded-lg shadow-2xl ring-1 ring-line"
          style={{ width: box.w, height: box.h, background: spec.layout.bg_color, containerType: "size" }}>
          {base}
          {spec.captions.enabled && cur.group && (
            <Draggable x={spec.captions.x} y={spec.captions.y} onMove={(x, y) => patch("captions", { x, y }, "drag.captions")} testId="caption-layer" label="Captions" width="92%" style={{ opacity: cur.ghost ? 0.45 : 1 }}>
              <CaptionText cap={spec.captions} group={cur.group} t={t} wordPos={cur.wordPos} />
            </Draggable>
          )}
          <HookLayer hook={spec.hook} t={t} onMove={(y) => patch("hook", { y }, "drag.hook")} />
          <HandleLayer handle={spec.handle} logoUrl={assetUrl(spec.handle.logo_asset_id)} onMove={(x, y) => patch("handle", { x, y }, "drag.handle")} />
          {spec.texts.map((l) => <TextLayerView key={l.id} layer={l} t={t} onMove={(x, y) => useEditor.getState().update((d) => ({ ...d, texts: d.texts.map((o) => (o.id === l.id ? { ...o, x, y } : o)) }), "drag." + l.id)} />)}
          {spec.stickers.map((s) => <StickerView key={s.id} s={s} t={t} url={assetUrl(s.asset_id)} onMove={(x, y) => useEditor.getState().update((d) => ({ ...d, stickers: d.stickers.map((o) => (o.id === s.id ? { ...o, x, y } : o)) }), "drag." + s.id)} />)}
          {spec.effects.progress_bar && <div className="absolute bottom-0 left-0 h-[1.2cqh]" style={{ width: `${Math.min(100, Math.max(0, (t / Math.max(0.1, spec.end - spec.start)) * 100))}%`, background: spec.effects.progress_color }} />}
        </div>
      </FrameContext.Provider>
    </div>
  );
}
